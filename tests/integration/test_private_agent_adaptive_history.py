"""Private-agent history via the real workspace, Core and bounded local profiles."""

from dataclasses import replace

import pytest
from operational_service.adapters.local_report_reader import LocalReportReader
from test_durable_conversation_service import identity
from test_natural_dialogue_tools_core import MixedPeer
from test_web_local_conversation import FOLLOW, _respond

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import (
    ADAPTIVE_DIALOGUE_SCHEMA,
    DIALOGUE_TOOLS_SCHEMA,
    LocalWebRejected,
)
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.local_conversation_profile import LocalConversationProfile

MODEL = "qwen/qwen3-1.7b"
QUESTION = "Como evoluíram os indicadores registrados nas duas fichas?"
QUOTE = "Foram confirmadas 64 entregas."


class LocalPeer(MixedPeer):
    provider_id = "chat_completions_local"
    evidence_mode = "injected_transport"

    def infer(self, value, *, cancellation=None):
        assert value.model == MODEL
        response = super().infer(value, cancellation=cancellation)
        return replace(response, provider_id=self.provider_id, evidence_mode=self.evidence_mode)


def host(root, *, model=MODEL, **options):
    peer = LocalPeer(after=lambda value, proposal:
                     _respond(value, proposal) if value["query"] == FOLLOW else None)
    config = dict(authorized=True, timeout_seconds=15, max_application_turns=4,
                  include_canonical_history=True, acknowledge_upstream_egress=True,
                  port_factory=lambda: peer)
    local = LocalConversationProfile(reports={"personal": root / "own.txt"}, **config)
    studio = LocalConversationProfile(
        studio_model=model, reports={"documentation": root / "notes.txt",
                                     "observability": root / "missing.txt"}, **config,
    )
    workspace = ConversationWorkspace(root / "workspace", authorized=True)
    try:
        service = AnalysisService(
            workspace.runtime_dir, conversation_workspace=workspace,
            conversation_profile=local, local_agent_profile=local,
            studio_agent_profile=studio, enable_agent_profiles=True, adaptive_dialogue=True,
            **options,
        )
    except Exception:
        workspace.close()
        raise
    return service, peer, local, studio


def create(service, owner, name):
    agents = service.agent_create(owner, name=name, role="Confira os dados.",
                                  model_ref="lmstudio")["agents"]
    agent = next(item for item in agents if item["name"] == name)
    return service.agent_conversation_create(owner, agent["agent_id"])["conversation_id"]


def test_adaptive_personal_mode_alone_never_opts_in_a_private_agent(tmp_path):
    service, peer, local, studio = host(tmp_path)
    owner = identity("a")
    try:
        create(service, owner, "Lia")
        with pytest.raises(LocalWebRejected, match="conversation_unavailable"):
            service.issue_dialogue_ticket(owner, consent=True, all_reports=True)
        issued = service.issue_dialogue_ticket(owner, consent=True)
        assert issued["schema_version"] == DIALOGUE_TOOLS_SCHEMA
        assert local.application_turns_reserved == studio.application_turns_reserved == 0
        assert not peer.payloads
    finally:
        service.close()


def turn(service, owner, query, *, all_reports=False):
    issued = service.issue_dialogue_ticket(owner, consent=True, all_reports=all_reports)
    assert issued["schema_version"] == ADAPTIVE_DIALOGUE_SCHEMA
    ticket = issued["ticket"]
    service.submit_dialogue(owner, ticket, query, consent=True, all_reports=all_reports)
    service._worker.join(15)
    value = service.get_result(owner, ticket)
    assert value["status"] == "completed", value
    return ticket, value["result"]


def test_private_agent_restores_partial_without_rereading_or_reissuing(tmp_path, monkeypatch):
    reads = []
    read = LocalReportReader.read

    def record(reader, resource, **kwargs):
        reads.append(resource)
        return read(reader, resource, **kwargs)

    monkeypatch.setattr(LocalReportReader, "read", record)
    (tmp_path / "notes.txt").write_text(QUOTE, encoding="utf-8")
    service, peer, local, studio = host(tmp_path, adaptive_agents=True)
    owner = identity("a")
    try:
        selected = create(service, owner, "Lia")
        agent = service.agent_context(owner)["agent"]
        ticket, result = turn(service, owner, QUESTION, all_reports=True)
        assert result["dialogue_tools_status"] == "partial"
        assert result["dialogue_tools_error_code"] == "report_gap"
        assert result["dialogue_tools_observation_count"] == 1
        assert QUOTE in result["response_text"]
        assert "missing.txt" not in result["response_text"]
        assert result["authority"] == "none"
        assert len(peer.payloads) == studio.application_turns_reserved == 2
        assert local.application_turns_reserved == 0
        assert reads == ["documentation", "observability"]
        assert all(row["agent_context"]["agent_id"] == agent["agent_id"] for row in peer.payloads)
        page = service.conversation_turns(owner, selected)
        assert page["turns"] == [{"request_ref": ticket, "schema_version": ADAPTIVE_DIALOGUE_SCHEMA,
                                  "result": result}]
    finally:
        service.close()

    # Both sources changed. Restoring an entry must never recompute or upgrade it.
    (tmp_path / "notes.txt").write_text("Novo total: 89.", encoding="utf-8")
    (tmp_path / "missing.txt").write_text("Novas medições.", encoding="utf-8")
    restored, peer, local, studio = host(tmp_path, adaptive_agents=True)
    fresh = identity("b")
    try:
        assert restored.agent_context(fresh)["agent"] == agent
        assert restored.conversation_turns(fresh, selected) == page
        with pytest.raises(LocalWebRejected, match="analysis_ticket_refused"):
            restored.get_result(fresh, ticket)
        assert not peer.payloads
        assert studio.application_turns_reserved == local.application_turns_reserved == 0
        control = create(restored, fresh, "Rui")
        assert control != selected and not restored.conversation_turns(fresh, control)["turns"]
        with pytest.raises(LocalWebRejected, match="conversation_history_refused"):
            restored.conversation_turns(fresh, selected)
        _, answer = turn(restored, fresh, FOLLOW)
        assert peer.payloads[0]["conversation_recall"]["records"] == []
        assert QUOTE not in answer["response_text"]
        assert studio.application_turns_reserved == len(peer.payloads) == 1
        assert local.application_turns_reserved == 0
        restored.conversation_select(fresh, selected)
        assert restored.conversation_turns(fresh, selected) == page
        assert reads == ["documentation", "observability"]
    finally:
        restored.close()

    # Same alias, different model. History is readable but grants no new dispatch.
    changed, peer, local, studio = host(tmp_path, model="other/model", adaptive_agents=True)
    owner = identity("c")
    try:
        assert changed.conversation_turns(owner, selected) == page
        with pytest.raises(LocalWebRejected, match="agent_destination_unavailable"):
            changed.issue_dialogue_ticket(owner, consent=True, all_reports=True)
        assert not peer.payloads
        assert studio.application_turns_reserved == local.application_turns_reserved == 0
        assert reads == ["documentation", "observability"]
    finally:
        changed.close()
