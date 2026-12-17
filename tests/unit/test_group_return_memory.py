"""A human may return one marked review to its original author, exactly once."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from sqlite3 import connect
from threading import Barrier

import pytest
from memory_service.collaboration import CollaborationRefused, CollaborationRepository
from memory_service.repository import SqliteMemoryRepository, StoredTurn
from test_group_chat_memory import AGENTS, GROUP, OWNER, published

from shared.group_chat import group_identity_values, group_request_id

AUTHOR, REVIEWER, OTHER = AGENTS


@pytest.fixture
def room(tmp_path):
    native = SqliteMemoryRepository(tmp_path / "group.db")
    store = CollaborationRepository(native._connect)
    for agent in AGENTS:
        store.create_agent(owner_ref=OWNER, agent_id=agent, name=agent[-1], role="Review")
    store.create_group(owner_ref=OWNER, group_id=GROUP, title="Team", agent_ids=AGENTS)
    _, root = published(native, store, target=AUTHOR)
    return native, store, root


def request(suffix, parent, target=AUTHOR, kind="return"):
    return dict(owner_ref=OWNER, run_id="group-run-" + suffix * 32, host_id="host",
                group_id=GROUP, message_id="human-" + suffix, content="Question " + suffix,
                recipient_ids=[target], parent_message_id=parent["message_id"],
                delegation_authorized=True, review_kind=kind)


def publish(native, store, run, *, finish=True):
    target, = run["recipient_ids"]
    suffix = run["run_id"][-1]
    session, _, user = group_identity_values(GROUP, target)
    stamp = "2026-11-16T12:00:0" + suffix + "+00:00"
    native.record_turn(StoredTurn(session_id=session, mission_id=None, user_id=user,
                                  request_content="Question " + suffix, intent="analysis",
                                  response_text="Answer " + suffix, timestamp=stamp))
    reply = store.chat_publish_reply(
        owner_ref=OWNER, run_id=run["run_id"], agent_id=target, message_id="reply-" + suffix,
        response_text="Answer " + suffix, response_request_id=group_request_id(run["run_id"],
                                                                              target),
        record_timestamp=stamp,
    )
    if finish:
        store.chat_finish_run(owner_ref=OWNER, run_id=run["run_id"], status="completed")
    return reply


def messages(store):
    return store.chat_messages(owner_ref=OWNER, group_id=GROUP)["messages"]


def review(native, store, root, *, finish=True):
    run = store.chat_start_run(**request("1", root, REVIEWER, "review"))
    return publish(native, store, run, finish=finish)


def test_return_survives_restart_but_grants_no_following_handoff(room):
    native, store, root = room
    parent = review(*room)
    reopened = CollaborationRepository(native._connect)
    before = messages(reopened)
    assert before[-1]["return_to_agent_id"] == AUTHOR
    assert all("return_to_agent_id" not in row for row in before[:-1])
    for target, kind in ((OTHER, "return"), (REVIEWER, "return"), (AUTHOR, None),
                         (AUTHOR, "review")):
        with pytest.raises(CollaborationRefused):
            reopened.chat_start_run(**request("2", parent, target, kind))
    assert messages(reopened) == before
    values = request("2", parent)
    run = reopened.chat_start_run(**values)
    assert run["depth"] == 2 and run["recipient_ids"] == [AUTHOR]
    assert "return_to_agent_id" not in messages(reopened)[-2]
    final = publish(native, reopened, run)
    again = CollaborationRepository(native._connect)
    assert messages(again)[-1] == {**final, "handoff_closed": True}
    assert again.chat_start_run(**values)["status"] == "completed"
    for kind in (None, "review", "return"):
        with pytest.raises(CollaborationRefused):
            again.chat_start_run(**request("3", final, OTHER, kind))
    assert len(messages(again)) == 6
    events = [event["details"] for event in again.events(owner_ref=OWNER, group_id=GROUP)
              if event["event_type"] == "collaboration.chat_run_started"]
    assert [item.get("review_kind") for item in events] == [None, "review", "return"]
    assert all("Question" not in str(item) for item in events)


def test_storage_rejects_terminal_relay_even_without_host_hint(room, monkeypatch):
    native, store, _ = room
    parent = review(*room)
    final = publish(native, store, store.chat_start_run(**request("2", parent)))
    before = messages(store)
    # Emulate a host without the return check: depth 3 and a distinct
    # recipient would otherwise pass the ordinary delegation policy.
    with monkeypatch.context() as legacy:
        legacy.setattr(store, "_chat_handoff", lambda *_: {})
        with pytest.raises(CollaborationRefused):
            store.chat_start_run(**request("3", final, OTHER, None))
    assert messages(store) == before


def test_competing_hosts_consume_one_parent_even_after_cancellation(room):
    native, store, _ = room
    parent = review(*room)
    barrier = Barrier(2)

    def start(suffix):
        worker = CollaborationRepository(native._connect)
        barrier.wait(timeout=10)
        try:
            return worker.chat_start_run(**(request(suffix, parent) | {"host_id": "h" + suffix}))
        except CollaborationRefused:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(start, ("2", "3")))
    winner, = [item for item in results if item is not None]
    assert len(messages(store)) == 5
    store.chat_finish_run(owner_ref=OWNER, run_id=winner["run_id"], status="cancelled")
    again = CollaborationRepository(native._connect)
    with pytest.raises(CollaborationRefused):
        again.chat_start_run(**request("4", parent))
    assert "return_to_agent_id" not in messages(again)[-2]
    receipt = dict(owner_ref=OWNER, run_id=winner["run_id"], group_id=GROUP,
                   parent_message_id=parent["message_id"], target=AUTHOR,
                   content="Question " + winner["run_id"][-1])
    assert again.chat_find_review(**receipt, review_kind="return")["status"] == "cancelled"
    with pytest.raises(CollaborationRefused):
        again.chat_find_review(**receipt, review_kind="review")


def test_legacy_delegation_and_review_of_review_are_not_returnable(room):
    native, store, root = room
    _, old = published(native, store, "1", target=REVIEWER, parent=root["message_id"])
    deeper = store.chat_start_run(**request("2", old, OTHER, "review"))
    reply = publish(native, store, deeper)
    assert not any("return_to_agent_id" in row for row in messages(store))
    for parent, target in ((root, REVIEWER), (old, AUTHOR), (reply, REVIEWER)):
        with pytest.raises(CollaborationRefused):
            store.chat_start_run(**request("3", parent, target))


def test_incomplete_review_does_not_enable_return(room):
    _, store, _ = room
    parent = review(*room, finish=False)
    assert "return_to_agent_id" not in messages(store)[-1]
    with pytest.raises(CollaborationRefused):
        store.chat_start_run(**request("2", parent))


def test_review_admission_rollback_leaves_first_return_available(room):
    native, store, _ = room
    parent = review(*room)
    before = messages(store)
    # Force an error after the receipt and metadata were written, before commit.
    with closing(connect(native.database_path)) as db:
        db.execute(
            "CREATE TRIGGER fail_event BEFORE INSERT ON collaboration_events "
            "WHEN NEW.event_type='collaboration.chat_run_started' "
            "BEGIN SELECT RAISE(ABORT, 'test'); END"
        )
    with pytest.raises(CollaborationRefused):
        store.chat_start_run(**request("2", parent))
    again = CollaborationRepository(native._connect)
    assert messages(again) == before
    with closing(connect(native.database_path)) as db:
        db.execute("DROP TRIGGER fail_event")
    assert again.chat_start_run(**request("3", parent))["status"] == "running"


def test_review_cannot_bridge_profile_change_from_original_answer(room):
    _, store, _ = room
    for status in ("paused", "active"):
        store.set_agent_status(owner_ref=OWNER, agent_id=AUTHOR, status=status)
    parent = review(*room)
    assert "return_to_agent_id" not in messages(store)[-1]
    with pytest.raises(CollaborationRefused):
        store.chat_start_run(**request("2", parent))


@pytest.mark.parametrize("agent", [AUTHOR, REVIEWER])
def test_stale_profile_does_not_reenable_return_on_resume(room, agent):
    _, store, _ = room
    parent = review(*room)
    for status in ("paused", "active"):
        store.set_agent_status(owner_ref=OWNER, agent_id=agent, status=status)
        assert "return_to_agent_id" not in messages(store)[-1]
        with pytest.raises(CollaborationRefused):
            store.chat_start_run(**request("2", parent))


@pytest.mark.parametrize("change", [
    {"parent_message_id": None, "delegation_authorized": False},
    {"owner_ref": "operator://other"}, {"delegation_authorized": False},
    {"recipient_ids": [AUTHOR, OTHER]}, {"review_kind": True}, {"review_kind": []},
    {"review_kind": "review-again"},
])
def test_invalid_return_changes_neither_receipts_nor_messages(room, change):
    _, store, _ = room
    parent = review(*room)
    before = messages(store)
    with pytest.raises(CollaborationRefused):
        store.chat_start_run(**(request("2", parent) | change))
    assert messages(store) == before
    assert len(store.chat_runs(owner_ref=OWNER, group_id=GROUP)) == 2
