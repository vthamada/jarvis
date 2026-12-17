"""Real loopback group-route/auth contracts; the execution service is synthetic.

These tests establish HTTP admission, identity binding and exact dispatch only.
Canonical persistence, model budgets and group ownership need their real-Core
integration tests; a fake service is not evidence of those properties.
"""

import json

import pytest
from test_local_web_http import FakeService, pair, request
from test_local_web_http import running as running

from apps.jarvis_api.contracts import LocalWebRejected

GROUP = "group-" + "a" * 32
AGENT = "agent-" + "b" * 32
OTHER = "agent-" + "c" * 32
RUN = "group-run-" + "d" * 32
MESSAGE = "chat-message-" + "e" * 32
SEND = {"content": "@Pesquisador compare os relatórios.\nPreserve a memória.",
        "recipient_ids": [], "consent": True, "parent_message_id": None,
        "delegation_consent": False}


class GroupService(FakeService):
    history_enabled = True

    @staticmethod
    def run_envelope(status="running"):
        return {"schema_version": "jarvis-group-run-v1", "run_id": RUN, "status": status,
                "recipient_ids": [AGENT], "parent_message_id": None, "error_code": None}

    @staticmethod
    def page():
        return {"schema_version": "jarvis-group-chat-v1",
                "group": {"group_id": GROUP, "title": "Equipe", "agent_ids": [AGENT, OTHER]},
                "agents": [{"agent_id": value, "name": name, "role": "Analise com cuidado.",
                            "model_ref": "default", "status": "active"}
                           for value, name in ((AGENT, "Pesquisador"), (OTHER, "Revisor"))],
                "messages": [], "next_cursor": None, "runs": []}

    def group_chat(self, identity, group_id, *, before=None):
        self._call("group_chat", identity, group_id, before)
        return self.page()

    def group_send(self, identity, group_id, **body):
        self._call("group_send", identity, group_id, body)
        return self.run_envelope()

    def group_run(self, identity, run_id):
        self._call("group_run", identity, run_id)
        return self.run_envelope("completed")

    def group_cancel(self, identity, run_id):
        self._call("group_cancel", identity, run_id)
        return {**self.run_envelope("cancelled"), "error_code": "group_chat_cancelled"}


@pytest.fixture
def groups_http(running):
    service = GroupService()
    running["server"].analysis_service = service
    running["service"] = service
    return running


ROUTES = [
    ("GET", f"/api/groups/{GROUP}/chat", None, 200, "group_chat", (GROUP, None)),
    ("GET", f"/api/groups/{GROUP}/chat/before/7", None, 200, "group_chat", (GROUP, "7")),
    ("POST", f"/api/groups/{GROUP}/messages", SEND, 202, "group_send", (GROUP, SEND)),
    ("GET", f"/api/group-runs/{RUN}", None, 200, "group_run", (RUN,)),
    ("POST", f"/api/group-runs/{RUN}/cancel", {}, 200, "group_cancel", (RUN,)),
]


@pytest.mark.parametrize("method,path,body,status,name,arguments", ROUTES)
def test_group_routes_dispatch_once_with_server_identity_and_exact_contract(
    groups_http, method, path, body, status, name, arguments,
):
    ctx = groups_http
    pair(ctx)
    ctx["service"].calls.clear()
    code, headers, raw = request(ctx, method, path, body)
    assert code == status
    expected = (GroupService.page() if name == "group_chat" else
                {**GroupService.run_envelope("cancelled"), "error_code": "group_chat_cancelled"}
                if name == "group_cancel" else
                GroupService.run_envelope("completed" if name == "group_run" else "running"))
    assert json.loads(raw) == expected
    assert headers["Cache-Control"] == "no-store"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Content-Type"] == "application/json; charset=utf-8"
    assert len(ctx["service"].calls) == 1
    actual_name, values = ctx["service"].calls[0]
    assert actual_name == name and values[1:] == arguments
    token = ctx["cookie"].split("=", 1)[1]
    assert values[0] is ctx["auth"].authenticate(token)


@pytest.mark.parametrize("method,path,body,_status,_name,_arguments", ROUTES)
@pytest.mark.parametrize("attack,expected_status,code", [
    ("unpaired", 401, "session_refused"),
    ("client", 403, "client_refused"),
    ("csrf", 403, "csrf_refused"),
    ("origin", 403, "origin_refused"),
    ("host", 403, "origin_refused"),
    ("expired", 401, "session_refused"),
])
def test_group_admission_refuses_before_service(
    groups_http, method, path, body, _status, _name, _arguments, attack, expected_status, code,
):
    ctx, headers = groups_http, {}
    if attack != "unpaired":
        pair(ctx)
    if attack == "client":
        headers["X-Jarvis-Client"] = "foreign-client"
    elif attack == "csrf":
        headers["X-Jarvis-CSRF"] = "0" * 64
    elif attack == "origin":
        headers["Origin"] = "https://untrusted.example"
    elif attack == "host":
        headers["Host"] = "localhost:1"
    elif attack == "expired":
        ctx["clock"].value = 1001
    ctx["service"].calls.clear()
    status, _, raw = request(ctx, method, path, body, headers=headers)
    assert status == expected_status and json.loads(raw) == {"error_code": code}
    assert ctx["service"].calls == []


@pytest.mark.parametrize("extra", [
    {"owner_ref": "operator://other"}, {"speaker_agent_id": OTHER},
    {"from_agent_id": OTHER}, {"provider": "remote"},
    {"endpoint": "https://untrusted.example"}, {"api_key": "not-a-real-secret"},
    {"model": "unselected"}, {"authorized": True}, {"parent_task_id": "forged"},
])
def test_group_send_rejects_extra_authority_fields(groups_http, extra):
    ctx = groups_http
    pair(ctx)
    ctx["service"].calls.clear()
    code, _, raw = request(ctx, "POST", f"/api/groups/{GROUP}/messages", SEND | extra)
    assert code == 400 and json.loads(raw) == {"error_code": "request_invalid"}
    assert ctx["service"].calls == []


@pytest.mark.parametrize("missing", tuple(SEND))
def test_group_send_requires_every_explicit_contract_field(groups_http, missing):
    ctx = groups_http
    pair(ctx)
    ctx["service"].calls.clear()
    code, _, raw = request(ctx, "POST", f"/api/groups/{GROUP}/messages",
                           {key: value for key, value in SEND.items() if key != missing})
    assert code == 400 and json.loads(raw) == {"error_code": "request_invalid"}
    assert ctx["service"].calls == []


def test_delegation_body_preserves_parent_and_explicit_consent_without_sender_field(groups_http):
    ctx = groups_http
    pair(ctx)
    ctx["service"].calls.clear()
    body = {**SEND, "content": "Revise a resposta anterior.", "recipient_ids": [OTHER],
            "parent_message_id": MESSAGE, "delegation_consent": True}
    assert request(ctx, "POST", f"/api/groups/{GROUP}/messages", body)[0] == 202
    assert ctx["service"].calls[0][1][2] == body
    assert "from_agent_id" not in ctx["service"].calls[0][1][2]


@pytest.mark.parametrize("method,path", [
    ("GET", f"/api/groups/{GROUP}/chat/"),
    ("GET", f"/api/groups/{GROUP}/chat?before=7"),
    ("GET", f"/api/groups/{GROUP}/chat/before/0"),
    ("GET", f"/api/groups/{GROUP}/chat/before/01"),
    ("GET", f"/api/groups/{GROUP}/chat/before/-1"),
    ("GET", f"/api/groups/{GROUP}/chat/before/1.5"),
    ("GET", f"/api/groups/{GROUP}/chat/before/" + "1" * 21),
    ("GET", "/api/groups/group-" + "A" * 32 + "/chat"),
    ("GET", "/api/groups/group-" + "a" * 31 + "/chat"),
    ("GET", f"/api/groups/{GROUP}%0A/chat"),
    ("GET", f"/api/group-runs/{RUN}/cancel"),
    ("POST", f"/api/group-runs/{RUN}"),
    ("POST", f"/api/group-runs/{RUN}/cancel/"),
    ("POST", f"/api/group-runs/{RUN}/retry"),
    ("POST", f"/api/groups/{GROUP}/chat"),
    ("GET", f"/api/groups/{GROUP}/messages"),
])
def test_noncanonical_group_paths_never_dispatch(groups_http, method, path):
    ctx = groups_http
    pair(ctx)
    ctx["service"].calls.clear()
    status, _, raw = request(ctx, method, path, {} if method == "POST" else None)
    assert status == 400 and json.loads(raw) == {"error_code": "request_invalid"}
    assert ctx["service"].calls == []


@pytest.mark.parametrize("body", [
    {"owner_ref": "forged"}, {"run_id": RUN}, {"consent": True},
])
def test_cancel_body_cannot_select_run_owner_or_other_fields(groups_http, body):
    ctx = groups_http
    pair(ctx)
    ctx["service"].calls.clear()
    status, _, raw = request(ctx, "POST", f"/api/group-runs/{RUN}/cancel", body)
    assert status == 400 and json.loads(raw) == {"error_code": "request_invalid"}
    assert ctx["service"].calls == []


@pytest.mark.parametrize("method,path,body,_status,_name,_arguments", ROUTES)
def test_legacy_host_refuses_group_chat_without_durable_workspace(
    groups_http, method, path, body, _status, _name, _arguments,
):
    ctx = groups_http
    pair(ctx)
    ctx["service"].history_enabled = False
    ctx["service"].calls.clear()
    status, _, raw = request(ctx, method, path, body)
    assert status == 409 and json.loads(raw) == {"error_code": "conversation_history_disabled"}
    assert ctx["service"].calls == []


@pytest.mark.parametrize("code,status", [
    ("group_chat_invalid", 400), ("group_chat_refused", 403), ("group_chat_disabled", 409),
    ("group_chat_unavailable", 503), ("group_chat_budget_exhausted", 409),
    ("group_chat_cancelled", 409), ("group_chat_timed_out", 504),
])
def test_group_service_diagnostics_cross_http_as_fixed_codes_only(groups_http, code, status):
    ctx = groups_http
    pair(ctx)
    ctx["service"].error = LocalWebRejected(code)
    result, _, raw = request(ctx, path=f"/api/groups/{GROUP}/chat")
    assert result == status and json.loads(raw) == {"error_code": code}


@pytest.mark.parametrize("method,path,body,_status,_name,_arguments", ROUTES)
def test_group_session_expiry_during_reply_never_delivers_or_replays(
    groups_http, method, path, body, _status, _name, _arguments,
):
    ctx = groups_http
    pair(ctx)
    ctx["service"].calls.clear()
    ctx["service"].after = lambda: setattr(ctx["clock"], "value", 1001)
    status, _, raw = request(ctx, method, path, body)
    assert status == 401 and json.loads(raw) == {"error_code": "session_refused"}
    assert len(ctx["service"].calls) == 1
