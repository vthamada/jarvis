"""Only synthetic paths. A Web client cannot move authentication between profiles."""
import json

import pytest
from inference_service import codex_native_app_server_transport as native
from inference_service import codex_native_provider as provider
from test_native_conversation_profile import document, write_document

from apps.jarvis_api.native_conversation_profile import load_native_conversation_profile


def agent_config(root):
    return document(root) | {"schema_version": "jarvis-native-conversation-profile-v3",
                             "interaction_scope": "dialogue_tools", "native_slot": "agent"}


@pytest.fixture
def second(tmp_path, monkeypatch):
    monkeypatch.setattr(native, "_PROFILE", tmp_path / "codex-native")
    private = tmp_path / "agent"
    private.mkdir()
    data = agent_config(tmp_path)
    data.update(profile_dir=str(private / "codex-native"),
                runtime_parent=str(private / "codex-setup-runtime"),
                model_catalog=str(private / "catalog.json"),
                reports={"documentation": str(private / "jarvis-reports" / "documentation.txt")})
    target = private / "conversation-v2.json"
    target.write_text(json.dumps(data), encoding="utf8")
    return target


@pytest.mark.parametrize("key", ["model_catalog", "runtime_parent", "profile_dir", "reports"])
def test_agent_config_never_adopts_primary_state(tmp_path, second, key):
    data = json.loads(second.read_text(encoding="utf8"))
    data[key] = document(tmp_path)[key]
    second.write_text(json.dumps(data), encoding="utf8")
    with pytest.raises(ValueError):
        load_native_conversation_profile(second, tmp_path / "workspace", native_slot="agent")


def test_slot_must_match_and_survive_transport_composition(tmp_path, monkeypatch, second):
    target = second
    workspace = tmp_path / "workspace"
    with pytest.raises(ValueError):
        load_native_conversation_profile(target, workspace)
    profile = load_native_conversation_profile(target, workspace, native_slot="agent")
    assert profile.model_ref == "codex-agent"
    assert not profile.application_turns_reserved
    captured = []

    class Probe:
        def __init__(self, *args, **options):
            captured.append((args, options))

    monkeypatch.setattr(provider, "NativeSession", Probe)
    # No start, network, profile inspection or model. Only construct the transport.
    monkeypatch.setattr(provider.NativeTransport, "evidence_mode", property(lambda self: "live"))
    transport = profile._provider()._transport
    transport._session()
    assert len(captured) == 1
    assert captured[0][1]["native_slot"] == "agent"
    assert captured[0][1]["expected_account_binding_sha256"] == profile._account
    transport._native_slot = "primary"
    with pytest.raises(provider.CodexAppServerTransportError, match="codex_unsafe_config"):
        transport._fence()


@pytest.mark.parametrize("slot", ["agent", "default", True, "", "primary "])
def test_secondary_cannot_adopt_old_settings(tmp_path, slot):
    with pytest.raises(ValueError):
        load_native_conversation_profile(write_document(tmp_path), tmp_path / "workspace",
                                         native_slot=slot)
