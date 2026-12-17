"""Running group admissions only, paired with their exact human messages."""

from sqlite3 import connect

import pytest
from memory_service.collaboration import CollaborationRefused, CollaborationRepository
from test_group_chat_memory import AGENTS, GROUP, OWNER, published
from test_group_chat_memory import stored as stored


def admit(store, index, *, owner=OWNER, group=GROUP, parent=None):
    return store.chat_start_run(
        owner_ref=owner, group_id=group, run_id=f"group-run-{index:032x}",
        message_id=f"human-{index}", host_id="host", content=f"Message {index}",
        recipient_ids=[AGENTS[1]], parent_message_id=parent,
        delegation_authorized=parent is not None,
    )


def test_filter_running_before_paging_by_run_not_message_rowid(stored):
    native, store = stored
    expected = []
    for index in range(23):
        store.post_user_message(owner_ref=OWNER, group_id=GROUP, message_id=f"other-{index}",
                                content="Not a delivery")
        expected.append(admit(store, index))
    for index in range(23, 45):
        run = admit(store, index)
        store.chat_finish_run(owner_ref=OWNER, run_id=run["run_id"],
                              status="failed" if index % 2 else "cancelled")
    store.set_agent_status(owner_ref=OWNER, agent_id=AGENTS[1], status="paused")
    before = store.events(owner_ref=OWNER)
    reopened = CollaborationRepository(native._connect)
    first = reopened.chat_unfinished(owner_ref=OWNER, group_id=GROUP)
    assert first["runs"] == expected[3:]
    assert first["next_cursor"] == "4"
    last = reopened.chat_unfinished(owner_ref=OWNER, group_id=GROUP, before=first["next_cursor"])
    assert last["runs"] == expected[:3] and last["next_cursor"] is None
    messages = last["messages"] + first["messages"]
    assert len(messages) == len(expected)
    for index, (message, run) in enumerate(zip(messages, expected, strict=True)):
        assert message["message_id"] == run["message_id"]
        assert message["run_id"] == run["run_id"] and message["speaker_agent_id"] is None
        assert message["content"] == f"Message {index}"
    assert reopened.events(owner_ref=OWNER) == before


def test_filter_owner_and_group_even_when_identifiers_repeat(stored):
    _, store = stored
    other, room = "operator://elsewhere", "group-" + "c" * 32
    for agent in AGENTS:
        store.create_agent(owner_ref=other, agent_id=agent, name=agent[-1], role="Review")
    for owner, group in ((other, GROUP), (OWNER, room)):
        store.create_group(owner_ref=owner, group_id=group, title="Other", agent_ids=AGENTS)
    assert store.chat_unfinished(owner_ref=OWNER, group_id=GROUP) == {
        "runs": [], "messages": [], "next_cursor": None,
    }
    rows = [admit(store, 1), admit(store, 1, owner=other), admit(store, 2, group=room)]
    for row in rows:
        owner, group = row["owner_ref"], row["group_id"]
        page = store.chat_unfinished(owner_ref=owner, group_id=group)
        assert page["runs"] == [row] and page["next_cursor"] is None
        message, = page["messages"]
        assert (message["owner_ref"], message["group_id"]) == (owner, group)
    with pytest.raises(CollaborationRefused):
        store.chat_unfinished(owner_ref=other, group_id=room)


@pytest.mark.parametrize("cursor", [1, True, "", "0", "01", "-1", "2\n", "２", str(2**63)])
def test_invalid_cursor_is_not_a_first_page(stored, cursor):
    _, store = stored
    with pytest.raises(CollaborationRefused):
        store.chat_unfinished(owner_ref=OWNER, group_id=GROUP, before=cursor)


def test_delegation_requires_an_exact_agent_parent_in_the_same_room(stored):
    native, store = stored
    original, response = published(native, store)
    child = admit(store, 1, parent=response["message_id"])
    page = store.chat_unfinished(owner_ref=OWNER, group_id=GROUP)
    assert page["runs"] == [child]
    message, = page["messages"]
    assert message["parent_message_id"] == response["message_id"]
    with connect(native.database_path) as db:
        db.execute("UPDATE collaboration_chat_runs SET parent_message_id=? WHERE run_id=?",
                   (original["message_id"], child["run_id"]))
    with pytest.raises(CollaborationRefused):
        store.chat_unfinished(owner_ref=OWNER, group_id=GROUP)


def test_mismatched_human_author_is_not_skipped(stored):
    native, store = stored
    run = admit(store, 1)
    with connect(native.database_path) as db:
        db.execute("UPDATE collaboration_messages SET speaker_agent_id=? WHERE message_id=?",
                   (AGENTS[0], run["message_id"]))
    with pytest.raises(CollaborationRefused):
        store.chat_unfinished(owner_ref=OWNER, group_id=GROUP)
