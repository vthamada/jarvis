"""A fan-out resumes only between verified deliveries, never inside a provider call."""

from concurrent.futures import ThreadPoolExecutor
from sqlite3 import connect
from threading import Barrier

import pytest
from memory_service.collaboration import CollaborationRefused, CollaborationRepository
from memory_service.repository import StoredTurn
from test_group_chat_memory import AGENTS, GROUP, OWNER, published
from test_group_chat_memory import stored as stored

from shared.group_chat import group_identity_values, group_request_id

PLAN = "a1" * 32
ALLOWANCES = [12, 4, 6]
KEY = dict(owner_ref=OWNER, run_id="group-run-" + "7" * 32)
RUN = dict(**KEY, host_id="first", group_id=GROUP, message_id="human",
           recipient_ids=AGENTS, checkpoint=PLAN, allowances=ALLOWANCES,
           content="Synthetic request")
BEGIN = dict(**KEY, host_id="first", plan_digest=PLAN)
TAKE = dict(**KEY, host_id="next", previous_host="first", plan_digest=PLAN,
            expected_replies={}, used=0)


def _reply(native, index, used, host="first"):
    agent = AGENTS[index]
    session, _, user = group_identity_values(GROUP, agent)
    stamp = f"2026-11-15T12:00:00.00000{index}+00:00"
    native.record_turn(StoredTurn(session_id=session, mission_id=None, user_id=user,
                                  request_content=RUN["content"], intent="analysis",
                                  response_text="Synthetic response", timestamp=stamp))
    return dict(**KEY, agent_id=agent, message_id=f"reply-{index}", used=used, host_id=host,
                response_text="Synthetic response", record_timestamp=stamp,
                response_request_id=group_request_id(KEY["run_id"], agent))


@pytest.mark.parametrize("changes", [
    {"checkpoint": "a" * 63}, {"checkpoint": "z" * 64}, {"checkpoint": True},
    {"recipient_ids": AGENTS[:1]}, {"recipient_ids": AGENTS[:2], "required_reports": ("a",)},
    {"allowances": None}, {"allowances": (1, 2, 3)}, {"allowances": [1, 2]},
    {"allowances": [1, True, 3]}, {"allowances": [1, 0, 3]}, {"checkpoint": None},
    {"allowances": [1, 2**31 + 1, 3]},
])
def test_checkpoint_admission_is_explicit_and_initial_only(stored, changes):
    _, store = stored
    with pytest.raises(CollaborationRefused):
        store.chat_start_run(**(RUN | changes))
    assert not store.chat_messages(owner_ref=OWNER, group_id=GROUP)["messages"]


def test_checkpoint_never_inferred_or_rebound_on_replay(stored):
    native, store = stored
    _, parent = published(native, store)
    with pytest.raises(CollaborationRefused):
        store.chat_start_run(**(RUN | dict(recipient_ids=AGENTS[1:2],
                                           parent_message_id=parent["message_id"],
                                           delegation_authorized=True)))
    legacy = store.chat_start_run(**(RUN | dict(checkpoint=None, allowances=None)))
    assert store.chat_checkpoint(**KEY) is None
    with pytest.raises(CollaborationRefused):
        store.chat_start_run(**RUN)
    with pytest.raises(CollaborationRefused):
        store.chat_takeover(**TAKE)
    with pytest.raises(CollaborationRefused):
        store.chat_begin_recipient(**BEGIN, agent_id=AGENTS[0])
    assert store.chat_get_run(**KEY) == legacy


def test_reopened_checkpoint_blocked_inside_attempt_and_fenced_after_takeover(stored):
    native, store = stored
    run = store.chat_start_run(**RUN)
    assert store.chat_start_run(**RUN) == run
    assert store.chat_checkpoint(**KEY) == dict(plan_digest=PLAN, started_ids=[], reply_ids={},
                                                used=0, allowances=ALLOWANCES, charges=[])
    with pytest.raises(CollaborationRefused):
        store.chat_start_run(**(RUN | dict(allowances=[12, 5, 6])))
    for digest in (None, "b" * 64):
        with pytest.raises(CollaborationRefused):
            store.chat_start_run(**(RUN | {"checkpoint": digest}))
    first = _reply(native, 0, 3)
    with pytest.raises(CollaborationRefused):
        store.chat_publish_reply(**first)
    for changes in (dict(host_id="other"), dict(plan_digest="b" * 64), dict(agent_id=AGENTS[1])):
        with pytest.raises(CollaborationRefused):
            store.chat_begin_recipient(**(BEGIN | {"agent_id": AGENTS[0]} | changes))
    store.chat_begin_recipient(**BEGIN, agent_id=AGENTS[0])
    again = CollaborationRepository(native._connect)
    started = again.chat_checkpoint(**KEY)
    assert started["started_ids"] == [AGENTS[0]] and not started["reply_ids"]
    with pytest.raises(CollaborationRefused):
        again.chat_takeover(**TAKE)
    for agent in AGENTS:
        with pytest.raises(CollaborationRefused):
            again.chat_begin_recipient(**BEGIN, agent_id=agent)
    for changes in (dict(host_id=None), dict(host_id="other"), dict(used=None),
                    dict(used=True), dict(used=0), dict(used=13)):
        with pytest.raises(CollaborationRefused):
            again.chat_publish_reply(**(first | changes))
    receipt = again.chat_publish_reply(**first)
    assert again.chat_publish_reply(**first) == receipt
    with pytest.raises(CollaborationRefused):
        again.chat_publish_reply(**(first | {"used": 4}))
    expected = {AGENTS[0]: receipt["message_id"]}
    assert again.chat_checkpoint(**KEY) == started | dict(reply_ids=expected, used=3, charges=[3])
    takeover = TAKE | dict(expected_replies=expected, used=3)
    for changes in (dict(host_id="first"), dict(previous_host="other"),
                    dict(expected_replies={}), dict(used=2), dict(plan_digest="b" * 64)):
        with pytest.raises(CollaborationRefused):
            again.chat_takeover(**(takeover | changes))
    claimed = again.chat_takeover(**takeover)
    assert claimed["host_id"] == "next" and claimed["created_at"] == run["created_at"]
    with pytest.raises(CollaborationRefused):
        again.chat_begin_recipient(**BEGIN, agent_id=AGENTS[1])
    with pytest.raises(CollaborationRefused):
        again.chat_finish_run(**KEY, host_id="first", status="cancelled")
    with pytest.raises(CollaborationRefused):
        again.chat_publish_reply(**first)
    next_host = BEGIN | dict(host_id="next")
    for index, used in ((1, 6), (2, 12)):
        again.chat_begin_recipient(**next_host, agent_id=AGENTS[index])
        publication = _reply(native, index, used, host="next")
        with pytest.raises(CollaborationRefused):
            again.chat_publish_reply(**(publication | dict(used=3)))
        if index == 1:
            with pytest.raises(CollaborationRefused):
                again.chat_publish_reply(**(publication | dict(used=8)))
        again.chat_publish_reply(**publication)
    state = store.chat_checkpoint(**KEY)
    assert list(state["reply_ids"]) == state["started_ids"] == list(AGENTS)
    assert state["allowances"] == ALLOWANCES and state["charges"] == [3, 3, 6]
    assert sum(state["charges"]) == state["used"] == 12
    final = store.chat_get_run(**KEY)
    assert final["status"] == "completed"
    assert store.chat_finish_run(**KEY, status="completed") == final
    with pytest.raises(CollaborationRefused):
        store.chat_takeover(**(TAKE | dict(host_id="last", previous_host="next",
                                           expected_replies=state["reply_ids"], used=12)))
    assert len(store.chat_messages(owner_ref=OWNER, group_id=GROUP)["messages"]) == 4
    assert "Synthetic" not in str(store.events(owner_ref=OWNER))


def test_concurrent_takeover_has_one_winner_and_cancellation_is_final(stored):
    _, store = stored
    store.chat_start_run(**RUN)
    ready = Barrier(2)

    def claim(host):
        ready.wait(timeout=5)
        try:
            return store.chat_takeover(**(TAKE | {"host_id": host}))["host_id"]
        except CollaborationRefused:
            return None

    with ThreadPoolExecutor(2) as executor:
        winners = [host for host in executor.map(claim, ("a", "b")) if host]
    assert len(winners) == 1
    current = winners[0]
    with pytest.raises(CollaborationRefused):
        store.chat_finish_run(**KEY, status="cancelled")
    store.chat_finish_run(**KEY, host_id=current, status="cancelled")
    with pytest.raises(CollaborationRefused):
        store.chat_begin_recipient(**(BEGIN | dict(host_id=current, agent_id=AGENTS[0])))
    with pytest.raises(CollaborationRefused):
        store.chat_takeover(**(TAKE | dict(previous_host=current)))


def test_checkpoint_does_not_infer_progress_from_a_malformed_attempt_prefix(stored):
    native, store = stored
    store.chat_start_run(**RUN)
    with pytest.raises(CollaborationRefused):
        store.chat_checkpoint(**(KEY | dict(owner_ref="operator://other")))
    store.chat_begin_recipient(**BEGIN, agent_id=AGENTS[0])
    with connect(native.database_path) as db:
        db.execute("UPDATE collaboration_chat_attempts SET agent_id=? WHERE run_id=?",
                   (AGENTS[1], KEY["run_id"]))
    with pytest.raises(CollaborationRefused):
        store.chat_checkpoint(**KEY)
    with pytest.raises(CollaborationRefused):
        store.chat_takeover(**TAKE)


@pytest.mark.parametrize("damage", ["missing_attempt", "smaller_charge"])
def test_resume_rejects_an_incomplete_checkpoint_even_if_the_prefix_looks_valid(stored, damage):
    native, store = stored
    store.chat_start_run(**RUN)
    store.chat_begin_recipient(**BEGIN, agent_id=AGENTS[0])
    takeover = TAKE
    if damage == "smaller_charge":
        store.chat_publish_reply(**_reply(native, 0, 3))
        takeover = TAKE | dict(used=1, expected_replies={AGENTS[0]: "reply-0"})
    with connect(native.database_path) as db:
        sql = ("DELETE FROM collaboration_chat_attempts" if damage == "missing_attempt"
               else "UPDATE collaboration_chat_attempts SET used=1")
        assert db.execute(sql + " WHERE run_id=?", (KEY["run_id"],)).rowcount == 1
    with pytest.raises(CollaborationRefused):
        store.chat_takeover(**takeover)
    assert store.chat_get_run(**KEY)["host_id"] == "first"


@pytest.mark.parametrize("change", ["newer", "revision", "exhausted"])
def test_resume_requires_latest_live_room_with_budget(stored, change):
    native, store = stored
    store.chat_start_run(**RUN)
    takeover = TAKE
    if change == "newer":
        store.chat_start_run(**(RUN | dict(message_id="new", run_id="group-run-" + "8" * 32)))
    elif change == "revision":
        for status in ("paused", "active"):
            store.set_agent_status(owner_ref=OWNER, agent_id=AGENTS[1], status=status)
    else:
        store.chat_begin_recipient(**BEGIN, agent_id=AGENTS[0])
        store.chat_publish_reply(**_reply(native, 0, 12))
        takeover = TAKE | dict(used=12, expected_replies={AGENTS[0]: "reply-0"})
        with pytest.raises(CollaborationRefused):
            store.chat_begin_recipient(**BEGIN, agent_id=AGENTS[1])
    with pytest.raises(CollaborationRefused):
        store.chat_takeover(**takeover)
    assert store.chat_get_run(**KEY)["host_id"] == "first"


def test_completed_event_failure_rolls_back_final_publication_and_usage(stored):
    native, store = stored
    store.chat_start_run(**(RUN | dict(recipient_ids=AGENTS[:2], allowances=[1, 1])))
    store.chat_begin_recipient(**BEGIN, agent_id=AGENTS[0])
    store.chat_publish_reply(**_reply(native, 0, 1))
    store.chat_begin_recipient(**BEGIN, agent_id=AGENTS[1])
    before = store.chat_checkpoint(**KEY)
    with connect(native.database_path) as db:
        db.execute("CREATE TRIGGER fail_event BEFORE INSERT ON collaboration_events "
                   "WHEN NEW.event_type='collaboration.chat_run_finished' "
                   "BEGIN SELECT RAISE(ABORT, 'synthetic'); END")
    attempt = _reply(native, 1, 2)
    with pytest.raises(CollaborationRefused):
        store.chat_publish_reply(**attempt)
    assert store.chat_checkpoint(**KEY) == before
    assert store.chat_get_run(**KEY)["status"] == "running"
    assert len(store.chat_messages(owner_ref=OWNER, group_id=GROUP)["messages"]) == 2
    with pytest.raises(CollaborationRefused):
        store.chat_takeover(**(TAKE | dict(used=1, expected_replies=before["reply_ids"])))
