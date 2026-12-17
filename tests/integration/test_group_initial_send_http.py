"""Initial group admission and lost acknowledgements over loopback, Core and SQLite."""

import http.client
import json
import socket
from hashlib import sha256
from threading import Event

import pytest
from test_group_chat_http import AGENT, GROUP, MESSAGE, SEND
from test_group_chat_http import groups_http as groups_http
from test_group_review_http_receipt import _http, _join
from test_local_dialogue_tools_web import GREETING
from test_local_web_http import pair, request
from test_local_web_http import running as running
from test_web_group_chat_flow import open_service, replies, roster

from apps.jarvis_api.local_server import LocalWebHandler

KEY = "0123456789abcdef" * 2
# Derive the recovery URL independently: the client never receives the POST result.
RUN = "group-run-" + sha256(("jarvis-group-send-v1:" + KEY).encode("ascii")).hexdigest()[:32]


def test_initial_key_is_optional_but_invalid_keys_never_fall_back_to_legacy(groups_http):
    ctx = groups_http
    pair(ctx)
    calls = ctx["service"].calls
    calls.clear()
    path = f"/api/groups/{GROUP}/messages"
    keyed = SEND | {"send_key": KEY}
    for body in (SEND, keyed):
        code, _, raw = request(ctx, "POST", path, body)
        assert code == 202 and KEY.encode() not in raw
        assert len(calls) == 1
        name, (_, group, payload) = calls.pop()
        assert (name, group, payload) == ("group_send", GROUP, body)
    invalid = [{"send_key": key} for key in (
        None, True, 1, [], {}, "", KEY[:-1], KEY + "0", KEY.upper(), "x" * 32, KEY + "\n",
    )] + [
        {"recipient_ids": [AGENT], "parent_message_id": MESSAGE, "delegation_consent": True},
        {"recipient_ids": [AGENT], "parent_message_id": MESSAGE, "delegation_consent": True,
         "review_key": KEY},
    ]
    for change in invalid:
        code, _, raw = request(ctx, "POST", path, keyed | change)
        assert code == 400 and json.loads(raw) == {"error_code": "request_invalid"}, change
    assert request(ctx, "POST", path, keyed, headers={"X-Jarvis-CSRF": "0" * 64})[0] == 403
    assert not calls


@pytest.mark.parametrize("cancel", [False, True], ids=["completed", "cancelled"])
def test_lost_initial_ack_recovers_exact_terminal_receipt_after_restart(
    running, tmp_path, monkeypatch, cancel,
):
    root = tmp_path / "owned"
    service, profile, peer = open_service(root, maximum=1)
    running["server"].analysis_service = service
    entered, release = Event(), Event()
    run_url = "/api/group-runs/" + RUN
    try:
        code, headers, shell = request(running, path="/")
        assert code == 200 and headers["Cache-Control"] == "no-store"
        assert shell.count(b'data-group-send-receipts="true"') == 1
        assert b'data-group-send-receipts="false"' not in shell
        pair(running)
        owner = running["auth"].authenticate(running["cookie"].split("=", 1)[1])
        first, other, group = roster(service, owner)
        path = f"/api/groups/{group['group_id']}"
        post, chat = path + "/messages", path + "/chat"
        body = dict(content=GREETING, recipient_ids=[first["agent_id"]], consent=True,
                    parent_message_id=None, delegation_consent=False, send_key=KEY)
        original = LocalWebHandler._reply
        dropped = []

        def drop_ack(handler, status, *args, **kwargs):
            if handler.path == post and status == 202:
                dropped.append((handler.command, status))
                handler.close_connection = True
                handler.connection.shutdown(socket.SHUT_WR)
                return
            return original(handler, status, *args, **kwargs)

        if cancel:
            infer = peer.infer

            def held(value, *, cancellation=None):
                result = infer(value, cancellation=cancellation)
                entered.set()
                assert release.wait(15)
                return result

            monkeypatch.setattr(peer, "infer", held)
        with monkeypatch.context() as patch:
            patch.setattr(LocalWebHandler, "_reply", drop_ack)
            with pytest.raises(http.client.RemoteDisconnected):
                request(running, "POST", post, body)
        assert dropped == [("POST", 202)]
        if cancel:
            assert entered.wait(10)
            assert _http(running, "GET", run_url)["status"] == "running"
            assert _http(running, "POST", run_url + "/cancel", {})["run_id"] == RUN
            release.set()
        _join(service)
        assert len(peer.payloads) == profile.application_turns_reserved == 1
    finally:
        release.set()
        service.close()

    # First recovery lookup uses a new service over the same SQLite workspace.
    # The fresh synthetic profile has spare budget, so exhaustion cannot mask a replay.
    reopened, fresh, new_peer = open_service(root)
    running["server"].analysis_service = reopened
    try:
        receipt = _http(running, "GET", run_url)
        assert receipt == {
            "schema_version": "jarvis-group-run-v1", "run_id": RUN,
            "status": "cancelled" if cancel else "completed",
            "error_code": "group_chat_cancelled" if cancel else None,
            "recipient_ids": body["recipient_ids"], "parent_message_id": None,
        }
        page = _http(running, "GET", chat)
        assert KEY not in json.dumps(page)
        assert page["runs"] == [{k: v for k, v in receipt.items() if k != "schema_version"}]
        assert len(page["messages"]) == (1 if cancel else 2)
        assert page["messages"][0]["content"] == GREETING
        if cancel:
            assert not replies(page)
        else:
            reply, = replies(page)
            assert reply["speaker_agent_id"] == first["agent_id"]
            assert reply["projection"]["result"]["query"] == GREETING
        assert _http(running, "POST", post, body, 202) == receipt
        for change in ({"content": "Outra mensagem."}, {"recipient_ids": [other["agent_id"]]}):
            assert _http(running, "POST", post, body | change, 403) == {
                "error_code": "group_chat_refused",
            }
        assert _http(running, "GET", run_url) == receipt
        assert _http(running, "GET", chat) == page
        assert fresh.application_turns_reserved == 0 and not new_peer.payloads
    finally:
        reopened.close()


def test_interruption_links_to_exact_human_message_only_on_negotiated_read(running, tmp_path):
    root = tmp_path / "paused"
    service, profile, peer = open_service(root)
    running["server"].analysis_service = service
    try:
        pair(running)
        owner = running["auth"].authenticate(running["cookie"].split("=", 1)[1])
        first, other, group = roster(service, owner)
        chat = f"/api/groups/{group['group_id']}/chat"
        database = service._group_chat(owner).coordinator
        for char, agent in (("a", first), ("b", other)):
            # Identical text is insufficient to select the interrupted request.
            run = "group-run-" + char * 32
            database.chat_start_run(
                run_id=run, host_id="group-host-" + "c" * 32,
                group_id=group["group_id"], content=GREETING,
                message_id="chat-message-" + char * 32, recipient_ids=[agent["agent_id"]],
            )
        database.chat_finish_run(run_id=run, status="cancelled", error_code="group_chat_cancelled")
        assert not profile.application_turns_reserved and not peer.payloads
    finally:
        service.close()

    service, profile, peer = open_service(root)
    running["server"].analysis_service = service
    try:
        legacy = _http(running, "GET", chat)
        assert len(legacy["messages"]) == 2
        assert all("interrupted_run_id" not in row for row in legacy["messages"])

        def read():
            status, _, data = request(
                running, "GET", chat, headers={"X-Jarvis-Group-Receipts": "1"},
            )
            assert status == 200
            return json.loads(data)

        page = read()
        selected = "group-run-" + "a" * 32
        assert page["messages"][0]["interrupted_run_id"] == selected
        assert page["messages"][1] == legacy["messages"][1]
        run_url = "/api/group-runs/" + selected
        assert _http(running, "GET", run_url)["status"] == "unknown"
        assert _http(running, "POST", run_url + "/cancel", {})["status"] == "cancelled"
        assert read()["messages"] == legacy["messages"]
        assert not profile.application_turns_reserved and not peer.payloads
    finally:
        service.close()
