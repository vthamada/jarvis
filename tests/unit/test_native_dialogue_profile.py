"""Explicit dialogue profile admission; no account, native process or model."""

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


def profile(tmp_path, **changes):
    peer, factories = Backend(), []

    def factory():
        factories.append(True)
        return peer

    value = NativeConversationProfile(
        **options(
            tmp_path,
            **(
                {
                    "reports": {},
                    "interaction_scope": "dialogue",
                    "port_factory": factory,
                }
                | changes
            ),
        )
    )
    return value, peer, factories


def test_dialogue_profile_is_explicit_and_inert_without_report_reader(tmp_path, monkeypatch):
    from operational_service.adapters.local_report_reader import LocalReportReader

    def forbidden(*_args, **_kwargs):
        pytest.fail("dialogue configuration cannot read files or construct a report reader")

    with monkeypatch.context() as patch:
        patch.setattr(LocalReportReader, "__init__", forbidden)
        for name in ("open", "read_text", "read_bytes", "stat", "exists", "mkdir"):
            patch.setattr(Path, name, forbidden)
        value, _peer, factories = profile(tmp_path)
        config = value.config_for(Event())
    assert type(config) is ModelDialogueConfig
    assert value.interaction_scope == "dialogue" and value.resource_ids == ()
    assert config.include_canonical_history is True
    assert value.application_turns_reserved == 0 and factories == []


def test_dialogue_uses_the_same_finite_host_budget_without_retry(tmp_path):
    value, peer, factories = profile(tmp_path, max_application_turns=2)
    ports = [value.config_for(Event()).port for _ in range(2)]
    for index, port in enumerate(ports):
        assert port.infer(request(request_id=f"dialogue-{index}")).status == "completed"
    assert ports[0].infer(request()).status == "failed"
    assert value.application_turns_reserved == len(peer.calls) == 2
    assert factories == [True]


def test_scope_change_cannot_turn_a_dialogue_ticket_into_a_report_reader(tmp_path):
    value, peer, factories = profile(tmp_path)
    port = value.config_for(Event()).port
    value._scope = "reports"
    assert port.infer(request()).status == "failed"
    assert peer.calls == factories == [] and value.application_turns_reserved == 0


def test_v2_loader_selects_dialogue_but_v1_cannot_silently_change_scope(tmp_path):
    data = options(tmp_path, reports={}, interaction_scope="dialogue")
    data.pop("authorized")
    for key in ("executable", "profile_dir", "runtime_parent", "model_catalog"):
        data[key] = str(data[key])
    data["schema_version"] = "jarvis-native-conversation-profile-v2"
    path = tmp_path / "dialogue-profile.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    value = load_native_conversation_profile(path, tmp_path / "other-workspace")
    assert value.interaction_scope == "dialogue"
    assert type(value.config_for(Event())) is ModelDialogueConfig
    data["schema_version"] = "jarvis-native-conversation-profile-v1"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="^invalid_native_conversation_profile$"):
        load_native_conversation_profile(path, tmp_path / "other-workspace")


@pytest.mark.parametrize(
    "changes",
    [
        {"interaction_scope": None},
        {"interaction_scope": True},
        {"interaction_scope": "auto"},
        {"reports": {"documentation": Path("C:/synthetic/report.txt")}},
        {"interaction_scope": "reports", "reports": {}},
    ],
)
def test_invalid_scope_and_report_combinations_never_construct_a_provider(tmp_path, changes):
    with pytest.raises(ValueError, match="^invalid_native_conversation_profile$"):
        profile(tmp_path, **changes)
