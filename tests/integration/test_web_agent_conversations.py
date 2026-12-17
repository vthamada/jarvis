"""User-created profiles bind real Core conversations without extra inference."""

import pytest
from test_durable_conversation_service import ask, identity
from test_local_dialogue_tools_web import FOLLOW, GREETING, QUERY, configured

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration


def service_at(root, *, maximum=12):
    workspace = ConversationWorkspace(root / "workspace", authorized=True)
    unused, profile, peer, _ = configured(root / "profile", maximum=maximum, lexical=True)
    unused.close()
    service = AnalysisService(workspace.runtime_dir, conversation_profile=profile,
                              conversation_workspace=workspace, enable_agent_profiles=True)
    return service, profile, peer


def create(service, owner, name, role):
    snapshot = service.agent_create(owner, name=name, role=role, model_ref="default")
    return next(row for row in snapshot["agents"] if row["name"] == name)


def test_create_group_role_tools_memory_restart_and_separate_agent_control(tmp_path):
    root = tmp_path / "owned"
    service, profile, peer = service_at(root)
    owner = identity("a")
    try:
        researcher = create(service, owner, "Pesquisador", "Compare evidências com clareza.")
        reviewer = create(service, owner, "Revisor", "Revise as conclusões com cuidado.")
        members = [researcher["agent_id"], reviewer["agent_id"]]
        grouped = service.agent_group_create(owner, title="Projeto de teste",
                                             agent_ids=members)
        assert len(grouped["groups"]) == 1
        assert profile.application_turns_reserved == 0 and peer.payloads == []
        chat = service.agent_conversation_create(owner, researcher["agent_id"])["conversation_id"]
        assert service.agent_context(owner)["agent"] == researcher
        ask(service, owner, GREETING)
        _, report = ask(service, owner, QUERY)
        assert report["dialogue_tools_observation_count"] == 2
        assert all(payload["agent_context"]["role"] == researcher["role"]
                   for payload in peer.payloads)
        assert profile.application_turns_reserved == 4
        original = service.conversation_turns(owner, chat)
    finally:
        service.close()
    restored, next_profile, next_peer = service_at(root)
    fresh = identity("b")
    try:
        assert restored.agent_profiles(fresh) == grouped
        assert restored.agent_context(fresh)["agent"] == researcher
        assert restored.conversation_turns(fresh, chat) == original
        assert next_profile.application_turns_reserved == 0
        _, response = ask(restored, fresh, FOLLOW)
        assert GREETING in dialogue_tools_narration(response)
        restored.agent_conversation_create(fresh, reviewer["agent_id"])
        _, control = ask(restored, fresh, FOLLOW)
        assert "não sei" in dialogue_tools_narration(control).lower()
        assert next_peer.payloads[-1]["agent_context"]["role"] == reviewer["role"]
        assert next_peer.payloads[-1]["conversation_recall"]["records"] == []
        assert next_profile.application_turns_reserved == 2
        restored.conversation_select(fresh, chat)
        assert restored.agent_context(fresh)["agent"] == researcher
    finally:
        restored.close()


def test_paused_agent_refuses_inference_and_native_bypass(tmp_path):
    service, profile, peer = service_at(tmp_path / "owned")
    owner = identity("a")
    try:
        agent = create(service, owner, "Revisor", "Revise com cuidado.")
        service.agent_conversation_create(owner, agent["agent_id"])
        with pytest.raises(LocalWebRejected, match="conversation_unavailable"):
            service.issue_ticket(owner)
        service.agent_status(owner, agent["agent_id"], status="paused")
        assert service.agent_context(owner)["agent"]["status"] == "paused"
        with pytest.raises(LocalWebRejected, match="agent_profiles_refused"):
            service.issue_dialogue_ticket(owner, consent=True)
        assert profile.application_turns_reserved == 0 and peer.payloads == []
        service.agent_status(owner, agent["agent_id"], status="active")
        ask(service, owner, GREETING)
        assert profile.application_turns_reserved == 1
    finally:
        service.close()


def test_pending_turn_blocks_profile_group_and_conversation_mutations(tmp_path):
    service, profile, peer = service_at(tmp_path / "owned")
    owner = identity("a")
    try:
        agent = create(service, owner, "Revisor", "Revise com cuidado.")
        service.agent_conversation_create(owner, agent["agent_id"])
        service.issue_dialogue_ticket(owner, consent=True)
        for mutation in [
            lambda: service.agent_status(owner, agent["agent_id"], status="paused"),
            lambda: service.agent_conversation_create(owner, agent["agent_id"]),
            lambda: create(service, owner, "Outro", "Outro papel."),
        ]:
            with pytest.raises(LocalWebRejected, match="analysis_busy"):
                mutation()
        assert profile.application_turns_reserved == 0 and peer.payloads == []
    finally:
        service.close()


def test_opt_in_requires_durable_workspace_and_is_disabled_by_default(tmp_path):
    with pytest.raises(LocalWebRejected, match="agent_profiles_refused"):
        AnalysisService(tmp_path / "missing", enable_agent_profiles=True)
    workspace = ConversationWorkspace(tmp_path / "workspace", authorized=True)
    service = AnalysisService(workspace.runtime_dir, conversation_workspace=workspace)
    try:
        with pytest.raises(LocalWebRejected, match="agent_profiles_disabled"):
            service.agent_profiles(identity("a"))
        assert service._core is None
    finally:
        service.close()


def test_startup_flag_requires_workspace_before_runtime_creation(monkeypatch):
    from apps.jarvis_api import __main__ as cli

    calls = []
    monkeypatch.setattr(cli, "create_owned_runtime", lambda: calls.append(True))
    assert cli.main(["--authorized", "--agent-profiles"]) == 2
    assert calls == []
