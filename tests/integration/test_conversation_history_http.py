"""HTTP history boundary; synthetic service, no account, model or canonical store."""

import json
import threading

import pytest
from test_local_web_http import FakeService, pair, request
from test_local_web_http import running as running

from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.local_server import create_server

CONVERSATION = "conversation-" + "a" * 32


class HistoryService(FakeService):
    history_enabled = True

    def conversation_list(self, identity, before=None):
        self._call("history_list", identity, before)
        return {"schema_version": "jarvis-local-conversation-list-v1",
                "selected_conversation_id": CONVERSATION,
                "conversations": [{"conversation_id": CONVERSATION,
                                   "created_at": "2026-11-15T12:00:00Z"}],
                "next_cursor": None}

    def conversation_previews(self, identity, before=None):
        self._call("history_previews", identity, before)
        return {"schema_version": "jarvis-local-conversation-previews-v1", "previews": {}}

    def conversation_create(self, identity):
        self._call("history_create", identity)
        return self.selection()

    def conversation_select(self, identity, conversation_id):
        self._call("history_select", identity, conversation_id)
        return self.selection()

    def conversation_turns(self, identity, conversation_id, before=None):
        self._call("history_turns", identity, conversation_id, before)
        return {"schema_version": "jarvis-local-conversation-turns-v1",
                "conversation_id": CONVERSATION, "turns": [], "next_cursor": None}

    @staticmethod
    def selection():
        return {"schema_version": "jarvis-local-conversation-selection-v1",
                "conversation_id": CONVERSATION}


@pytest.fixture
def history(running):
    running["server"].analysis_service = HistoryService()
    running["service"] = running["server"].analysis_service
    return running


@pytest.mark.parametrize("method,path,body,code,name,arguments", [
    ("GET", "/api/conversations", None, 200, "history_list", (None,)),
    ("GET", "/api/conversations/page/7", None, 200, "history_list", ("7",)),
    ("GET", "/api/conversations/previews", None, 200, "history_previews", (None,)),
    ("GET", "/api/conversations/previews/page/7", None, 200, "history_previews", ("7",)),
    ("POST", "/api/conversations", {}, 201, "history_create", ()),
    ("POST", f"/api/conversations/{CONVERSATION}/select", {}, 200,
     "history_select", (CONVERSATION,)),
    ("GET", f"/api/conversations/{CONVERSATION}/turns", None, 200,
     "history_turns", (CONVERSATION, None)),
    ("GET", f"/api/conversations/{CONVERSATION}/turns/before/12", None, 200,
     "history_turns", (CONVERSATION, "12")),
])
def test_history_routes_bind_only_server_identity(
    history, method, path, body, code, name, arguments,
):
    pair(history)
    history["service"].calls.clear()
    status, headers, raw = request(history, method, path, body)
    assert status == code
    assert json.loads(raw)["schema_version"].startswith("jarvis-local-conversation-")
    assert headers["Cache-Control"] == "no-store"
    calls = history["service"].calls
    assert len(calls) == 1 and calls[0][0] == name
    assert calls[0][1][0] is history["auth"].authenticate(history["cookie"].split("=", 1)[1])
    assert calls[0][1][1:] == arguments


@pytest.mark.parametrize("method,path,body", [
    ("GET", "/api/conversations", None),
    ("GET", "/api/conversations/previews", None),
    ("GET", f"/api/conversations/{CONVERSATION}/turns", None),
    ("POST", "/api/conversations", {}),
    ("POST", f"/api/conversations/{CONVERSATION}/select", {}),
])
@pytest.mark.parametrize("attack", ["unpaired", "csrf", "origin", "client", "expired"])
def test_history_denials_never_call_service(history, method, path, body, attack):
    if attack != "unpaired":
        pair(history)
    headers = {}
    if attack == "csrf":
        headers["X-Jarvis-CSRF"] = "0" * 64
    elif attack == "origin":
        headers["Origin"] = "https://synthetic.invalid"
    elif attack == "client":
        headers["X-Jarvis-Client"] = "other"
    elif attack == "expired":
        history["clock"].value += 900
    history["service"].calls.clear()
    assert request(history, method, path, body, headers=headers)[0] in {401, 403}
    assert history["service"].calls == []


@pytest.mark.parametrize("path", [
    "/api/conversations?before=7", "/api/conversations/page/0", "/api/conversations/page/01",
    "/api/conversations/page/-1", "/api/conversations/page/1.5",
    "/api/conversations/previews/page/0", "/api/conversations/previews/page/01",
    "/api/conversations/page/" + "9" * 21,
    f"/api/conversations/{CONVERSATION.upper()}/turns",
    f"/api/conversations/{CONVERSATION}/turns/before/0",
    f"/api/conversations/{CONVERSATION}/turns/before/01",
    f"/api/conversations/{CONVERSATION}/turns/before/" + "9" * 21,
    f"/api/conversations/{CONVERSATION}/turns/", "/api/conversations/../../memory.db/turns",
])
def test_history_paths_are_exact_and_cannot_select_store_or_identity(history, path):
    pair(history)
    history["service"].calls.clear()
    assert request(history, "GET", path)[0] == 400
    assert history["service"].calls == []


@pytest.mark.parametrize("path", [
    "/api/conversations", f"/api/conversations/{CONVERSATION}/select",
])
@pytest.mark.parametrize("body", [{"identity": "other"}, {"runtime": "private"}, {"consent": True},
                                 {"conversation_id": CONVERSATION}, {"before": "1"}])
def test_history_mutations_reject_extra_fields(history, path, body):
    pair(history)
    history["service"].calls.clear()
    assert request(history, "POST", path, body)[0] == 400
    assert history["service"].calls == []


@pytest.mark.parametrize("code,status", [("conversation_history_disabled", 409),
                                      ("conversation_history_refused", 403),
                                      ("conversation_history_unavailable", 503),
                                      ("analysis_busy", 409)])
def test_history_fixed_errors_have_no_private_exception_text(history, code, status):
    pair(history)
    history["service"].error = LocalWebRejected(code)
    response = request(history, "POST", f"/api/conversations/{CONVERSATION}/select", {})
    assert response[0] == status and json.loads(response[2]) == {"error_code": code}


def test_history_auth_retirement_fences_late_response(history):
    pair(history)
    token = history["cookie"].split("=", 1)[1]
    history["service"].after = lambda: history["auth"].revoke(token)
    status, _, raw = request(history, "GET", "/api/conversations")
    assert status == 401 and json.loads(raw) == {"error_code": "session_refused"}


@pytest.mark.parametrize("enabled", [False, True, "true"])
def test_html_advertises_only_explicit_host_history_capability(history, enabled):
    history["service"].history_enabled = enabled
    status, _, raw = request(history, "GET", "/", client=False)
    assert status == 200
    expected = (b'data-history-enabled="true"' if enabled is True
                else b'data-history-enabled="false"')
    assert expected in raw
    assert b"csrf_token" not in raw and history["auth"].pairing_secret.encode() not in raw


@pytest.mark.parametrize("enabled", [False, 1, "true"])
@pytest.mark.parametrize("method,path,body", [("GET", "/api/conversations", None),
                                           ("POST", "/api/conversations", {})])
def test_history_surface_stays_disabled_without_exact_host_opt_in(history, enabled, method,
                                                                path, body):
    pair(history)
    history["service"].history_enabled = enabled
    history["service"].calls.clear()
    status, _, raw = request(history, method, path, body)
    assert status == 409 and json.loads(raw) == {"error_code": "conversation_history_disabled"}
    assert history["service"].calls == []


def test_new_server_requires_fresh_pairing_before_history_access(history):
    _, previous = pair(history)
    old_cookie, old_csrf = history["cookie"], history["csrf"]
    old_pairing = history["auth"].pairing_secret
    # This proves server authentication isolation, not durable store semantics.
    service = HistoryService()
    server = create_server(service)
    thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=0.01), daemon=True)
    thread.start()
    other = {"server": server, "auth": server.auth,
             "origin": f"http://127.0.0.1:{server.server_port}",
             "cookie": old_cookie, "csrf": old_csrf}
    try:
        assert request(other, "GET", "/api/conversations")[0] == 401
        assert service.calls == []
        del other["cookie"], other["csrf"]
        assert request(other, "POST", "/api/pair", {"secret": old_pairing})[0] == 403
        _, fresh = pair(other)
        assert fresh["session_ref"] != previous["session_ref"]
        assert fresh["expires_in_seconds"] == 900 and other["cookie"] != old_cookie
        status, _, raw = request(other, "GET", "/api/conversations")
        assert status == 200
        assert json.loads(raw)["conversations"][0]["conversation_id"] == CONVERSATION
    finally:
        server.shutdown()
        server.server_close()
        thread.join(2)
        assert not thread.is_alive()


class BoundTicketService(HistoryService):
    selected_conversation = CONVERSATION

    def issue_bound_ticket(self, identity, mode, *, expected_conversation_id, consent=False):
        self._call("issue_bound", identity, mode, expected_conversation_id, consent)
        if expected_conversation_id != self.selected_conversation:
            raise LocalWebRejected("conversation_history_refused")
        return FakeService.issue_ticket(self, identity)

    def issue_generative_ticket(self, identity, *, consent=False):
        self._call("legacy_generative", identity, consent)
        return FakeService.issue_ticket(self, identity)

    def issue_conversation_ticket(self, identity, *, consent=False):
        self._call("legacy_conversation", identity, consent)
        return FakeService.issue_ticket(self, identity)

    def issue_dialogue_ticket(self, identity, *, consent=False):
        self._call("legacy_dialogue", identity, consent)
        return FakeService.issue_ticket(self, identity)


TICKET_ROUTES = [("/api/tickets", "native", {}),
                 ("/api/generative-tickets", "generative", {"consent": True}),
                 ("/api/conversation-tickets", "conversation", {"consent": True}),
                 ("/api/dialogue-tickets", "dialogue", {"consent": True})]


@pytest.fixture
def bound(history):
    history["server"].analysis_service = BoundTicketService()
    history["service"] = history["server"].analysis_service
    pair(history)
    history["service"].calls.clear()
    return history


@pytest.mark.parametrize("path,mode,body", TICKET_ROUTES)
@pytest.mark.parametrize("selected", [None, CONVERSATION])
def test_ticket_routes_forward_exact_confirmed_selection_atomically(bound, path, mode, body,
                                                                   selected):
    bound["service"].selected_conversation = selected
    status, _, _ = request(bound, "POST", path, body,
                           headers={"X-Jarvis-Conversation": selected or "none"})
    assert status == 201
    name, arguments = bound["service"].calls[0]
    assert name == "issue_bound" and arguments[1:] == (mode, selected, mode != "native")
    assert not any(name.startswith("legacy_") for name, _ in bound["service"].calls)


@pytest.mark.parametrize("path,mode,body", TICKET_ROUTES)
@pytest.mark.parametrize("header", [None, "", "None", "other", CONVERSATION.upper(),
                                  "conversation-" + "a" * 31, CONVERSATION + "a"])
def test_history_ticket_requires_exact_selection_header_before_service(bound, path, mode,
                                                                     body, header):
    headers = {} if header is None else {"X-Jarvis-Conversation": header}
    status, _, raw = request(bound, "POST", path, body, headers=headers)
    assert status == 403 and json.loads(raw) == {"error_code": "conversation_history_refused"}
    assert bound["service"].calls == [] and bound["service"].ticket is None


@pytest.mark.parametrize("path,mode,body", TICKET_ROUTES)
def test_stale_selection_refusal_never_falls_back_to_legacy_issuance(bound, path, mode, body):
    bound["service"].selected_conversation = "conversation-" + "b" * 32
    status, _, raw = request(bound, "POST", path, body,
                             headers={"X-Jarvis-Conversation": CONVERSATION})
    assert status == 403 and json.loads(raw) == {"error_code": "conversation_history_refused"}
    assert [name for name, _ in bound["service"].calls] == ["issue_bound"]
    assert bound["service"].ticket is None


@pytest.mark.parametrize("path,mode,body", TICKET_ROUTES)
@pytest.mark.parametrize("header", [None, "invalid-but-unused"])
def test_legacy_hosts_do_not_require_or_interpret_selection_header(bound, path, mode, body, header):
    bound["service"].history_enabled = False
    headers = {} if header is None else {"X-Jarvis-Conversation": header}
    status, _, _ = request(bound, "POST", path, body, headers=headers)
    assert status == 201
    assert not any(name == "issue_bound" for name, _ in bound["service"].calls)


@pytest.mark.parametrize("attack", ["csrf", "origin"])
def test_selection_header_is_context_not_a_replacement_for_auth(bound, attack):
    headers = {"X-Jarvis-Conversation": CONVERSATION}
    headers["X-Jarvis-CSRF" if attack == "csrf" else "Origin"] = "invalid"
    assert request(bound, "POST", "/api/tickets", {}, headers=headers)[0] == 403
    assert bound["service"].calls == [] and bound["service"].ticket is None
