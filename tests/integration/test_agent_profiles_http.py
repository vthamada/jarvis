"""Agent route/auth contracts on actual loopback HTTP; synthetic service only.

Persistence and governance are exercised independently in test_web_agent_profiles.
These tests deliberately do not claim that a fake models real agent execution.
"""

import json

import pytest
from test_local_web_http import FakeService, pair, request
from test_local_web_http import running as running

from apps.jarvis_api.contracts import LocalWebRejected

AGENT = "agent-" + "a" * 32
SECOND = "agent-" + "b" * 32
GROUP = "group-" + "c" * 32
CONVERSATION = "conversation-" + "d" * 32
_PROFILE = {"agent_id": AGENT, "name": "Research", "role": "Find sources",
            "model_ref": "default", "status": "active"}


class ProfileService(FakeService):
    history_enabled = True

    def __init__(self):
        super().__init__()
        self.agents, self.groups = [], []
        self.selected = None

    def snapshot(self):
        return {"schema_version": "jarvis-agent-profiles-v1", "agents": self.agents,
                "groups": self.groups,
                "models": [{"model_ref": "default", "label": "Modelo autorizado do host"}]}

    def agent_profiles(self, identity):
        self._call("agent_profiles", identity)
        return self.snapshot()

    def agent_context(self, identity):
        self._call("agent_context", identity)
        return {"schema_version": "jarvis-agent-context-v1", "conversation_id": self.selected,
                "agent": dict(_PROFILE) if self.selected else None}

    def agent_create(self, identity, *, name, role, model_ref):
        self._call("agent_create", identity, name, role, model_ref)
        if model_ref != "default":
            raise LocalWebRejected("agent_profiles_refused")
        self.agents.append({**_PROFILE, "name": name, "role": role, "model_ref": model_ref})
        return self.snapshot()

    def agent_status(self, identity, agent_id, *, status):
        self._call("agent_status", identity, agent_id, status)
        if status not in {"active", "paused"}:
            raise LocalWebRejected("agent_profiles_refused")
        self.agents = [{**row, "status": status} for row in self.agents]
        return self.snapshot()

    def agent_group_create(self, identity, *, title, agent_ids):
        self._call("agent_group_create", identity, title, agent_ids)
        self.groups.append({"group_id": GROUP, "title": title, "agent_ids": agent_ids})
        return self.snapshot()

    def agent_conversation_create(self, identity, agent_id):
        self._call("agent_conversation_create", identity, agent_id)
        self.selected = CONVERSATION
        return {"schema_version": "jarvis-local-conversation-selection-v1",
                "conversation_id": CONVERSATION}


@pytest.fixture
def profiles_http(running):
    service = ProfileService()
    running["server"].analysis_service = service
    running["service"] = service
    return running


def test_routes_preserve_exact_identity_and_projected_contracts(profiles_http):
    ctx = profiles_http
    pair(ctx)
    status, _, raw = request(ctx, path="/api/agents")
    assert status == 200 and json.loads(raw) == ctx["service"].snapshot()
    status, _, raw = request(ctx, path="/api/agent-context")
    assert status == 200 and json.loads(raw) == {
        "schema_version": "jarvis-agent-context-v1", "conversation_id": None, "agent": None,
    }
    status, _, raw = request(ctx, "POST", "/api/agents", {
        "name": "Pesquisador", "role": "Reúna fontes\nSem publicar", "model_ref": "default",
    })
    assert status == 201
    assert json.loads(raw)["agents"][0]["role"] == "Reúna fontes\nSem publicar"
    status, _, raw = request(ctx, "POST", "/api/groups", {
        "title": "Projeto JARVIS", "agent_ids": [AGENT, SECOND],
    })
    assert status == 201 and json.loads(raw)["groups"] == [
        {"group_id": GROUP, "title": "Projeto JARVIS", "agent_ids": [AGENT, SECOND]},
    ]
    status, _, raw = request(ctx, "POST", f"/api/agents/{AGENT}/status", {"status": "paused"})
    assert status == 200 and json.loads(raw)["agents"][0]["status"] == "paused"
    status, _, raw = request(ctx, "POST", f"/api/agents/{AGENT}/conversations", {})
    assert status == 201 and json.loads(raw) == {
        "schema_version": "jarvis-local-conversation-selection-v1",
        "conversation_id": CONVERSATION,
    }
    status, _, raw = request(ctx, path="/api/agent-context")
    assert status == 200 and json.loads(raw)["conversation_id"] == CONVERSATION
    calls = ctx["service"].calls
    assert [name for name, _ in calls] == ["current", "agent_profiles", "agent_context",
        "agent_create", "agent_group_create", "agent_status", "agent_conversation_create",
        "agent_context"]
    identity = calls[0][1][0]
    assert all(values[0] is identity for _, values in calls)


ROUTES = [
    ("GET", "/api/agents", None),
    ("GET", "/api/agent-context", None),
    ("POST", "/api/agents", {"name": "Name", "role": "Role", "model_ref": "default"}),
    ("POST", "/api/groups", {"title": "Group", "agent_ids": [AGENT, SECOND]}),
    ("POST", f"/api/agents/{AGENT}/status", {"status": "paused"}),
    ("POST", f"/api/agents/{AGENT}/conversations", {}),
]


@pytest.mark.parametrize("method,path,body", ROUTES)
def test_unpaired_routes_do_not_reach_the_service(profiles_http, method, path, body):
    status, _, raw = request(profiles_http, method, path, body)
    assert status == 401 and json.loads(raw) == {"error_code": "session_refused"}
    assert profiles_http["service"].calls == []


@pytest.mark.parametrize("method,path,body", ROUTES)
def test_missing_client_is_rejected_before_service(profiles_http, method, path, body):
    ctx = profiles_http
    pair(ctx)
    ctx["service"].calls.clear()
    status, _, raw = request(ctx, method, path, body, client=False)
    assert status == 403 and json.loads(raw) == {"error_code": "client_refused"}
    assert ctx["service"].calls == []


@pytest.mark.parametrize("method,path,body", ROUTES[2:])
@pytest.mark.parametrize("headers,code", [
    ({"Origin": "https://evil.example"}, "origin_refused"),
    ({"X-Jarvis-CSRF": "invalid"}, "csrf_refused"),
])
def test_mutations_require_origin_and_csrf(profiles_http, method, path, body, headers, code):
    ctx = profiles_http
    pair(ctx)
    ctx["service"].calls.clear()
    status, _, raw = request(ctx, method, path, body, headers=headers)
    assert status == 403 and json.loads(raw) == {"error_code": code}
    assert ctx["service"].calls == []


@pytest.mark.parametrize("path,body", [
    ("/api/agents", {"name": "Name", "role": "Role", "model_ref": "default", "owner_ref": "me"}),
    ("/api/agents", {"name": "Name", "role": "Role", "model_ref": "default", "endpoint": "url"}),
    ("/api/agents", {"name": "Name", "role": "Role", "model_ref": "default", "api_key": "key"}),
    ("/api/agents", {"name": "Name", "role": "Role"}),
    ("/api/groups", {"title": "Group", "agent_ids": [AGENT, SECOND], "owner_ref": "me"}),
    (f"/api/agents/{AGENT}/status", {"status": "paused", "model_ref": "remote"}),
    (f"/api/agents/{AGENT}/conversations", {"principal_ref": "forged"}),
])
def test_unknown_or_missing_fields_cannot_convey_authority(profiles_http, path, body):
    ctx = profiles_http
    pair(ctx)
    ctx["service"].calls.clear()
    status, _, raw = request(ctx, "POST", path, body)
    assert status == 400 and json.loads(raw) == {"error_code": "request_invalid"}
    assert ctx["service"].calls == []


@pytest.mark.parametrize("path", [
    "/api/agents/agent-" + "A" * 32 + "/status",
    "/api/agents/agent-" + "a" * 31 + "/status",
    "/api/agents/../status", "/api/agents/unknown/conversations",
    f"/api/agents/{AGENT}/conversations/", f"/api/agents/{AGENT}/delete",
])
def test_unknown_or_noncanonical_paths_do_not_dispatch(profiles_http, path):
    ctx = profiles_http
    pair(ctx)
    ctx["service"].calls.clear()
    status, _, raw = request(ctx, "POST", path, {})
    assert status == 400 and json.loads(raw) == {"error_code": "request_invalid"}
    assert ctx["service"].calls == []


def test_browser_model_url_is_forwarded_only_to_validation_and_refused(profiles_http):
    ctx = profiles_http
    pair(ctx)
    status, _, raw = request(ctx, "POST", "/api/agents", {
        "name": "Name", "role": "Role", "model_ref": "https://untrusted.example/api",
    })
    assert status == 403 and json.loads(raw) == {"error_code": "agent_profiles_refused"}
    assert ctx["service"].agents == []
    # This proves handler error translation, not production semantic validation:
    # the real service's separate tests require its host-only default alias.
    assert ctx["service"].calls[-1][0] == "agent_create"


@pytest.mark.parametrize("code,status", [
    ("agent_profiles_refused", 403), ("agent_profiles_unavailable", 503),
])
def test_fixed_diagnostics_do_not_expose_internal_exceptions(profiles_http, code, status):
    ctx = profiles_http
    pair(ctx)
    ctx["service"].error = LocalWebRejected(code)
    result, _, raw = request(ctx, path="/api/agents")
    assert result == status and json.loads(raw) == {"error_code": code}


@pytest.mark.parametrize("method,path,body", ROUTES)
def test_legacy_host_without_durable_workspace_does_not_expose_agents(
    profiles_http, method, path, body,
):
    ctx = profiles_http
    pair(ctx)
    ctx["service"].history_enabled = False
    ctx["service"].calls.clear()
    status, _, raw = request(ctx, method, path, body)
    assert status == 409 and json.loads(raw) == {"error_code": "conversation_history_disabled"}
    assert ctx["service"].calls == []


def test_session_expiry_during_metadata_reply_is_fenced_without_replay(profiles_http):
    ctx = profiles_http
    pair(ctx)
    ctx["service"].calls.clear()
    ctx["service"].after = lambda: setattr(ctx["clock"], "value", 1001)
    status, _, raw = request(ctx, path="/api/agents")
    assert status == 401 and json.loads(raw) == {"error_code": "session_refused"}
    assert len(ctx["service"].calls) == 1
