"""Loopback Web -> Core -> actual HTTP adapter -> synthetic Chat Completions peer."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

from inference_service.local_chat_transport import LocalChatHttpTransport
from test_local_web_http import pair
from test_local_web_http import running as running
from test_web_local_conversation import GREETING, MODEL, _turn

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.local_conversation_profile import LocalConversationProfile


def test_personal_web_uses_pinned_numeric_endpoint_and_structured_reply(
        tmp_path, running, monkeypatch):
    received = []

    class Peer(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append((self.path, self.headers, body))
            reply = dict(kind="reply", reply="Olá!", recall=dict(
                status="not_found", value=None, source_id=None, quote=None))
            message = dict(role="assistant", content=json.dumps(reply))
            choices = [dict(index=0, finish_reason="stop", message=message)]
            raw = json.dumps(dict(id="chatcmpl-local", object="chat.completion",
                                  model=MODEL, choices=choices)).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *args):
            pass

    init = LocalChatHttpTransport.__init__
    with HTTPServer(("127.0.0.1", 0), Peer) as fake:
        def isolated(self, *, endpoint):
            assert endpoint == "http://127.0.0.1:11434/v1/chat/completions"
            init(self, endpoint=f"http://127.0.0.1:{fake.server_port}/v1/chat/completions")

        monkeypatch.setattr(LocalChatHttpTransport, "__init__", isolated)
        workspace = ConversationWorkspace(tmp_path / "test-workspace", authorized=True)
        profile = LocalConversationProfile(
            authorized=True, reports={"docs": tmp_path / "not-opened.txt"}, timeout_seconds=10,
            max_application_turns=1, include_canonical_history=True,
            acknowledge_upstream_egress=True,
        )
        service = AnalysisService(workspace.runtime_dir, conversation_workspace=workspace,
                                  conversation_profile=profile, adaptive_dialogue=True)
        running["server"].analysis_service = service
        server_thread = Thread(target=fake.serve_forever, daemon=True)
        server_thread.start()
        try:
            pair(running)
            result = _turn(running, GREETING, evidence="live")
        finally:
            fake.shutdown()
            server_thread.join(2)
            service.close()
            workspace.close()

    assert result["dialogue_tools_reply_kind"] == "dialogue"
    assert result["dialogue_tools_observation_count"] == 0
    assert profile.application_turns_reserved == 1
    ((path, headers, payload),) = received
    assert path == "/v1/chat/completions" and "Authorization" not in headers
    assert "Cookie" not in headers and payload["model"] == MODEL
    assert payload["response_format"]["type"] == "json_schema"
    assert payload["max_tokens"] == 384 and payload["temperature"] == 0
    assert "not-opened.txt" not in str(payload)
