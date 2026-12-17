"""Read and resolve interrupted group sends over loopback without redispatch."""

import json
from contextlib import contextmanager

from test_group_chat_http import GROUP
from test_group_chat_http import groups_http as groups_http
from test_group_review_http_receipt import _http
from test_local_web_http import pair, request
from test_local_web_http import running as running
from test_web_group_chat_flow import open_service, roster

HEADER = {"X-Jarvis-Group-Receipts": "1"}
OLD_HOST = "group-host-" + "e" * 32


def test_interruptions_require_session_csrf_and_exact_opt_in_on_both_pages(groups_http):
    ctx = groups_http
    paths = [f"/api/groups/{GROUP}/interruptions{suffix}" for suffix in ("", "/before/3")]
    for path in paths:
        code, _, raw = request(ctx, "GET", path, headers=HEADER)
        assert code == 401 and json.loads(raw) == {"error_code": "session_refused"}
    pair(ctx)
    ctx["service"].calls.clear()
    for path in paths:
        invalid = HEADER | {"X-Jarvis-CSRF": "0" * 64}
        code, _, raw = request(ctx, "GET", path, headers=invalid)
        assert code == 403 and json.loads(raw) == {"error_code": "csrf_refused"}
        for headers in ({}, {"X-Jarvis-Group-Receipts": "true"},
                        {"X-Jarvis-Group-Receipts": "1, 1"}):
            code, _, raw = request(ctx, "GET", path, headers=headers)
            assert code == 400 and json.loads(raw) == {"error_code": "request_invalid"}
    assert not ctx["service"].calls


@contextmanager
def _host(ctx, root):
    service, profile, peer = open_service(root)
    ctx["server"].analysis_service = service
    try:
        yield service
    finally:
        service.close()
    assert profile.application_turns_reserved == 0 and not peer.payloads


def _admit(store, group, number, target, content):
    # A previous host admitted the message but did not publish a reply.
    run = f"group-run-{number:032x}"
    message = f"chat-message-{number:032x}"
    store.chat_start_run(
        host_id=OLD_HOST, group_id=group, run_id=run, message_id=message,
        content=content, recipient_ids=[target],
    )
    return run, message, target, content


def _page(ctx, group, expected, *, before=None):
    path = f"/api/groups/{group}/interruptions"
    if before is not None:
        path += "/before/" + before
    code, headers, raw = request(ctx, "GET", path, headers=HEADER)
    assert code == 200 and headers["Cache-Control"] == "no-store"
    assert OLD_HOST.encode() not in raw
    page = json.loads(raw)
    assert page["schema_version"] == "jarvis-group-interruptions-v1"
    assert page["group"]["group_id"] == group
    for message, run, original in zip(page["messages"], page["runs"], expected, strict=True):
        run_id, message_id, target, content = original
        assert run == {
            "run_id": run_id, "recipient_ids": [target], "parent_message_id": None,
            "status": "unknown", "error_code": "group_chat_unavailable",
        }
        assert message["interrupted_run_id"] == run_id and message["message_id"] == message_id
        assert message["content"] == content and message["speaker_agent_id"] is None
        assert message["projection"] is None and message["parent_message_id"] is None
    return page


def test_older_interruptions_survive_restart_and_only_selected_run_is_cancelled(running, tmp_path):
    root = tmp_path / "interrupted"
    with _host(running, root) as service:
        pair(running)
        owner = running["auth"].authenticate(running["cookie"].split("=", 1)[1])
        first, second, room = roster(service, owner)
        members = [first["agent_id"], second["agent_id"]]
        group = room["group_id"]
        rooms = service.agent_group_create(owner, title="Sala isolada", agent_ids=members)
        other, = [r["group_id"] for r in rooms["groups"] if r["group_id"] != group]
        store = service._group_chat(owner).coordinator
        # Separate message rowids from run rowids. Group B shares the same members.
        store.post_user_message(group_id=group, message_id="chat-message-" + "f" * 32,
                                content="Sem execução.")
        oldest = _admit(store, group, 1, members[0], "Pedido antigo.")
        foreign = _admit(store, other, 2, members[0], "Somente na outra sala.")
        primary = [_admit(store, group, i, members[i % 2], "Pedido repetido.")
                   for i in range(3, 23)]
        for i in range(23, 44):
            run_id, *_ = _admit(store, group, i, members[1], "Encerrado.")
            store.chat_finish_run(run_id=run_id, status="cancelled",
                                  error_code="group_chat_cancelled")

    run_url = "/api/group-runs/" + oldest[0]
    with _host(running, root):
        recent = _http(running, "GET", f"/api/groups/{group}/chat")
        assert len(recent["runs"]) == 20
        assert all(row["status"] == "cancelled" for row in recent["runs"])
        page = _page(running, group, primary)
        assert page["next_cursor"] == "3"  # Oldest included run, not message 4.
        previous = _page(running, group, [oldest], before=page["next_cursor"])
        assert previous["next_cursor"] is None
        control = _page(running, other, [foreign])
        assert control["next_cursor"] is None
        assert foreign[3] not in json.dumps([page, previous], ensure_ascii=False)
        assert _http(running, "GET", run_url)["status"] == "unknown"
        cancelled = _http(running, "POST", run_url + "/cancel", {})
        assert cancelled["run_id"] == oldest[0] and cancelled["status"] == "cancelled"
        assert cancelled["error_code"] == "group_chat_cancelled"
        assert _page(running, group, [], before="3")["next_cursor"] is None

    with _host(running, root):
        assert _http(running, "GET", run_url) == cancelled
        assert _page(running, group, primary) == dict(page, next_cursor=None)
        assert _page(running, other, [foreign]) == control
        assert _page(running, group, [], before="3")["next_cursor"] is None
