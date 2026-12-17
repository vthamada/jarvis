"""Agent destination details are an opt-in, read-only loopback projection."""

import json

from test_agent_destinations import host
from test_agent_profiles_http import ProfileService
from test_local_web_http import pair, request
from test_local_web_http import running as running

HEADER = "X-Jarvis-Agent-Info"
AGENTS = "/api/agents"


def test_legacy_agent_reads_and_other_routes_keep_the_original_signature(running):
    # This host intentionally cannot receive any keyword in agent_profiles.
    service = ProfileService()
    running["server"].analysis_service = service
    pair(running)
    service.calls.clear()
    for headers in ({}, {HEADER: "true"}, {HEADER: "0"}, {HEADER: "1, 1"}, {HEADER: "2"}):
        code, _, raw = request(running, path=AGENTS, headers=headers)
        assert code == 200 and json.loads(raw) == service.snapshot()
    code, _, raw = request(running, path="/api/agent-context", headers={HEADER: "1"})
    assert code == 200 and "destinations" not in json.loads(raw)
    code, _, raw = request(running, "POST", AGENTS, {
        "name": "Ana", "role": "Leia o pedido.", "model_ref": "default",
    }, headers={HEADER: "1"})
    assert code == 201 and json.loads(raw) == service.snapshot()
    assert [op for op, _ in service.calls] == ["agent_profiles"] * 5 + [
        "agent_context", "agent_create",
    ]


def test_agent_info_is_not_authority_and_duplicate_headers_still_fail_closed(running):
    service = ProfileService()
    running["server"].analysis_service = service
    opt_in = {HEADER: "1"}
    assert request(running, path=AGENTS, headers=opt_in)[0] == 401
    pair(running)
    service.calls.clear()
    for headers, status, error in (
        ({HEADER: "1", HEADER.lower(): "1"}, 400, "request_invalid"),
        (opt_in | {"X-Jarvis-CSRF": "0" * 64}, 403, "csrf_refused"),
        (opt_in | {"X-Jarvis-Client": "unknown"}, 403, "client_refused"),
        (opt_in | {"Origin": "https://untrusted.example"}, 403, "origin_refused"),
    ):
        code, _, raw = request(running, path=AGENTS, headers=headers)
        assert code == status and json.loads(raw) == {"error_code": error}
    assert not service.calls


def test_agent_info_is_requested_once_per_opt_in_from_the_paired_identity(running):
    class InfoService(ProfileService):
        def agent_profiles(self, identity, **options):
            self._call("agent_profiles", identity, options)
            result = self.snapshot()
            if options.get("include_destinations") is True:
                result["destinations"] = []
            return result

    service = InfoService()
    running["server"].analysis_service = service
    pair(running)
    token = running["cookie"].split("=", 1)[1]
    owner = running["auth"].authenticate(token)
    service.calls.clear()
    for opted_in in (True, False, True):
        code, headers, raw = request(
            running, path=AGENTS, headers={HEADER: "1"} if opted_in else {},
        )
        assert code == 200 and headers["Cache-Control"] == "no-store"
        assert "Set-Cookie" not in headers
        assert ("destinations" in json.loads(raw)) is opted_in
        options = {"include_destinations": True} if opted_in else {}
        assert service.calls == [("agent_profiles", (owner, options))]
        service.calls.clear()
    assert service.ticket is None and service.selected is None
    assert running["auth"].authenticate(token) is owner


def test_get_agent_info_with_synthetic_native_profile_never_consumes_a_turn(running, tmp_path):
    service, peer = host(tmp_path, "a")
    running["server"].analysis_service = service
    try:
        pair(running)
        code, _, raw = request(running, path=AGENTS)
        baseline = json.loads(raw)
        assert code == 200 and "destinations" not in baseline
        for _ in range(2):
            code, headers, raw = request(running, path=AGENTS, headers={HEADER: "1"})
            assert code == 200 and headers["Cache-Control"] == "no-store"
            assert json.loads(raw) == baseline | {"destinations": [{
                "model_ref": "default", "kind": "codex_native", "state": "configured",
                "remaining": 6, "test_transport": True,
            }]}
        assert not peer.payloads and service._conversation_profile.application_turns_reserved == 0
        assert service._workspace.selected_id() is None
        assert json.loads(request(running, path=AGENTS)[2]) == baseline
    finally:
        service.close()
