"""Real workspace / Core; only inference edges are synthetic and counted."""
from dataclasses import replace

import pytest
from test_durable_conversation_service import ask, identity
from test_local_dialogue_tools_web import FOLLOW, GREETING, QUERY, NativeMixedPeer, configured

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration
from apps.jarvis_api.local_conversation_profile import LocalConversationProfile


class LocalPeer(NativeMixedPeer):
    provider_id = "chat_completions_local"

    def infer(self, value, *, cancellation=None):
        assert value.model == "qwen3:4b-instruct"
        result = super().infer(value, cancellation=cancellation)
        return replace(result, provider_id=self.provider_id)


def service_at(root, *, remote=True, local=True, maximum=5):
    unused, native, cloud, _ = configured(root / "native")
    unused.close()
    peer = LocalPeer()
    path = root / "local.txt"
    path.write_text("There are 42 reviewed documents.", encoding="utf-8")
    qwen = LocalConversationProfile(
        authorized=True, reports={"documentation": path}, timeout_seconds=15,
        max_application_turns=maximum, include_canonical_history=True,
        acknowledge_upstream_egress=True, port_factory=lambda: peer,
    )
    workspace = ConversationWorkspace(root / "workspace", authorized=True)
    service = AnalysisService(
        workspace.runtime_dir, conversation_workspace=workspace,
        conversation_profile=native if remote else qwen, enable_agent_profiles=True,
        local_agent_profile=qwen if local else None, adaptive_dialogue=not remote,
    )
    return service, cloud, peer


def create(service, owner, ref):
    snapshot = service.agent_create(owner, name=ref, role="Help briefly.", model_ref=ref)
    row = next(row for row in snapshot["agents"] if row["model_ref"] == ref)
    service.agent_conversation_create(owner, row["agent_id"])
    return row["agent_id"]


def test_per_agent_route_tools_restart_history_and_budget_isolation(tmp_path):
    owner = identity("a")
    service, cloud, peer = service_at(tmp_path)
    try:
        refs = [m["model_ref"] for m in service.agent_profiles(owner)["models"]]
        assert refs == ["default", "ollama-qwen"]
        create(service, owner, "ollama-qwen")
        with pytest.raises(LocalWebRejected):
            service.issue_dialogue_ticket(owner, consent=False)
        _, greeting = ask(service, owner, GREETING)
        assert greeting["dialogue_tools_status"] == "completed"
        assert len(peer.payloads) == 1 and not cloud.payloads
        _, report = ask(service, owner, QUERY)
        assert report["dialogue_tools_observation_count"] == 1
        assert len(peer.payloads) == 3 and not cloud.payloads
    finally:
        service.close()
    service, cloud, peer = service_at(tmp_path, maximum=1)
    try:
        _, recall = ask(service, owner, FOLLOW)
        assert GREETING in dialogue_tools_narration(recall)
        with pytest.raises(LocalWebRejected):
            service.issue_dialogue_ticket(owner, consent=True)
        assert not cloud.payloads
        create(service, owner, "default")
        ask(service, owner, FOLLOW)
        assert len(cloud.payloads) == len(peer.payloads) == 1
        assert cloud.payloads[0]["conversation_recall"]["records"] == []
    finally:
        service.close()


@pytest.mark.parametrize("missing", ["default", "ollama-qwen"])
def test_offline_alias_is_not_rebound_to_another_engine(tmp_path, missing):
    owner = identity("b")
    service, _, _ = service_at(tmp_path)
    try:
        identifier = create(service, owner, missing)
        ask(service, owner, GREETING)
    finally:
        service.close()
    service, cloud, peer = service_at(
        tmp_path, local=missing != "ollama-qwen", remote=missing != "default",
    )
    try:
        snapshot = service.agent_profiles(owner)
        assert missing not in {model["model_ref"] for model in snapshot["models"]}
        assert snapshot["agents"][0]["model_ref"] == missing
        selected = service.agent_context(owner)["conversation_id"]
        page = service.conversation_turns(owner, selected)
        assert page["turns"][0]["result"]["query"] == GREETING
        with pytest.raises(LocalWebRejected):
            service.issue_dialogue_ticket(owner, consent=True)
        for ref in (missing, "http://example.invalid", "other", None):
            with pytest.raises(LocalWebRejected):
                service.agent_create(owner, name="X", role="R", model_ref=ref)
        service.agent_status(owner, identifier, status="paused")
        assert not cloud.payloads and not peer.payloads
    finally:
        service.close()
