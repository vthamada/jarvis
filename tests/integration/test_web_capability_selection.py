"""Read-only mode projection follows the host scope and durable selection."""
import pytest
from test_agent_provider_routes import create
from test_durable_conversation_service import identity
from test_studio_personal import host

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.native_conversation_profile import MODEL, NativeConversationProfile


@pytest.mark.parametrize("scope", ["reports", "dialogue", "dialogue_tools"])
def test_capabilities_never_conflate_report_and_dialogue_tickets(tmp_path, scope):
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    profile = NativeConversationProfile(
        authorized=True, model=MODEL, interaction_scope=scope,
        executable=tmp_path / "no-cli", profile_dir=tmp_path / "no-account",
        runtime_parent=tmp_path / "unused", model_catalog=tmp_path / "no-catalog",
        account_binding_sha256="a" * 64, timeout_seconds=5, max_application_turns=1,
        include_canonical_history=True, acknowledge_upstream_egress=True,
        acknowledge_native_internal_requests=True,
        reports={} if scope == "dialogue" else {"doc": tmp_path / "not-read.txt"},
        port_factory=lambda: pytest.fail("no inference"),
    )
    owner = identity("a")
    service = AnalysisService(runtime, conversation_profile=profile)
    try:
        assert service.configured_modes(owner) == {
            "generative": False, "conversation": scope == "reports",
            "dialogue": scope != "reports",
        }
        assert service.current_ticket(owner) is None
        assert profile.application_turns_reserved == 0
    finally:
        service.close()


def test_selected_agent_never_falls_back_to_a_different_personal_destination(tmp_path):
    owner = identity("a")
    with host(tmp_path, qwen_team=True) as (service, profile, studio, qwen):
        assert service.configured_modes(owner) == {
            "generative": False, "conversation": False, "dialogue": True,
        }
        assert service.conversation_list(owner)["selected_conversation_id"] is None
        create(service, owner, "ollama-qwen")
        assert service.configured_modes(owner)["dialogue"]
        assert not studio.payloads and not qwen.payloads and not profile.application_turns_reserved
    with host(tmp_path) as (service, profile, studio, _):
        owner = identity("b")
        assert not any(service.configured_modes(owner).values())
        assert not studio.payloads and not profile.application_turns_reserved
