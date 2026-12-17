"""Loopback admission of an explicit final handoff; no provider is connected."""

import http.client
import json
import socket

import pytest
from test_group_chat_http import AGENT, GROUP, MESSAGE, OTHER
from test_group_chat_http import groups_http as groups_http
from test_group_review_http_receipt import _http, _join, review
from test_local_web_http import pair, request
from test_local_web_http import running as running
from test_web_group_chat_flow import open_service, replies, roster

from apps.jarvis_api.group_chat_projection import public_reply_text
from apps.jarvis_api.local_server import LocalWebHandler

PATH = f"/api/groups/{GROUP}/messages"
RETURN_HEADER = "X-Jarvis-Review-Return"
BODY = {
    "content": "Finalize com base no parecer.",
    "recipient_ids": [AGENT],
    "parent_message_id": MESSAGE,
    "consent": True,
    "delegation_consent": True,
    "review_key": "1" * 32,
    "return_review": True,
}


def test_return_is_explicit_and_dispatched_once_as_paired_identity(groups_http):
    ctx = groups_http
    pair(ctx)
    calls = ctx["service"].calls
    calls.clear()
    ordinary = {k: v for k, v in BODY.items() if k != "return_review"}
    for body in (ordinary, BODY):
        code, headers, raw = request(ctx, "POST", PATH, body)
        assert code == 202 and headers["Cache-Control"] == "no-store"
        assert BODY["review_key"].encode() not in raw
        assert len(calls) == 1
        name, (identity, group_id, payload) = calls.pop()
        assert name == "group_send" and group_id == GROUP and payload == body
        assert identity is ctx["auth"].authenticate(ctx["cookie"].split("=", 1)[1])


def test_incomplete_or_ambiguous_returns_never_downgrade_to_delegation(groups_http):
    ctx = groups_http
    pair(ctx)
    ctx["service"].calls.clear()
    invalid = [
        BODY | {"return_review": value}
        for value in (None, False, 0, 1, "true", [], {})
    ] + [
        {k: v for k, v in BODY.items() if k != missing}
        for missing in BODY.keys() - {"return_review"}
    ] + [
        BODY | {"review_key": None}, BODY | {"review_key": "x" * 32},
        BODY | {"parent_message_id": None}, BODY | {"parent_message_id": "other"},
        BODY | {"recipient_ids": []}, BODY | {"recipient_ids": [AGENT, OTHER]},
        BODY | {"recipient_ids": ["other"]}, BODY | {"consent": 1},
        BODY | {"delegation_consent": 1}, BODY | {"delegation_consent": False},
        BODY | {"return_to_agent_id": OTHER}, BODY | {"handoff_closed": False},
    ]
    for body in invalid:
        code, _, raw = request(ctx, "POST", PATH, body)
        assert code == 400 and json.loads(raw) == {"error_code": "request_invalid"}, body
    duplicate = json.dumps(BODY)[:-1] + ', "return_review": true}'
    assert request(ctx, "POST", PATH, duplicate.encode(),
                   headers={"Content-Type": "application/json"})[0] == 400
    assert request(ctx, "POST", PATH, BODY, headers={"X-Jarvis-CSRF": "0" * 64})[0] == 403
    assert request(ctx, "POST", "/api/tickets", {"return_review": True})[0] == 400
    assert not ctx["service"].calls


def _return_page(ctx, path):
    code, headers, raw = request(ctx, "GET", path, headers={RETURN_HEADER: "1"})
    assert code == 200 and headers["Cache-Control"] == "no-store"
    return json.loads(raw)


def test_return_hints_require_exact_opt_in_on_current_and_older_pages(groups_http):
    ctx = groups_http
    pair(ctx)
    service = ctx["service"]
    legacy = service.page() | {"messages": [
        {"message_id": MESSAGE, "speaker_agent_id": OTHER, "content": "Parecer."},
        {"message_id": "chat-message-" + "f" * 32, "speaker_agent_id": AGENT, "content": "Fim."},
    ]}
    extended = legacy | {"messages": [
        legacy["messages"][0] | {"return_to_agent_id": AGENT},
        legacy["messages"][1] | {"handoff_closed": True},
    ]}
    service.page = lambda: extended
    for suffix in ("", "/before/7"):
        path = f"/api/groups/{GROUP}/chat" + suffix
        for headers in ({}, {RETURN_HEADER: "true"}, {RETURN_HEADER: "1, 0"}):
            code, _, raw = request(ctx, "GET", path, headers=headers)
            assert code == 200 and json.loads(raw) == legacy
        opted_in = _return_page(ctx, path)
        assert opted_in == extended and opted_in["messages"][1]["handoff_closed"] is True
        bad_csrf = {RETURN_HEADER: "1", "X-Jarvis-CSRF": "0" * 64}
        assert request(ctx, "GET", path, headers=bad_csrf)[0] == 403


def test_lost_final_ack_recovers_by_get_after_restart_without_reopening_review(
    running, tmp_path, monkeypatch,
):
    # Independent client vector for jarvis-review-return-v1: plus 32 ASCII ones.
    run_id = "group-run-cc50c644379408eeb692c7084dc3cf48"
    root = tmp_path / "owned"
    service, profile, peer = open_service(root, maximum=3)
    running["server"].analysis_service = service
    try:
        pair(running)
        owner = running["auth"].authenticate(running["cookie"].split("=", 1)[1])
        author, reviewer, group = roster(service, owner)
        path = f"/api/groups/{group['group_id']}"
        chat, post = path + "/chat", path + "/messages"
        _http(running, "POST", post, {
            "content": "Meu marcador é turquesa.", "recipient_ids": [author["agent_id"]],
            "consent": True, "parent_message_id": None, "delegation_consent": False,
        }, 202)
        _join(service)
        first, = replies(_http(running, "GET", chat))
        _http(running, "POST", post, review(reviewer["agent_id"], first["message_id"]), 202)
        _join(service)
        _, opinion = replies(_return_page(running, chat))
        assert opinion["return_to_agent_id"] == author["agent_id"]
        assert "return_to_agent_id" not in replies(_http(running, "GET", chat))[-1]
        body = BODY | {"recipient_ids": [author["agent_id"]],
                       "parent_message_id": opinion["message_id"]}
        original = LocalWebHandler._reply
        dropped = []

        def drop_final_ack(handler, status, *args, **kwargs):
            if handler.path == post and status == 202:
                dropped.append((handler.command, status))
                handler.close_connection = True
                handler.connection.shutdown(socket.SHUT_WR)
                return
            return original(handler, status, *args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(LocalWebHandler, "_reply", drop_final_ack)
            with pytest.raises(http.client.RemoteDisconnected):
                request(running, "POST", post, body)
        assert dropped == [("POST", 202)]
        _join(service)
        assert len(peer.payloads) == profile.application_turns_reserved == 3
        sent = peer.payloads[-1]
        assert sent["tools"] == [] and "history" not in sent
        assert sent["conversation_recall"]["records"] == []
        assert "turquesa" not in json.dumps(sent)
        assert json.loads(sent["agent_context"]["peer_context"]) == [{
            "speaker_agent_id": reviewer["agent_id"],
            "content": public_reply_text(opinion["projection"]["result"]),
        }]
    finally:
        service.close()

    reopened, fresh, other_peer = open_service(root)
    running["server"].analysis_service = reopened
    try:
        receipt = _http(running, "GET", "/api/group-runs/" + run_id)
        assert receipt["status"] == "completed" and receipt["run_id"] == run_id
        assert receipt["recipient_ids"] == body["recipient_ids"]
        assert receipt["parent_message_id"] == opinion["message_id"]
        assert BODY["review_key"] not in json.dumps(receipt)
        page = _return_page(running, chat)
        _, consumed, final = replies(page)
        assert "return_to_agent_id" not in consumed
        assert final["handoff_closed"] is True and "return_to_agent_id" not in final
        assert "handoff_closed" not in replies(_http(running, "GET", chat))[-1]
        assert final["speaker_agent_id"] == author["agent_id"]
        assert final["parent_message_id"] == opinion["message_id"]
        assert _http(running, "POST", post, body, 202) == receipt
        for invalid in (body | {"review_key": "2" * 32}, body | {"content": "Outra tarefa."}):
            assert _http(running, "POST", post, invalid, 403) == {
                "error_code": "group_chat_refused",
            }
        assert _return_page(running, chat) == page
        assert fresh.application_turns_reserved == 0 and not other_peer.payloads
    finally:
        reopened.close()
