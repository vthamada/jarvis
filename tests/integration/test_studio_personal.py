"""Personal LM Studio and agent routes through real Core/SQLite, synthetic inference only."""

import json
from contextlib import contextmanager
from dataclasses import replace

import pytest
from test_agent_provider_routes import create
from test_durable_conversation_service import ask, identity
from test_natural_dialogue_tools_core import MixedPeer
from test_studio_destinations import MODEL, local
from test_web_group_chat_flow import send
from test_web_local_conversation import FOLLOW, GREETING, LocalPeer, _respond

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration


class StudioPeer(MixedPeer):
    """Follow the same reply script as Qwen but check the exact host-selected ID."""

    provider_id = LocalPeer.provider_id
    evidence_mode = "injected_transport"

    def __init__(self, model):
        super().__init__(after=_respond)
        self.expected_model = model

    def infer(self, request, *, cancellation=None):
        assert request.model == self.expected_model
        result = super().infer(request, cancellation=cancellation)
        return replace(result, provider_id=self.provider_id, evidence_mode=self.evidence_mode)


@contextmanager
def host(root, model=MODEL, *, maximum=2, qwen_team=False):
    peer = StudioPeer(model) if model else LocalPeer(after=_respond)
    primary = local(root, model, peer, maximum=maximum)
    guest = LocalPeer(after=_respond) if qwen_team else None
    qwen = local(root, None, guest, maximum=1) if guest else None
    workspace = ConversationWorkspace(root / "workspace", authorized=True)
    service = AnalysisService(
        workspace.runtime_dir, conversation_workspace=workspace, enable_agent_profiles=True,
        conversation_profile=primary, studio_agent_profile=primary if model else None,
        local_agent_profile=qwen if model else primary,
        adaptive_dialogue=True, adaptive_agents=True,
    )
    try:
        yield service, primary, peer, guest
    finally:
        service.close()


def balances(service, owner):
    catalogue = service.agent_profiles(owner, include_destinations=True)
    rows = {item["model_ref"]: item for item in catalogue["destinations"]}
    assert set(rows) == {item["model_ref"] for item in catalogue["models"]}
    return {name: (row["state"], row["remaining"]) for name, row in rows.items()}


def test_personal_and_private_studio_share_budget_not_memory_after_restart(tmp_path):
    owner = identity("a")
    with host(tmp_path) as (service, profile, peer, _):
        assert balances(service, owner) == {"lmstudio": ("configured", 2)}
        for unavailable in ("default", "ollama-qwen"):
            with pytest.raises(LocalWebRejected):
                create(service, owner, unavailable)
        personal = service.conversation_create(owner)["conversation_id"]
        _, greeting = ask(service, owner, GREETING)
        assert greeting["dialogue_tools_observation_count"] == 0
        assert balances(service, owner) == {"lmstudio": ("configured", 1)}
        agent = create(service, owner, "lmstudio")
        assert service.agent_context(owner)["conversation_id"] != personal
        ask(service, owner, "Minha palavra privada é jade.")
        assert peer.payloads[1]["agent_context"]["agent_id"] == agent
        assert not peer.payloads[1]["conversation_recall"]["records"]
        assert "cobalto" not in json.dumps(peer.payloads[1])
        assert balances(service, owner) == {"lmstudio": ("exhausted", 0)}
        with pytest.raises(LocalWebRejected):
            service.issue_dialogue_ticket(owner, consent=True)
        service.conversation_select(owner, personal)
        with pytest.raises(LocalWebRejected):
            service.issue_dialogue_ticket(owner, consent=True)
        assert len(peer.payloads) == profile.application_turns_reserved == 2

    # A new synthetic budget and pairing, same model and persisted personal selection.
    owner = identity("b")
    with host(tmp_path, maximum=1) as (service, profile, peer, _):
        assert service.agent_context(owner)["conversation_id"] == personal
        assert service.conversation_turns(owner, personal)["turns"][0]["result"] == greeting
        assert not peer.payloads and not profile.application_turns_reserved
        _, follow = ask(service, owner, FOLLOW)
        assert dialogue_tools_narration(follow, adaptive=True) == GREETING
        assert len(peer.payloads) == profile.application_turns_reserved == 1
        assert "jade" not in json.dumps(peer.payloads)
        records = peer.payloads[0]["conversation_recall"]["records"]
        assert any(row["speaker"] == "user" and row["content"] == GREETING for row in records)


@pytest.mark.parametrize("replacement", ["example/another-model", None], ids=["studio", "qwen"])
def test_personal_readback_is_not_consent_to_export_after_switch(tmp_path, replacement):
    owner = identity("a")
    with host(tmp_path) as (service, _, _, _):
        ask(service, owner, GREETING)
        original = service.conversation_list(owner)["selected_conversation_id"]

    owner = identity("b")
    with host(tmp_path, replacement) as (service, profile, peer, _):
        turns = service.conversation_turns(owner, original)["turns"]
        assert turns[0]["result"]["query"] == GREETING
        with pytest.raises(LocalWebRejected, match="conversation_unavailable"):
            service.issue_dialogue_ticket(owner, consent=True)
        assert not peer.payloads and profile.application_turns_reserved == 0
        assert service.conversation_create(owner)["conversation_id"] != original
        _, control = ask(service, owner, FOLLOW)
        assert dialogue_tools_narration(control, adaptive=True) == "Não sei."
        assert not peer.payloads[0]["conversation_recall"]["records"]
        assert "cobalto" not in json.dumps(peer.payloads)
        assert len(peer.payloads) == profile.application_turns_reserved == 1


def test_qwen_team_opt_in_is_separate_and_not_an_automatic_fallback(tmp_path):
    owner = identity("a")
    with host(tmp_path, maximum=1, qwen_team=True) as (service, profile, peer, guest):
        assert balances(service, owner) == {
            "lmstudio": ("configured", 1), "ollama-qwen": ("configured", 1),
        }
        ask(service, owner, GREETING)
        with pytest.raises(LocalWebRejected):
            service.issue_dialogue_ticket(owner, consent=True)
        assert not guest.payloads
        studio = create(service, owner, "lmstudio")
        qwen = create(service, owner, "ollama-qwen")
        group, = service.agent_group_create(
            owner, title="Equipe local", agent_ids=[studio, qwen],
        )["groups"]
        _, page = send(service, owner, group, FOLLOW, recipients=[qwen])
        assert page["messages"][-1]["speaker_agent_id"] == qwen
        assert len(guest.payloads) == len(peer.payloads) == profile.application_turns_reserved == 1
        assert not guest.payloads[0]["conversation_recall"]["records"]
        assert "cobalto" not in json.dumps(guest.payloads)
        assert balances(service, owner) == {
            "lmstudio": ("exhausted", 0), "ollama-qwen": ("exhausted", 0),
        }


@pytest.mark.parametrize("invalid", ["missing", "distinct", "not_adaptive"])
def test_studio_personal_requires_one_identical_profile_and_adaptive_dialogue(tmp_path, invalid):
    peer = StudioPeer(MODEL)
    primary = local(tmp_path, MODEL, peer)
    agent = primary
    if invalid == "missing":
        agent = None
    elif invalid == "distinct":
        # Even an equal model and matching port cannot supply a second budget.
        agent = local(tmp_path, MODEL, peer)
    workspace = ConversationWorkspace(tmp_path / "workspace", authorized=True)
    try:
        with pytest.raises(LocalWebRejected):
            AnalysisService(
                workspace.runtime_dir, conversation_workspace=workspace, enable_agent_profiles=True,
                conversation_profile=primary, studio_agent_profile=agent,
                adaptive_dialogue=invalid != "not_adaptive", adaptive_agents=False,
            )
        assert not peer.payloads and primary.application_turns_reserved == 0
    finally:
        workspace.close()
