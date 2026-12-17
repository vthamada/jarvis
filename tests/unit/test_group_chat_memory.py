"""Canonical chat delivery metadata, with no second transcript or grant store."""

from sqlite3 import connect

import pytest
from memory_service.collaboration import CollaborationRefused, CollaborationRepository
from memory_service.repository import SqliteMemoryRepository, StoredTurn

from shared.group_chat import group_identity_values, group_request_id

OWNER = "operator://local-workspace"
GROUP = "group-" + "a" * 32
AGENTS = tuple("agent-" + char * 32 for char in "bcd")


@pytest.fixture
def stored(tmp_path):
    native = SqliteMemoryRepository(tmp_path / "memory.db")
    store = CollaborationRepository(native._connect)
    for agent in AGENTS:
        store.create_agent(owner_ref=OWNER, agent_id=agent, name=agent[-1], role="Review")
    store.create_group(owner_ref=OWNER, group_id=GROUP, title="Team", agent_ids=AGENTS)
    return native, store


def start(store, suffix="e", **changes):
    return store.chat_start_run(owner_ref=OWNER, run_id="group-run-" + suffix * 32,
                                host_id="host-" + "f" * 32, group_id=GROUP,
                                message_id="message-" + suffix * 32, content="Hello team",
                                recipient_ids=[AGENTS[0]], **changes)


def test_chat_start_is_atomic_and_restart_preserves_human_message(stored):
    native, store = stored
    row = start(store)
    assert row["status"] == "running" and row["depth"] == 0
    assert row["recipient_revisions"] == {AGENTS[0]: 0}
    assert start(store) == row
    again = CollaborationRepository(native._connect)
    assert again.chat_get_run(owner_ref=OWNER, run_id=row["run_id"]) == row
    page = again.chat_messages(owner_ref=OWNER, group_id=GROUP)
    assert len(page["messages"]) == 1 and page["next_cursor"] is None
    assert page["messages"][0]["content"] == "Hello team"
    assert page["messages"][0]["speaker_agent_id"] is None
    assert page["messages"][0]["run_id"] == row["run_id"]
    with connect(native.database_path) as connection:
        assert connection.execute("SELECT count(*) FROM interaction_turns").fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM collaboration_grants").fetchone()[0] == 0


def test_started_run_cannot_be_completed_without_all_replies(stored):
    _, store = stored
    run = start(store)
    with pytest.raises(CollaborationRefused):
        store.chat_finish_run(owner_ref=OWNER, run_id=run["run_id"], status="completed")
    assert store.chat_get_run(owner_ref=OWNER, run_id=run["run_id"])["status"] == "running"
    finished = store.chat_finish_run(owner_ref=OWNER, run_id=run["run_id"],
                                     status="cancelled", error_code="group_chat_cancelled")
    assert finished["status"] == "cancelled"
    assert store.chat_finish_run(owner_ref=OWNER, run_id=run["run_id"], status="cancelled",
                                 error_code="group_chat_cancelled") == finished
    with pytest.raises(CollaborationRefused):
        store.chat_finish_run(owner_ref=OWNER, run_id=run["run_id"], status="failed")


@pytest.mark.parametrize("members", [[], [AGENTS[0]] * 2, ["other"], list(AGENTS) + ["x"],
                                     [[]], [True], [None]])
def test_invalid_recipients_create_neither_run_nor_message(stored, members):
    _, store = stored
    with pytest.raises(CollaborationRefused):
        store.chat_start_run(owner_ref=OWNER, run_id="group-run-" + "e" * 32,
                             host_id="host", group_id=GROUP, message_id="human", content="Hello",
                             recipient_ids=members)
    assert store.chat_runs(owner_ref=OWNER, group_id=GROUP) == []
    assert store.messages(owner_ref=OWNER, group_id=GROUP) == []


def test_epoch_change_invalidates_publication_without_changing_transcript(stored):
    _, store = stored
    run = start(store)
    store.set_agent_status(owner_ref=OWNER, agent_id=AGENTS[0], status="paused")
    store.set_agent_status(owner_ref=OWNER, agent_id=AGENTS[0], status="active")
    with pytest.raises(CollaborationRefused):
        store.chat_validate_run(owner_ref=OWNER, run_id=run["run_id"])
    assert len(store.chat_messages(owner_ref=OWNER, group_id=GROUP)["messages"]) == 1


def test_page_reads_all_messages_without_reordering_or_truncation(stored):
    _, store = stored
    for index in range(45):
        store.post_user_message(owner_ref=OWNER, group_id=GROUP,
                                message_id=f"human-{index}", content=f"Message {index}")
    pages, cursor = [], None
    while True:
        page = store.chat_messages(owner_ref=OWNER, group_id=GROUP, before=cursor)
        pages.append(page["messages"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert [len(page) for page in pages] == [20, 20, 5]
    assert [row["content"] for page in reversed(pages) for row in page] == [
        f"Message {index}" for index in range(45)]
    assert all(row["row_seq"].isdigit() for page in pages for row in page)


def test_cross_owner_cannot_read_or_finish_run(stored):
    _, store = stored
    run = start(store)
    for action in (
        lambda: store.chat_get_run(owner_ref="operator://other", run_id=run["run_id"]),
        lambda: store.chat_messages(owner_ref="operator://other", group_id=GROUP),
        lambda: store.chat_finish_run(owner_ref="operator://other", run_id=run["run_id"],
                                     status="cancelled"),
    ):
        with pytest.raises(CollaborationRefused):
            action()


def published(native, store, suffix="e", *, target=AGENTS[0], parent=None, group=GROUP):
    run = store.chat_start_run(
        owner_ref=OWNER, run_id="group-run-" + suffix * 32, host_id="host",
        group_id=group, message_id="human-" + suffix * 32, content="Hello team",
        recipient_ids=[target], parent_message_id=parent,
        delegation_authorized=parent is not None,
    )
    session, _, user = group_identity_values(group, target)
    stamp = "2026-11-15T12:00:00." + f"{int(suffix, 16):06d}" + "+00:00"
    native.record_turn(StoredTurn(session_id=session, mission_id=None, user_id=user,
                                  request_content="Hello team", intent="analysis",
                                  response_text="Canonical " + suffix, timestamp=stamp))
    message = store.chat_publish_reply(
        owner_ref=OWNER, run_id=run["run_id"], agent_id=target, message_id="reply-" + suffix,
        response_text="Canonical " + suffix,
        response_request_id=group_request_id(run["run_id"], target), record_timestamp=stamp,
    )
    store.chat_finish_run(owner_ref=OWNER, run_id=run["run_id"], status="completed")
    return run, message


def test_delegation_chain_refuses_cycles_without_creating_global_grants(stored):
    native, store = stored
    _, first = published(native, store)
    _, second = published(native, store, "1", target=AGENTS[1], parent=first["message_id"])
    with pytest.raises(CollaborationRefused):
        published(native, store, "2", target=AGENTS[0], parent=second["message_id"])
    assert len(store.messages(owner_ref=OWNER, group_id=GROUP)) == 4
    with connect(native.database_path) as connection:
        assert connection.execute("SELECT count(*) FROM collaboration_grants").fetchone()[0] == 0


def test_delegation_depth_cannot_exceed_three_even_with_distinct_agents(stored):
    native, store = stored
    members = (*AGENTS, "agent-" + "e" * 32, "agent-" + "f" * 32)
    for agent in members[3:]:
        store.create_agent(owner_ref=OWNER, agent_id=agent, name=agent[-1], role="Review")
    group = "group-" + "b" * 32
    store.create_group(owner_ref=OWNER, group_id=group, title="Five", agent_ids=members)
    parent = None
    for index in range(4):
        run, reply = published(native, store, str(index), target=members[index],
                                parent=parent, group=group)
        assert run["depth"] == index
        parent = reply["message_id"]
    with pytest.raises(CollaborationRefused):
        published(native, store, "4", target=members[4], parent=parent, group=group)
    assert len(store.messages(owner_ref=OWNER, group_id=group)) == 8


def test_run_history_is_bounded_but_direct_lookup_retains_old_runs(stored):
    _, store = stored
    for index in range(25):
        store.chat_start_run(owner_ref=OWNER, run_id="group-run-" + f"{index:032x}",
                             host_id="host", group_id=GROUP, message_id=f"human-{index}",
                             content="Hello team", recipient_ids=[AGENTS[0]])
    rows = store.chat_runs(owner_ref=OWNER, group_id=GROUP)
    assert len(rows) == 20
    assert rows[0]["run_id"] == "group-run-" + f"{24:032x}"
    assert rows[-1]["run_id"] == "group-run-" + f"{5:032x}"
    assert store.chat_get_run(owner_ref=OWNER, run_id="group-run-" + "0" * 32)["status"] == (
        "running")


@pytest.mark.parametrize("field,value", [("speaker_agent_id", AGENTS[1]),
                                        ("request_id", "web-request-" + "f" * 32)])
def test_reply_link_cannot_be_relabelled_before_parent_delegation(stored, field, value):
    native, store = stored
    _, reply = published(native, store)
    with connect(native.database_path) as connection:
        connection.execute(f"UPDATE collaboration_messages SET {field}=? WHERE message_id=?",
                           (value, reply["message_id"]))
    with pytest.raises(CollaborationRefused):
        published(native, store, "1", target=AGENTS[1], parent=reply["message_id"])


def test_duplicate_publication_or_changed_body_cannot_overwrite_native_message(stored):
    native, store = stored
    run, reply = published(native, store)
    kwargs = dict(owner_ref=OWNER, run_id=run["run_id"], agent_id=AGENTS[0],
                  message_id=reply["message_id"], response_text=reply["content"],
                  response_request_id=reply["request_id"],
                  record_timestamp="2026-11-15T12:00:00.000014+00:00")
    assert store.chat_publish_reply(**kwargs) == reply
    with pytest.raises(CollaborationRefused):
        store.chat_publish_reply(**(kwargs | {"message_id": "reply-another"}))
    with pytest.raises(CollaborationRefused):
        store.chat_publish_reply(**(kwargs | {"response_text": "Changed"}))
    assert store.chat_messages(owner_ref=OWNER, group_id=GROUP)["messages"][-1] == reply
