"""An explicit stage commits one reply and fences the worker until the next claim."""

from concurrent.futures import ThreadPoolExecutor
from sqlite3 import connect
from threading import Barrier

import pytest
from memory_service.collaboration import CollaborationRefused, CollaborationRepository
from test_group_chat_memory import AGENTS, GROUP, OWNER
from test_group_chat_memory import stored as stored
from test_group_checkpoint_store import BEGIN, KEY, RUN, TAKE, _reply

STAGED = RUN | {"staged": True}
LOOKUP = KEY | dict(group_id=GROUP, recipient_ids=list(AGENTS), content=RUN["content"])


def _pause(native, store):
    store.chat_start_run(**STAGED)
    store.chat_begin_recipient(**BEGIN, agent_id=AGENTS[0])
    store.chat_publish_reply(**_reply(native, 0, 1))
    return store.chat_get_run(**KEY)


def _claim(pause, count=1, host="first"):
    replies = {agent: f"reply-{index}" for index, agent in enumerate(AGENTS[:count])}
    return TAKE | dict(host_id=host, previous_host=pause["host_id"],
                       expected_replies=replies, used=count)


@pytest.mark.parametrize("changes", [
    dict(staged=1), dict(checkpoint=None, allowances=None),
    dict(recipient_ids=AGENTS[:1], allowances=[2]),
])
def test_stages_require_an_explicit_fanout_checkpoint(stored, changes):
    _, store = stored
    with pytest.raises(CollaborationRefused):
        store.chat_start_run(**(STAGED | changes))
    assert store.chat_find_send(**LOOKUP, staged=True) is None


@pytest.mark.parametrize("staged", [False, True])
def test_send_replay_cannot_switch_between_staged_and_automatic(stored, staged):
    _, store = stored
    run = store.chat_start_run(**RUN, staged=staged)
    assert ("staged" in run) is staged and ("paused" in run) is staged
    assert not run.get("paused")
    assert store.chat_find_send(**LOOKUP, staged=staged) == run
    assert store.chat_start_run(**RUN, staged=staged) == run
    with pytest.raises(CollaborationRefused):
        store.chat_find_send(**LOOKUP, staged=not staged)
    with pytest.raises(CollaborationRefused):
        store.chat_start_run(**RUN, staged=not staged)


def test_each_nonfinal_reply_pauses_until_separate_claim_even_on_same_process(stored):
    native, store = stored
    pause = _pause(native, store)
    assert pause["staged"] and pause["paused"] and pause["status"] == "running"
    assert pause["host_id"] != BEGIN["host_id"]
    again = CollaborationRepository(native._connect)
    assert again.chat_find_send(**LOOKUP, staged=True) == pause
    for host in (BEGIN["host_id"], pause["host_id"]):
        with pytest.raises(CollaborationRefused):
            again.chat_begin_recipient(**(BEGIN | dict(host_id=host)), agent_id=AGENTS[1])
        with pytest.raises(CollaborationRefused):
            again.chat_finish_run(**KEY, host_id=host, status="completed")
    with pytest.raises(CollaborationRefused):
        again.chat_finish_run(**KEY, host_id=BEGIN["host_id"], status="cancelled")
    claim = _claim(pause)
    continued = again.chat_takeover(**claim)
    assert continued["host_id"] == BEGIN["host_id"] and not continued["paused"]
    again.chat_begin_recipient(**BEGIN, agent_id=AGENTS[1])
    again.chat_publish_reply(**_reply(native, 1, 2))
    second = again.chat_get_run(**KEY)
    assert second["paused"] and second["host_id"] not in (pause["host_id"], BEGIN["host_id"])
    with pytest.raises(CollaborationRefused):
        again.chat_takeover(**(_claim(second, 2) | dict(previous_host=pause["host_id"])))
    with pytest.raises(CollaborationRefused):
        again.chat_takeover(**_claim(second, 2, host=pause["host_id"]))
    again.chat_takeover(**_claim(second, 2))
    again.chat_begin_recipient(**BEGIN, agent_id=AGENTS[2])
    again.chat_publish_reply(**_reply(native, 2, 3))
    finished = store.chat_get_run(**KEY)
    assert finished["status"] == "completed" and finished["staged"] and not finished["paused"]
    assert store.chat_checkpoint(**KEY)["charges"] == [1, 1, 1]
    events = store.events(owner_ref=OWNER)
    kinds = [e["event_type"] for e in events]
    assert kinds.count("collaboration.chat_run_paused") == 2
    assert kinds.count("collaboration.chat_run_resumed") == 2
    assert kinds.count("collaboration.chat_run_finished") == 1
    assert RUN["content"] not in str(events)


def test_paused_run_can_be_cancelled_without_dispatch(stored):
    native, store = stored
    pause = _pause(native, store)
    cancelled = store.chat_finish_run(**KEY, status="cancelled", host_id=pause["host_id"])
    assert cancelled["status"] == "cancelled" and not cancelled["paused"]
    with pytest.raises(CollaborationRefused):
        store.chat_takeover(**_claim(pause))
    assert store.chat_checkpoint(**KEY)["started_ids"] == [AGENTS[0]]


def test_two_agent_room_pauses_once_and_transfers_the_last_step(stored):
    native, store = stored
    store.chat_start_run(**(STAGED | dict(recipient_ids=AGENTS[:2], allowances=[2, 2])))
    store.chat_begin_recipient(**BEGIN, agent_id=AGENTS[0])
    store.chat_publish_reply(**_reply(native, 0, 1))
    pause = store.chat_get_run(**KEY)
    resumed = store.chat_takeover(**_claim(pause, host="other"))
    assert resumed["host_id"] == "other" and not resumed["paused"]
    with pytest.raises(CollaborationRefused):
        store.chat_begin_recipient(**BEGIN, agent_id=AGENTS[1])
    store.chat_begin_recipient(**(BEGIN | dict(host_id="other")), agent_id=AGENTS[1])
    store.chat_publish_reply(**_reply(native, 1, 3, host="other"))
    assert store.chat_get_run(**KEY)["status"] == "completed"
    assert store.chat_checkpoint(**KEY)["charges"] == [1, 2]


def test_cancel_and_competing_resumes_only_consume_the_current_pause_once(stored):
    native, store = stored
    pause = _pause(native, store)
    ready = Barrier(3)

    def consume(host):
        ready.wait(timeout=5)
        try:
            if host is None:
                return store.chat_finish_run(**KEY, status="cancelled", host_id=pause["host_id"])
            return store.chat_takeover(**_claim(pause, host=host))
        except CollaborationRefused:
            return None

    with ThreadPoolExecutor(3) as workers:
        winners = [out for out in workers.map(consume, ("first", "other", None)) if out]
    assert winners == [store.chat_get_run(**KEY)]
    assert not winners[0]["paused"]
    assert store.chat_checkpoint(**KEY)["started_ids"] == [AGENTS[0]]


def test_pause_and_publication_rollback_together(stored):
    native, store = stored
    run = store.chat_start_run(**STAGED)
    state = store.chat_begin_recipient(**BEGIN, agent_id=AGENTS[0])
    publication = _reply(native, 0, 1)
    with connect(native.database_path) as db:
        db.execute("CREATE TRIGGER fail_event BEFORE INSERT ON collaboration_events "
                   "WHEN NEW.event_type='collaboration.chat_run_paused' "
                   "BEGIN SELECT RAISE(ABORT, 'synthetic'); END")
    with pytest.raises(CollaborationRefused):
        store.chat_publish_reply(**publication)
    assert store.chat_get_run(**KEY) == run
    assert store.chat_checkpoint(**KEY) == state
    assert len(store.chat_messages(owner_ref=OWNER, group_id=GROUP)["messages"]) == 1
