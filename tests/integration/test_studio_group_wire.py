"""Host-selected Ollama and LM Studio, real Core/storage and isolated HTTP peers."""

import json
import socket
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest
from test_durable_conversation_service import identity
from test_group_chat_review_once import finished, request
from test_group_provider_routing import dispatch
from test_web_group_chat_flow import replies, send

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.group_chat_projection import public_reply_text
from apps.jarvis_api.local_conversation_profile import LocalConversationProfile

OLLAMA = "qwen3:4b-instruct"
STUDIO = "qwen/qwen3-1.7b"
QUESTION = "Analise o relatório documentation e informe quantas caixas chegaram."
FIRST = "Recebemos 37 caixas."
SECOND = "Recebemos 58 caixas."


class _Peer(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.seen.append((self.path, self.headers, body))
        context = json.loads(body["messages"][-1]["content"])
        recall = dict(status="not_found", value=None, quote=None, source_id=None)
        if self.server.responder is not None:
            message = self.server.responder(body)
            reply = json.loads(message)
        elif "continuation" not in context:
            reply = dict(kind="reply", reply="Resposta recebida.", recall=recall)
        elif not context["observations"]:
            reply = dict(kind="tool_call", call_id="read-1", tool="read_local_report",
                         arguments={"resource_id": "documentation"})
        else:
            quote = context["observations"][0]["text"]
            reply = dict(kind="final", analysis=quote, recall=recall,
                         citations=[dict(call_id="read-1", quote=quote)])
        message = dict(role="assistant", content=json.dumps(reply))
        choices = [dict(index=0, finish_reason="stop", message=message)]
        raw = json.dumps(dict(id="chatcmpl-test", object="chat.completion",
                              model=self.server.model, choices=choices)).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass


@contextmanager
def _peer(model, *, responder=None):
    with HTTPServer(("127.0.0.1", 0), _Peer) as server:
        server.responder = responder
        server.seen, server.model = [], model
        thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join(3)


@pytest.fixture
def team(tmp_path, monkeypatch, request):
    # Redirect only TCP connect, so the real host:port, headers and body reach the wire.
    with ExitStack() as stack:
        ollama = stack.enter_context(_peer(OLLAMA))
        studio = stack.enter_context(_peer(STUDIO))
        targets = {("127.0.0.1", 11434): ollama, ("127.0.0.1", 1234): studio}
        connect_ex = socket.socket.connect_ex

        def isolated(connection, target):
            return connect_ex(connection, targets[target].server_address)

        def unexpected_connection(connection, target):
            raise AssertionError("Expected the bounded nonblocking loopback transport")

        monkeypatch.setattr(socket.socket, "connect_ex", isolated)
        monkeypatch.setattr(socket.socket, "connect", unexpected_connection)

        def profile(filename, text, **extra):
            path = tmp_path / filename
            path.write_text(text, encoding="utf8")
            return LocalConversationProfile(
                authorized=True, reports={"documentation": path}, timeout_seconds=15,
                max_application_turns=3, include_canonical_history=True,
                acknowledge_upstream_egress=True, **extra,
            )

        local = profile("first.txt", FIRST)
        other = profile("second.txt", SECOND, studio_model=STUDIO)
        workspace = ConversationWorkspace(tmp_path / "workspace", authorized=True)
        service = AnalysisService(workspace.runtime_dir, conversation_workspace=workspace,
                                  conversation_profile=local, local_agent_profile=local,
                                  studio_agent_profile=other, enable_agent_profiles=True,
                                  adaptive_dialogue=True, **getattr(request, "param", {}))
        stack.callback(service.close)
        owner = identity("e")
        service.agent_create(owner, name="Lia", role="Read carefully.", model_ref="ollama-qwen")
        rows = service.agent_create(owner, name="Raul", role="Read and review.",
                                    model_ref="lmstudio")
        assert {m["model_ref"]: m["label"] for m in rows["models"]} == {
            "ollama-qwen": "Qwen 4B · Ollama local",
            "lmstudio": "LM Studio local · " + STUDIO,
        }
        agents = {a["name"]: a for a in rows["agents"]}
        ids = [agents[name]["agent_id"] for name in ("Lia", "Raul")]
        group = service.agent_group_create(owner, title="Team", agent_ids=ids)["groups"][0]
        yield service, owner, group, agents, local, other, ollama, studio


def _contexts(server, port, model, tmp_path):
    contexts = []
    for path, headers, body in server.seen:
        assert path == "/v1/chat/completions"
        assert headers["Host"] == f"127.0.0.1:{port}"
        assert "Authorization" not in headers and "Cookie" not in headers
        assert body["model"] == model
        assert body["response_format"]["type"] == "json_schema"
        assert tmp_path.name not in json.dumps(body)
        context = json.loads(body["messages"][-1]["content"])
        assert context["conversation_recall"]["records"] == []
        assert not context.get("history")
        contexts.append(context)
    return contexts


def test_only_explicit_review_crosses_local_providers(team, tmp_path):
    service, owner, group, agents, local, other, ollama, studio = team
    first = [agents["Lia"]["agent_id"]]
    second = [agents["Raul"]["agent_id"]]
    for selection in ([], first):
        with pytest.raises(LocalWebRejected):
            service.group_send(owner, **dispatch(group, selection, "@Raul Olá"))
    assert ollama.seen == studio.seen == []
    assert service.group_chat(owner, group["group_id"])["messages"] == []
    send(service, owner, group, "@Lia Olá, sou L902.", recipients=first)
    _, page = send(service, owner, group, QUESTION, recipients=first)
    parent = replies(page)[-1]
    assert not studio.seen
    _, page = send(service, owner, group, QUESTION, recipients=second)
    for row, speaker, text in ((parent, first[0], FIRST), (replies(page)[-1], second[0], SECOND)):
        assert row["speaker_agent_id"] == speaker
        result = row["projection"]["result"]
        assert result["conversation_observation_count"] == 1
        assert public_reply_text(result) == text
        assert 'Selected report: "documentation"' in result["response_text"]
        assert f'Observed quote: "{text}"' in result["response_text"]

    values = request(group, parent, agents["Raul"])
    with pytest.raises(LocalWebRejected):
        service.group_send(owner, **dict(values, delegation_consent=False))
    assert len(studio.seen) == other.application_turns_reserved == 2
    receipt = finished(service, owner, values)
    assert receipt["status"] == "completed"
    assert service.group_send(owner, **values) == receipt
    assert len(ollama.seen) == local.application_turns_reserved == 3
    assert len(studio.seen) == other.application_turns_reserved == 3

    source = _contexts(ollama, 11434, OLLAMA, tmp_path)
    target = _contexts(studio, 1234, STUDIO, tmp_path)
    source_bodies = [body for _, _, body in ollama.seen]
    target_bodies = [body for _, _, body in studio.seen]
    assert "L902" in json.dumps(source_bodies) and "L902" not in json.dumps(target_bodies)
    assert SECOND not in json.dumps(source_bodies) and FIRST not in json.dumps(target_bodies[:-1])
    assert all(row["agent_context"]["role"] == "Read carefully." for row in source)
    assert all(row["agent_context"]["role"] == "Read and review." for row in target)
    for ordinary in source + target[:-1]:
        assert not ordinary["agent_context"]["peer_context"]
    review = target[-1]
    assert not review["tools"] and "observations" not in review
    assert SECOND not in json.dumps(target_bodies[-1])
    assert json.loads(review["agent_context"]["peer_context"]) == [
        {"speaker_agent_id": first[0], "content": FIRST}
    ]


@pytest.mark.parametrize(
    "team", [{"adaptive_agents": True, "adaptive_groups": True}], indirect=True,
)
def test_direct_open_turns_keep_each_source_local_until_one_review(team, tmp_path):
    service, owner, group, agents, local, other, ollama, studio = team
    for name, expected in (("Lia", FIRST), ("Raul", SECOND)):
        targets = [agents[name]["agent_id"]]
        _, page = send(service, owner, group, "Quanto chegou?", recipients=targets)
        answer = replies(page)[-1]["projection"]
        assert answer["schema_version"] == "jarvis-local-dialogue-tools-v2"
        assert public_reply_text(answer["result"], adaptive=True) == expected
        assert answer["result"]["dialogue_tools_observation_count"] == 1
    task = request(group, replies(page)[0], agents["Raul"])
    with pytest.raises(LocalWebRejected):
        service.group_send(owner, **dict(task, delegation_consent=False))
    assert len(studio.seen) == 2
    receipt = finished(service, owner, task)
    assert receipt["status"] == "completed"
    assert service.group_send(owner, **task) == receipt
    source = _contexts(ollama, 11434, OLLAMA, tmp_path)
    target = _contexts(studio, 1234, STUDIO, tmp_path)
    assert len(source) == local.application_turns_reserved == 2
    assert len(target) == other.application_turns_reserved == 3
    assert SECOND not in json.dumps(source) and FIRST not in json.dumps(target[:-1])
    assert all(not row["agent_context"]["peer_context"] for row in source + target[:-1])
    review = target[-1]
    assert not review["tools"] and "observations" not in review
    assert json.loads(review["agent_context"]["peer_context"]) == [
        {"speaker_agent_id": agents["Lia"]["agent_id"], "content": FIRST},
    ]


def test_other_model_in_studio_response_never_falls_back_to_ollama(team):
    service, owner, group, agents, local, other, ollama, studio = team
    studio.model = OLLAMA
    values = dispatch(group, [agents["Raul"]["agent_id"]])
    receipt = finished(service, owner, values)
    assert receipt["status"] == "failed"
    assert not replies(service.group_chat(owner, group["group_id"]))
    assert len(studio.seen) == other.application_turns_reserved == 1
    assert studio.seen[0][2]["model"] == STUDIO
    assert len(ollama.seen) == local.application_turns_reserved == 0
