"""Real Core/SQLite publication, shared group USER memory, directed handoff."""

from dataclasses import replace
from threading import Event

import pytest
from memory_service.collaboration import CollaborationRefused
from test_local_dialogue_tools_web import GREETING, QUERY, configured

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.group_chat_execution import ApplicationBudget, execute_group_turn
from apps.jarvis_console.voice_pilot import _isolated_core
from shared.group_chat import group_identity_values, group_request_id
from shared.types import PermissionDecision

OWNER = "operator://local-workspace"
GROUP = "group-" + "a" * 32
AGENTS = tuple("agent-" + char * 32 for char in "bcd")


@pytest.fixture
def prepared(tmp_path):
    core = _isolated_core(tmp_path / "runtime")
    coordinator = core.collaboration_for(OWNER, authorized=True)
    for index, agent in enumerate(AGENTS):
        coordinator.create_agent(agent_id=agent, name=f"Agent {index}", role="Review evidence.")
    coordinator.create_group(group_id=GROUP, title="Team", agent_ids=AGENTS)
    unused, profile, peer, _ = configured(tmp_path / "profile", maximum=12, lexical=True)
    unused.close()
    return core, coordinator, profile, peer


def start(coordinator, suffix="e", *, target=AGENTS[0], content=GREETING,
          parent=None, authorized=False):
    return coordinator.chat_start_run(
        run_id="group-run-" + suffix * 32, host_id="host-" + "f" * 32,
        group_id=GROUP, message_id="message-" + suffix * 32, content=content,
        recipient_ids=[target], parent_message_id=parent,
        delegation_authorized=authorized,
    )


def answer(core, coordinator, profile, run, *, target=AGENTS[0], peer_context=""):
    row = next(row for row in coordinator.list_agents() if row["agent_id"] == target)
    agent = {key: row[key] for key in ("agent_id", "name", "role", "model_ref", "status",
                                      "revision")}
    content = coordinator.chat_get_message(group_id=GROUP, message_id=run["message_id"])["content"]
    readback = AnalysisService(core.memory_service.repository.database_path.parent / "readback",
                               conversation_profile=profile)
    readback._core = core
    try:
        _, response = execute_group_turn(
            core, profile, group_id=GROUP, run_id=run["run_id"], agent=agent, query=content,
            peer_context=peer_context, cancellation=Event(), readback=readback._readback,
            remaining_seconds=15, application_budget=ApplicationBudget(),
        )
        return response
    finally:
        readback.close()


def publish(coordinator, run, response, *, target=AGENTS[0]):
    return coordinator.chat_publish_reply(run_id=run["run_id"], agent_id=target,
                                          message_id="reply-" + run["run_id"][-32:],
                                          response=response)


def test_native_response_publishes_exactly_once_and_delegates_with_one_request_consent(prepared):
    core, coordinator, profile, peer = prepared
    first = start(coordinator)
    response = answer(core, coordinator, profile, first)
    row = publish(coordinator, first, response)
    assert row["content"] == response.response_text
    assert row["speaker_agent_id"] == AGENTS[0]
    assert row["request_id"] == group_request_id(first["run_id"], AGENTS[0])
    assert publish(coordinator, first, response) == row
    coordinator.chat_finish_run(run_id=first["run_id"], status="completed")
    second = start(coordinator, "1", target=AGENTS[1], content=QUERY,
                   parent=row["message_id"], authorized=True)
    response2 = answer(core, coordinator, profile, second, target=AGENTS[1],
                       peer_context="Peer answer supplied by host.")
    row2 = publish(coordinator, second, response2, target=AGENTS[1])
    coordinator.chat_finish_run(run_id=second["run_id"], status="completed")
    assert row2["parent_message_id"] == row["message_id"]
    assert row2["speaker_agent_id"] == AGENTS[1]
    assert len(peer.payloads) == 4
    assert any(item["content"] == GREETING and item["speaker"] == "user"
               for item in peer.payloads[-1]["conversation_recall"]["records"])
    repository = core.memory_service.collaboration_repository()
    assert repository.tasks(owner_ref=OWNER, group_id=GROUP) == []
    assert not any(event["event_type"] == "collaboration.delegation_grant_changed"
                   for event in repository.events(owner_ref=OWNER))


@pytest.mark.parametrize("kind", ["reply_text", "recipient", "request", "namespace"])
def test_forged_or_relabelled_response_never_publishes(prepared, kind):
    core, coordinator, profile, _ = prepared
    run = start(coordinator)
    response = answer(core, coordinator, profile, run)
    target = AGENTS[0]
    if kind == "reply_text":
        response = replace(response, response_text="Fake answer")
    elif kind == "recipient":
        target = AGENTS[1]
    elif kind == "request":
        response = replace(response, request_id=group_request_id(run["run_id"], AGENTS[1]))
    else:
        response = replace(response, session_id="session://web-live/" + "f" * 32)
    with pytest.raises(CollaborationRefused):
        publish(coordinator, run, response, target=target)
    assert len(coordinator.chat_messages(group_id=GROUP)["messages"]) == 1


def test_pause_resume_epoch_and_cancel_fence_late_core_publication(prepared):
    core, coordinator, profile, _ = prepared
    run = start(coordinator)
    response = answer(core, coordinator, profile, run)
    coordinator.set_agent_status(agent_id=AGENTS[0], status="paused")
    coordinator.set_agent_status(agent_id=AGENTS[0], status="active")
    with pytest.raises(CollaborationRefused):
        publish(coordinator, run, response)
    coordinator.chat_finish_run(run_id=run["run_id"], status="cancelled",
                                error_code="group_chat_cancelled")
    with pytest.raises(CollaborationRefused):
        publish(coordinator, run, response)
    session, _, _ = group_identity_values(GROUP, AGENTS[0])
    assert len(core.memory_service.repository.fetch_recent_turns(session, 10)) == 1


def test_handoff_requires_authorization_completed_parent_and_distinct_recipient(prepared):
    core, coordinator, profile, _ = prepared
    run = start(coordinator)
    response = answer(core, coordinator, profile, run)
    row = publish(coordinator, run, response)
    with pytest.raises(CollaborationRefused):
        start(coordinator, "1", target=AGENTS[1], parent=row["message_id"], authorized=True)
    coordinator.chat_finish_run(run_id=run["run_id"], status="completed")
    with pytest.raises(CollaborationRefused):
        start(coordinator, "1", target=AGENTS[1], parent=row["message_id"])
    with pytest.raises(CollaborationRefused):
        start(coordinator, "1", parent=row["message_id"], authorized=True)
    assert len(coordinator.chat_runs(group_id=GROUP)) == 1


def test_generic_other_owner_cannot_use_fixed_host_group_namespace(prepared):
    core, coordinator, _, _ = prepared
    start(coordinator)
    other = core.collaboration_for("operator://other", authorized=True)
    with pytest.raises(CollaborationRefused):
        other.chat_runs(group_id=GROUP)


def test_restart_retains_messages_and_group_user_recall_without_model_on_read(prepared, tmp_path):
    core, coordinator, profile, peer = prepared
    first = start(coordinator)
    response = answer(core, coordinator, profile, first)
    publish(coordinator, first, response)
    coordinator.chat_finish_run(run_id=first["run_id"], status="completed")
    before = coordinator.chat_messages(group_id=GROUP)
    assert len(peer.payloads) == 1
    restored_core = _isolated_core(tmp_path / "runtime")
    restored = restored_core.collaboration_for(OWNER, authorized=True)
    assert restored.chat_messages(group_id=GROUP) == before
    unused, next_profile, next_peer, factories = configured(
        tmp_path / "new-profile", maximum=2, lexical=True)
    unused.close()
    assert factories == [] and next_peer.payloads == []
    follow = start(restored, "1", target=AGENTS[1],
                   content="Qual foi a frase exata que eu disse antes nesta conversa?")
    response2 = answer(restored_core, restored, next_profile, follow, target=AGENTS[1])
    publish(restored, follow, response2, target=AGENTS[1])
    restored.chat_finish_run(run_id=follow["run_id"], status="completed")
    assert any(row["speaker"] == "user" and row["content"] == GREETING
               for row in next_peer.payloads[-1]["conversation_recall"]["records"])
    assert restored.chat_messages(group_id=GROUP)["messages"][:2] == before["messages"]


def test_chat_memory_operations_keep_native_governance_and_fixed_refusal(prepared, monkeypatch):
    core, coordinator, _, _ = prepared
    assess = core.governance_service.assess_memory_operation

    def deny(**values):
        result = assess(**values)
        return replace(result, governance_decision=replace(
            result.governance_decision, decision=PermissionDecision.BLOCK))

    monkeypatch.setattr(core.governance_service, "assess_memory_operation", deny)
    for call in [lambda: start(coordinator), lambda: coordinator.chat_runs(group_id=GROUP),
                 lambda: coordinator.chat_messages(group_id=GROUP)]:
        with pytest.raises(CollaborationRefused, match="^collaboration_refused$"):
            call()
    monkeypatch.setattr(core.governance_service, "assess_memory_operation", assess)
    assert coordinator.chat_messages(group_id=GROUP)["messages"] == []
