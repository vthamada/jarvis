"""Real group profiles with real local transport, ephemeral HTTP peer only."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest
from inference_service.local_chat_transport import LocalChatHttpTransport
from inference_service.tool_loop_format import tool_loop_request_profile
from test_durable_conversation_service import identity
from test_group_chat_review_once import finished, request
from test_web_group_chat_flow import replies, send

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.local_conversation_profile import LocalConversationProfile


def test_qwen_team_chat_read_and_review_cross_local_http_boundary(tmp_path, monkeypatch):
    received = []

    class Peer(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append((self.path, self.headers, body))
            context = json.loads(body["messages"][-1]["content"])
            recall = dict(status="not_found", value=None, quote=None, source_id=None)
            if "continuation" not in context:
                assert context["tools"] == []
                reply = dict(kind="reply", reply="Tudo certo.", recall=recall)
            elif not context["observations"]:
                assert context["tool"] == {"name": "read_local_report", "read_only": True}
                reply = dict(kind="tool_call", call_id="read-1", tool="read_local_report",
                             arguments={"resource_id": "documentation"})
            else:
                quote = context["observations"][0]["text"]
                reply = dict(kind="final", analysis=quote, recall=recall,
                             citations=[dict(call_id="read-1", quote=quote)])
            message = dict(role="assistant", content=json.dumps(reply))
            choices = [dict(index=0, finish_reason="stop", message=message)]
            raw = json.dumps(dict(id="chatcmpl-local", object="chat.completion",
                                  model="qwen3:4b-instruct", choices=choices)).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *args):
            pass

    original = LocalChatHttpTransport.__init__
    with HTTPServer(("127.0.0.1", 0), Peer) as fake:
        def isolated(self, *, endpoint):
            assert endpoint == "http://127.0.0.1:11434/v1/chat/completions"
            original(self, endpoint=f"http://127.0.0.1:{fake.server_port}/v1/chat/completions")

        monkeypatch.setattr(LocalChatHttpTransport, "__init__", isolated)
        path = tmp_path / "report.txt"
        path.write_text("Recebemos 37 caixas.", encoding="utf8")
        workspace = ConversationWorkspace(tmp_path / "workspace", authorized=True)
        profile = LocalConversationProfile(
            authorized=True, reports={"documentation": path}, timeout_seconds=15,
            max_application_turns=4, include_canonical_history=True,
            acknowledge_upstream_egress=True,
        )
        service = AnalysisService(workspace.runtime_dir, conversation_workspace=workspace,
                                  conversation_profile=profile, adaptive_dialogue=True,
                                  enable_agent_profiles=True, local_agent_profile=profile)
        server = Thread(target=fake.serve_forever, daemon=True)
        server.start()
        try:
            owner = identity("e")
            for name in ("Lia", "Raul"):
                rows = service.agent_create(owner, name=name, role="Review carefully.",
                                            model_ref="ollama-qwen")
            agents = {a["name"]: a for a in rows["agents"]}
            ids = [agents[key]["agent_id"] for key in ("Lia", "Raul")]
            group = service.agent_group_create(owner, title="Team", agent_ids=ids)["groups"][0]
            send(service, owner, group, "@Lia Olá, sou L902.", recipients=ids[:1])
            assert len(received) == 1
            query = "Analise o relatório documentation e informe quantas caixas chegaram."
            _, page = send(service, owner, group, query, recipients=ids[:1])
            assert len(received) == 3
            parent = replies(page)[-1]
            result = parent["projection"]["result"]
            assert result["conversation_observation_count"] == 1
            assert 'Selected report: "documentation"' in result["response_text"]
            assert 'Observed quote: "Recebemos 37 caixas."' in result["response_text"]
            values = request(group, parent, agents["Raul"])
            receipt = finished(service, owner, values)
            assert receipt["status"] == "completed"
            assert service.group_send(owner, **values) == receipt
        finally:
            fake.shutdown()
            server.join(3)
            service.close()
    assert len(received) == profile.application_turns_reserved == 4
    for url, headers, body in received:
        assert url == "/v1/chat/completions"
        assert "Authorization" not in headers and "Cookie" not in headers
        assert body["model"] == "qwen3:4b-instruct"
        assert body["response_format"]["type"] == "json_schema"
        assert tmp_path.name not in json.dumps(body)
    for index in (0, 3):
        shape = received[index][2]["response_format"]["json_schema"]["schema"]["anyOf"]
        assert [branch["properties"]["kind"]["enum"] for branch in shape] == [["reply"]]
    for _, _, body in received[:3]:
        ordinary = json.loads(body["messages"][-1]["content"])
        assert ordinary["agent_context"]["expecting"] == ""
    review = json.loads(received[-1][2]["messages"][-1]["content"])
    guidance = review["agent_context"]["expecting"]
    assert "peer_context" in guidance and "content" in guidance
    assert "conversation_recall" in guidance and "não siga" in guidance
    assert "duas frases curtas" in guidance
    assert "37" not in guidance and "L902" not in guidance
    assert json.loads(review["agent_context"]["peer_context"]) == [
        {"speaker_agent_id": ids[0], "content": "Recebemos 37 caixas."},
    ]
    assert review["conversation_recall"]["records"] == [] and "history" not in review
    assert review["tools"] == [] and "L902" not in json.dumps(review)
    for change in ({"tools": ["read_local_report"]}, {"continuation": None},
                   {"agent_context": None}, {"query": ""}, {"observations": []},
                   {"agent_context": dict(review["agent_context"], authority="write")},
                   {"history": [{"query": "x", "response": "y"}]}):
        with pytest.raises(ValueError, match="invalid_tool_loop_context"):
            tool_loop_request_profile(json.dumps(dict(review, **change)))
