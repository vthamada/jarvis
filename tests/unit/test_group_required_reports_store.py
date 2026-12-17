"""The group receipt binds a source contract and never promotes a partial reply."""

from sqlite3 import connect

import pytest
from memory_service.collaboration import CollaborationRefused, CollaborationRepository
from memory_service.repository import StoredTurn
from test_group_chat_memory import AGENTS, GROUP, OWNER, published, start
from test_group_chat_memory import stored as stored

from shared.group_chat import group_identity_values, group_request_id

REPORTS = ("saida", "recebimento")
GAP = "group_chat_report_gap"


def _publication(native, run):
    agent = AGENTS[0]
    session, _, user = group_identity_values(GROUP, agent)
    stamp = "2026-11-15T12:00:00.000010+00:00"
    native.record_turn(StoredTurn(session_id=session, mission_id=None, user_id=user,
                                  request_content="Hello team", intent="analysis",
                                  response_text="Canonical", timestamp=stamp))
    return dict(owner_ref=OWNER, run_id=run["run_id"], agent_id=agent,
                message_id="reply-r", response_text="Canonical",
                response_request_id=group_request_id(run["run_id"], agent),
                record_timestamp=stamp)


@pytest.mark.parametrize("invalid", [None, [], "a", ("",), (1,), ("a ",), ("../a",),
                                      ("a" * 65,), ("a", "a"), ("a", "b", "c", "d")])
def test_required_reports_are_canonical_and_bounded(stored, invalid):
    _, store = stored
    with pytest.raises(CollaborationRefused):
        start(store, required_reports=invalid)
    assert not store.chat_messages(owner_ref=OWNER, group_id=GROUP)["messages"]


def test_contract_only_on_single_initial_dispatch(stored):
    native, store = stored
    _, parent = published(native, store)
    for recipients, reply_to in (([AGENTS[1]], parent["message_id"]), (list(AGENTS), None)):
        with pytest.raises(CollaborationRefused):
            store.chat_start_run(owner_ref=OWNER, group_id=GROUP, host_id="host",
                                 run_id="group-run-" + "2" * 32, message_id="next",
                                 content="Question", recipient_ids=recipients,
                                 parent_message_id=reply_to, delegation_authorized=bool(reply_to),
                                 required_reports=REPORTS)


@pytest.mark.parametrize("reports", [(), REPORTS, ("X_1", "2-y", "z")])
def test_reopened_dispatch_rejects_changes_to_the_contract(stored, reports):
    native, store = stored
    run = start(store, required_reports=reports)
    assert ("required_reports" in run) is bool(reports)
    assert run.get("required_reports", ()) == reports
    reopened = CollaborationRepository(native._connect)
    assert start(reopened, required_reports=reports) == run
    options = dict(owner_ref=OWNER, group_id=GROUP, run_id=run["run_id"],
                   recipient_ids=[AGENTS[0]], content="Hello team")
    assert reopened.chat_find_send(**options, all_reports=bool(reports)) == run
    with pytest.raises(CollaborationRefused):
        reopened.chat_find_send(**options, all_reports=not reports)
    with pytest.raises(CollaborationRefused):
        start(reopened, required_reports=("different",))


@pytest.mark.parametrize("partial", [True, False])
def test_publication_outcome_is_bound_to_the_receipt(stored, partial):
    native, store = stored
    run = start(store, required_reports=REPORTS)
    key = dict(owner_ref=OWNER, run_id=run["run_id"])
    publication = _publication(native, run)
    with pytest.raises(CollaborationRefused):
        store.chat_finish_run(**key, status="failed", error_code=GAP)
    reply = store.chat_publish_reply(**publication, partial=partial)
    reopened = CollaborationRepository(native._connect)
    current = reopened.chat_get_run(**key)
    assert current["required_reports"] == REPORTS
    assert reopened.chat_publish_reply(**publication, partial=partial) == reply
    with pytest.raises(CollaborationRefused):
        reopened.chat_publish_reply(**publication, partial=not partial)
    if partial:
        assert current["status"] == "failed" and current["error_code"] == GAP
        assert reopened.chat_finish_run(**key, status="failed", error_code=GAP) == current
        with pytest.raises(CollaborationRefused):
            reopened.chat_finish_run(**key, status="completed")
        with pytest.raises(CollaborationRefused):
            published(native, reopened, "2", target=AGENTS[1], parent=reply["message_id"])
    else:
        assert current["status"] == "running"
        with pytest.raises(CollaborationRefused):
            reopened.chat_finish_run(**key, status="failed", error_code=GAP)
        reopened.chat_finish_run(**key, status="completed")
    messages = reopened.chat_messages(owner_ref=OWNER, group_id=GROUP)["messages"]
    assert [m["content"] for m in messages] == ["Hello team", "Canonical"]
    assert "handoff_closed" not in messages[-1]
    with connect(native.database_path) as db:
        assert db.execute("SELECT count(*) FROM collaboration_events WHERE "
                          "event_type='collaboration.chat_run_finished'").fetchone() == (1,)


def test_partial_requires_contract(stored):
    native, store = stored
    legacy = start(store)
    publication = _publication(native, legacy)
    with pytest.raises(CollaborationRefused):
        store.chat_publish_reply(**publication, partial=True)


def test_partial_rolls_back_on_event_failure(stored):
    native, store = stored
    run = start(store, "2", required_reports=REPORTS)
    publication = _publication(native, run)
    with connect(native.database_path) as db:
        db.execute("CREATE TRIGGER fail_event BEFORE INSERT ON collaboration_events "
                   "WHEN NEW.event_type='collaboration.chat_run_finished' "
                   "BEGIN SELECT RAISE(ABORT, 'synthetic'); END")
    with pytest.raises(CollaborationRefused):
        store.chat_publish_reply(**publication, partial=True)
    assert store.chat_get_run(owner_ref=OWNER, run_id=run["run_id"]) == run
    assert len(store.chat_messages(owner_ref=OWNER, group_id=GROUP)["messages"]) == 1
