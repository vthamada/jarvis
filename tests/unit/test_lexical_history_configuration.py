"""Host-only opt-in, fenced consistently across native dialogue and report loops."""

import json
from dataclasses import replace
from threading import Event

import pytest
from operational_service.adapters.local_report_reader import LocalReportReader
from orchestrator_service.model_dialogue import ModelDialogueConfig
from orchestrator_service.model_tool_loop import ModelToolLoopConfig, scoped_model_tool_loop
from test_native_conversation_profile import options

from apps.jarvis_api.native_conversation_profile import (
    NativeConversationProfile,
    load_native_conversation_profile,
)


class MixedPeer:
    def infer(self, *_args, **_kwargs):
        pytest.fail("configuration must not call a model")


def profile(tmp_path, peer, *, history=True):
    tools = ModelToolLoopConfig(
        port=peer, model="synthetic", reader=LocalReportReader({"report": tmp_path / "report.txt"}),
        include_canonical_history=history, grounded_recall=True,
    )
    return ModelDialogueConfig(port=peer, model="synthetic", include_canonical_history=history,
                               report_tools=tools)


def test_recent_mode_remains_default_and_lexical_parent_child_must_match(tmp_path):
    config = profile(tmp_path, MixedPeer())
    assert config.include_lexical_history is config.report_tools.include_lexical_history is False
    with pytest.raises(ValueError):
        replace(config, include_lexical_history=True)
    child = replace(config.report_tools, include_lexical_history=True)
    combined = replace(config, include_lexical_history=True, report_tools=child)
    assert combined.include_lexical_history and combined.report_tools.include_lexical_history


@pytest.mark.parametrize("value", [None, 0, 1, "true", [], {}])
def test_lexical_flags_are_literal_booleans(tmp_path, value):
    config = profile(tmp_path, MixedPeer())
    with pytest.raises(ValueError):
        replace(config, include_lexical_history=value)
    with pytest.raises(ValueError):
        replace(config.report_tools, include_lexical_history=value)


def test_lexical_history_requires_history_and_grounded_tool_recall(tmp_path):
    config = profile(tmp_path, MixedPeer(), history=False)
    with pytest.raises(ValueError):
        replace(config, include_lexical_history=True)
    with pytest.raises(ValueError):
        replace(config.report_tools, include_lexical_history=True)
    tools = profile(tmp_path, MixedPeer()).report_tools
    with pytest.raises(ValueError):
        replace(tools, include_lexical_history=True, grounded_recall=False)


def test_wide_history_cannot_mix_agent_context_or_host_supplied_history(tmp_path):
    tools = replace(profile(tmp_path, MixedPeer()).report_tools, include_lexical_history=True)
    for changes in ({"agent_context": object()}, {"agent_context": None, "history": []},
                    {"agent_context": None, "history": (object(),)}):
        with pytest.raises(ValueError):
            with scoped_model_tool_loop(object(), object(), tools, **changes):
                pytest.fail("mixed scope admitted")


@pytest.mark.parametrize("scope", ["reports", "dialogue", "dialogue_tools"])
def test_native_opt_in_is_inert_fenced_and_applied_to_both_branches(tmp_path, scope):
    factories = []
    data = options(tmp_path, interaction_scope=scope, include_lexical_history=True,
                   port_factory=lambda: factories.append(True))
    if scope == "dialogue":
        data["reports"] = {}
    native = NativeConversationProfile(**data)
    config = native.config_for(Event())
    assert config.include_lexical_history is True
    if type(config) is ModelDialogueConfig and config.report_tools is not None:
        assert config.report_tools.include_lexical_history is True
    assert native.application_turns_reserved == 0 and factories == []
    for value in (False, 1):
        native._lexical = value
        with pytest.raises(ValueError):
            native.ensure_available()


def test_explicit_profile_file_can_enable_lexical_without_opening_provider(tmp_path):
    data = options(tmp_path, interaction_scope="dialogue_tools", include_lexical_history=True)
    data.pop("authorized")
    for key in ("executable", "profile_dir", "runtime_parent", "model_catalog"):
        data[key] = str(data[key])
    data["reports"] = {key: str(value) for key, value in data["reports"].items()}
    data["schema_version"] = "jarvis-native-conversation-profile-v3"
    path = tmp_path / "lexical-profile.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    native = load_native_conversation_profile(path, tmp_path / "workspace")
    assert native.config_for(Event()).include_lexical_history is True
    assert native.application_turns_reserved == 0
    data["include_canonical_history"] = False
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        load_native_conversation_profile(path, tmp_path / "workspace")
