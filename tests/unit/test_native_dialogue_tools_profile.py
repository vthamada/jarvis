"""Explicit combined profile, inert until a separately consented Core request."""

import json
from pathlib import Path
from threading import Event

import pytest
from orchestrator_service.model_dialogue import ModelDialogueConfig
from test_native_conversation_profile import Backend, options, request

from apps.jarvis_api.native_conversation_profile import (
    NativeConversationProfile,
    load_native_conversation_profile,
)


def combined(tmp_path, **changes):
    backend, factories = Backend(), []

    def factory():
        factories.append(True)
        return backend

    profile = NativeConversationProfile(**options(
        tmp_path, interaction_scope="dialogue_tools", port_factory=factory, **changes,
    ))
    return profile, backend, factories


def test_combined_profile_is_inert_and_shares_one_port_budget_and_bindings(tmp_path, monkeypatch):
    def forbidden(*_args, **_kwargs):
        pytest.fail("constructing this host profile must not open files or a provider")

    with monkeypatch.context() as patch:
        for name in ("open", "read_text", "read_bytes", "stat", "exists", "mkdir"):
            patch.setattr(Path, name, forbidden)
        profile, backend, factories = combined(tmp_path)
        cancelled = Event()
        config = profile.config_for(cancelled)
    assert type(config) is ModelDialogueConfig
    assert config.report_tools.port is config.port
    assert config.report_tools.cancellation is config.cancellation is cancelled
    assert config.report_tools.model == config.model == profile.model
    assert config.report_tools.include_canonical_history is config.include_canonical_history is True
    assert config.report_tools.grounded_recall is True
    assert set(config.report_tools.reader.resource_ids) == {"documentation", "observability"}
    assert profile.application_turns_reserved == 0 and backend.calls == factories == []


def test_combined_branches_cannot_obtain_independent_provider_budgets(tmp_path):
    profile, backend, factories = combined(tmp_path, max_application_turns=2)
    config = profile.config_for(Event())
    assert config.port.infer(request(request_id="greeting")).status == "completed"
    assert config.report_tools.port.infer(request(request_id="report")).status == "completed"
    assert config.port.infer(request(request_id="third")).status == "failed"
    assert profile.application_turns_reserved == len(backend.calls) == 2
    assert factories == [True]


def test_v3_is_required_and_old_profile_versions_cannot_gain_tools(tmp_path):
    data = options(tmp_path, interaction_scope="dialogue_tools")
    data.pop("authorized")
    for key in ("executable", "profile_dir", "runtime_parent", "model_catalog"):
        data[key] = str(data[key])
    data["reports"] = {key: str(value) for key, value in data["reports"].items()}
    path = tmp_path / "combined-profile.json"
    for version in ("v1", "v2", "v3"):
        data["schema_version"] = "jarvis-native-conversation-profile-" + version
        path.write_text(json.dumps(data), encoding="utf-8")
        if version != "v3":
            with pytest.raises(ValueError, match="^invalid_native_conversation_profile$"):
                load_native_conversation_profile(path, tmp_path / "workspace")
        else:
            profile = load_native_conversation_profile(path, tmp_path / "workspace")
            assert profile.interaction_scope == "dialogue_tools"
            assert type(profile.config_for(Event())) is ModelDialogueConfig


@pytest.mark.parametrize("changes", [{"reports": {}}, {"reports": []}, {"reports": None}])
def test_combined_profile_requires_explicit_host_selected_reports(tmp_path, changes):
    with pytest.raises(ValueError, match="^invalid_native_conversation_profile$"):
        combined(tmp_path, **changes)


def test_mutated_combined_scope_is_refused_before_any_provider_work(tmp_path):
    profile, backend, factories = combined(tmp_path)
    port = profile.config_for(Event()).port
    profile._scope = "dialogue"
    assert port.infer(request()).status == "failed"
    assert profile.application_turns_reserved == 0 and backend.calls == factories == []
