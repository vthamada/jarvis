"""Host-selected model, persistent destination and explicit group dispatch."""
from dataclasses import replace

import pytest
from test_agent_provider_routes import LocalPeer, create
from test_durable_conversation_service import ask, identity
from test_local_dialogue_tools_web import FOLLOW, GREETING, QUERY, NativeMixedPeer, configured
from test_web_group_chat_flow import send

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration
from apps.jarvis_api.local_conversation_profile import LocalConversationProfile

MODEL = "qwen/qwen3-1.7b"


class StudioPeer(NativeMixedPeer):
    provider_id = "chat_completions_local"

    def infer(self, value, *, cancellation=None):
        assert value.model == MODEL
        result = super().infer(value, cancellation=cancellation)
        return replace(result, provider_id=self.provider_id)


def local(tmp_path, model, peer, maximum=6):
    path = tmp_path / ("studio.txt" if model else "ollama.txt")
    path.write_text("Studio: 27 entries." if model else "Ollama: 15 entries.", encoding="utf8")
    return LocalConversationProfile(
        authorized=True, reports={"documentation": path}, timeout_seconds=15,
        max_application_turns=maximum, include_canonical_history=True,
        acknowledge_upstream_egress=True, port_factory=lambda: peer, studio_model=model,
    )


def start(tmp_path, model=MODEL, maximum=6):
    unused, native, remote, _ = configured(tmp_path / "native")
    unused.close()
    worker, ollama = StudioPeer(), LocalPeer()
    profile = local(tmp_path, model, worker, maximum) if model else None
    workspace = ConversationWorkspace(tmp_path / "workspace", authorized=True)
    service = AnalysisService(
        workspace.runtime_dir, conversation_workspace=workspace, enable_agent_profiles=True,
        conversation_profile=native, local_agent_profile=local(tmp_path, None, ollama),
        studio_agent_profile=profile,
    )
    return service, remote, ollama, worker, profile


@pytest.mark.parametrize("bad", ["", " ", "../other", "/other", "a//b", "a/b/c",
                                "https://invalid", "a..b", "x" * 61, True, [], "a\n"])
def test_invalid_model(tmp_path, bad):
    with pytest.raises(ValueError):
        local(tmp_path, bad, None)


def test_three_destinations_private_recall_and_independent_budgets(tmp_path):
    owner = identity("c")
    service, remote, ollama, worker, _ = start(tmp_path)
    try:
        models = service.agent_profiles(owner)["models"]
        assert [row["model_ref"] for row in models] == ["default", "ollama-qwen", "lmstudio"]
        assert models[-1]["label"] == "LM Studio local · " + MODEL
        create(service, owner, "lmstudio")
        ask(service, owner, GREETING)
        _, report = ask(service, owner, QUERY)
        assert "27 entries" in dialogue_tools_narration(report)
        assert len(worker.payloads) == 3 and not remote.payloads and not ollama.payloads
    finally:
        service.close()
    service, remote, ollama, worker, _ = start(tmp_path, maximum=1)
    try:
        _, reply = ask(service, owner, FOLLOW)
        assert GREETING in dialogue_tools_narration(reply)
        with pytest.raises(LocalWebRejected):
            service.issue_dialogue_ticket(owner, consent=True)
        for ref, peer in [("default", remote), ("ollama-qwen", ollama)]:
            create(service, owner, ref)
            ask(service, owner, FOLLOW)
            assert peer.payloads[0]["conversation_recall"]["records"] == []
        assert len(worker.payloads) == len(remote.payloads) == len(ollama.payloads) == 1
    finally:
        service.close()


@pytest.mark.parametrize("next_model", [None, "qwen/qwen3-4b"])
def test_cannot_send_private_or_group_history_to_rebound_or_absent_model(tmp_path, next_model):
    owner = identity("b")
    service, _, _, worker, _ = start(tmp_path)
    try:
        primary = create(service, owner, "lmstudio")
        selected = service.agent_context(owner)["conversation_id"]
        ask(service, owner, GREETING)
        rows = service.agent_create(owner, name="Peer", role="Read.", model_ref="lmstudio")
        other, = [row["agent_id"] for row in rows["agents"] if row["name"] == "Peer"]
        group = service.agent_group_create(
            owner, title="Keep", agent_ids=[primary, other])["groups"][0]
        _, page = send(service, owner, group, GREETING, recipients=[primary])
        assert len(worker.payloads) == 2
    finally:
        service.close()
    service, remote, ollama, worker, profile = start(tmp_path, next_model)
    try:
        with pytest.raises(LocalWebRejected):
            service.issue_dialogue_ticket(owner, consent=True)
        with pytest.raises(LocalWebRejected):
            send(service, owner, group, FOLLOW, recipients=[other])
        assert not worker.payloads and not remote.payloads and not ollama.payloads
        assert profile is None or profile.application_turns_reserved == 0
        assert service.group_chat(owner, group["group_id"]) == page
        turns = service.conversation_turns(owner, selected)["turns"]
        assert turns[0]["result"]["query"] == GREETING
    finally:
        service.close()


def test_same_alias_cannot_import_paused_member_from_previous_model(tmp_path):
    owner = identity("c")
    service, *_ = start(tmp_path, "other-model")
    try:
        prior = create(service, owner, "lmstudio")
    finally:
        service.close()
    service, remote, ollama, worker, profile = start(tmp_path)
    try:
        snapshot = service.agent_create(owner, name="Now", role="Read.", model_ref="lmstudio")
        new, = [row["agent_id"] for row in snapshot["agents"] if row["name"] == "Now"]
        group = service.agent_group_create(
            owner, title="Boundary", agent_ids=[prior, new])["groups"][0]
        service.agent_status(owner, prior, status="paused")
        with pytest.raises(LocalWebRejected, match="agent_destination_unavailable"):
            send(service, owner, group, GREETING, recipients=[new])
        assert not worker.payloads and not remote.payloads and not ollama.payloads
        assert profile.application_turns_reserved == 0
        service.agent_conversation_create(owner, new)
        ask(service, owner, GREETING)
        assert len(worker.payloads) == 1
        assert not worker.payloads[0]["conversation_recall"]["records"]
    finally:
        service.close()


@pytest.mark.parametrize("attribute,value", [("model", "another"), ("model_ref", "ollama-qwen")])
def test_mutating_selected_studio_profile_refuses_before_reservation(tmp_path, attribute, value):
    service, remote, ollama, worker, profile = start(tmp_path)
    owner = identity("c")
    try:
        create(service, owner, "lmstudio")
        setattr(profile, attribute, value)
        with pytest.raises(LocalWebRejected):
            service.issue_dialogue_ticket(owner, consent=True)
        assert not worker.payloads and not remote.payloads and not ollama.payloads
        assert profile.application_turns_reserved == 0
    finally:
        service.close()
