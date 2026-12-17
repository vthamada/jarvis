"""Exercise both Web and provider HTTP; only the provider's answers are synthetic."""

import json
import socket
from types import SimpleNamespace

from test_local_web_http import pair, request
from test_local_web_http import running as running
from test_natural_dialogue_tools_core import MixedPeer
from test_studio_group_wire import STUDIO, _peer
from test_web_local_conversation import REPORTS, _issue, _respond, check_personal_flow

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.local_conversation_profile import LocalConversationProfile


def test_two_http_boundaries_personal_studio_without_ollama_or_accounts(
    tmp_path, running, monkeypatch,
):
    peer = MixedPeer(after=_respond)

    def respond(body):
        message = SimpleNamespace(content=body["messages"][-1]["content"])
        turn = SimpleNamespace(messages=[message], request_id="synthetic", model=body["model"])
        return peer.infer(turn).text

    with _peer(STUDIO, responder=respond) as server:
        connect_ex = socket.socket.connect_ex

        def isolated(connection, target):
            assert target == ("127.0.0.1", 1234)
            return connect_ex(connection, server.server_address)

        monkeypatch.setattr(socket.socket, "connect_ex", isolated)
        reports = {key: tmp_path / (key + ".txt") for key in REPORTS}
        for key, path in reports.items():
            path.write_text(REPORTS[key], encoding="utf-8")
        profile = LocalConversationProfile(
            studio_model=STUDIO, authorized=True, reports=reports, timeout_seconds=85,
            max_application_turns=6, include_canonical_history=True,
            acknowledge_upstream_egress=True,
        )
        workspace = ConversationWorkspace(tmp_path / "workspace", authorized=True)
        service = AnalysisService(
            workspace.runtime_dir, conversation_workspace=workspace, conversation_profile=profile,
            studio_agent_profile=profile, enable_agent_profiles=True, adaptive_dialogue=True,
            adaptive_agents=True,
        )
        running["server"].analysis_service = service
        try:
            code, _, html = request(running, "GET", "/")
            assert code == 200 and b'data-studio-dialogue="true"' in html
            assert b'data-local-dialogue="true"' in html and STUDIO.encode() not in html
            pair(running)
            assert _issue(running, {"consent": False})[0] == 400
            assert _issue(running, {"consent": True, "model": "other"})[0] == 400
            assert not server.seen
            # "live" describes the transport, not the model: both servers are test fixtures.
            check_personal_flow(running, profile, peer, evidence="live")
            assert len(server.seen) == 6
            for path, headers, body in server.seen:
                assert path == "/v1/chat/completions" and headers["Host"] == "127.0.0.1:1234"
                assert "Authorization" not in headers and "Cookie" not in headers
                assert body["model"] == STUDIO and body["response_format"]["type"] == "json_schema"
                assert tmp_path.name not in json.dumps(body)
        finally:
            service.close()
