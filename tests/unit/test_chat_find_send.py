"""Human send receipts survive restart, not a change of delivery intent."""

from sqlite3 import connect

import pytest
from memory_service.collaboration import CollaborationRefused, CollaborationRepository
from test_group_chat_memory import AGENTS, GROUP, OWNER, published
from test_group_chat_memory import stored as stored


def dispatch():
    return dict(owner_ref=OWNER, run_id="group-run-" + "7" * 32, group_id=GROUP,
                recipient_ids=list(AGENTS), content="Hello team")


def test_receipt_lookup_is_read_only_before_and_after_restart(stored):
    native, store = stored
    values = dispatch()
    assert store.chat_find_send(**values) is None
    started = store.chat_start_run(**values, host_id="host", message_id="human")
    assert store.chat_find_send(**values) == started
    final = store.chat_finish_run(owner_ref=OWNER, run_id=started["run_id"],
                                  status="cancelled", error_code="group_chat_cancelled")
    store.set_agent_status(owner_ref=OWNER, agent_id=AGENTS[0], status="paused")
    before = store.events(owner_ref=OWNER)
    reopened = CollaborationRepository(native._connect)
    assert reopened.chat_find_send(**values) == final
    assert reopened.chat_find_send(**dict(values, owner_ref="operator://other")) is None
    assert reopened.events(owner_ref=OWNER) == before
    assert len(reopened.chat_messages(owner_ref=OWNER, group_id=GROUP)["messages"]) == 1


def test_receipt_requires_exact_group_content_and_ordered_recipients(stored):
    _, store = stored
    values = dispatch()
    started = store.chat_start_run(**values, host_id="host", message_id="human")
    for changed in (
        {"content": "Hello team "}, {"group_id": "group-" + "e" * 32},
        {"recipient_ids": list(reversed(AGENTS))}, {"recipient_ids": list(AGENTS[:2])},
        {"recipient_ids": [AGENTS[0], AGENTS[0]]}, {"recipient_ids": AGENTS},
    ):
        with pytest.raises(CollaborationRefused):
            store.chat_find_send(**(values | changed))
    assert store.chat_find_send(**values) == started


def test_delegation_without_review_marker_is_not_a_root_send(stored):
    native, store = stored
    _, parent = published(native, store)
    child, _ = published(native, store, "6", target=AGENTS[1], parent=parent["message_id"])
    with pytest.raises(CollaborationRefused):
        store.chat_find_send(**dict(dispatch(), run_id=child["run_id"], recipient_ids=[AGENTS[1]]))


@pytest.mark.parametrize("changed", ["marker", "author", "binding"])
def test_receipt_refuses_inconsistent_message_or_marker(stored, changed):
    native, store = stored
    values = dispatch()
    store.chat_start_run(**values, host_id="host", message_id="human")
    with connect(native.database_path) as db:
        if changed == "marker":
            db.execute("INSERT INTO collaboration_chat_reviews (owner_ref, run_id, kind) "
                       "VALUES (?, ?, 'review')", (OWNER, values["run_id"]))
        elif changed == "author":
            db.execute("UPDATE collaboration_messages SET speaker_agent_id=? "
                       "WHERE message_id='human'", (AGENTS[0],))
        else:
            db.execute("UPDATE collaboration_messages SET request_id='unexpected' "
                       "WHERE message_id='human'")
    with pytest.raises(CollaborationRefused):
        store.chat_find_send(**values)
