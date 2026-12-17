"""Explicit host protocol overrides preserve legacy fallbacks and inert construction."""

import json
import socket

import pytest

from apps.jarvis_console.collaboration_cli import main
from apps.jarvis_console.collaboration_models import build_local_bindings

ENDPOINT = "http://127.0.0.1:11434/v1/chat/completions"


def options(tmp_path):
    return {
        "bindings": ["research=first-model", "review=second-model"],
        "reports": ["documentation=" + str(tmp_path / "unread.txt")],
        "endpoint": ENDPOINT, "upstream_egress_acknowledged": True,
    }


@pytest.fixture
def no_io(monkeypatch):
    attempts = []

    def forbidden(*_args, **_kwargs):
        attempts.append("socket")
        raise AssertionError("Binding construction must not open a socket")

    monkeypatch.setattr(socket, "socket", forbidden)
    return attempts


def flags(binding):
    port = binding.port
    return port._structured_tool_output, port._native_tool_calls, port._hermes_context


@pytest.mark.parametrize("global_flags,expected", [
    ({}, (True, False, False)),
    ({"native_tool_calls": True}, (False, True, False)),
    ({"hermes_context": True}, (True, False, True)),
])
def test_omitted_overrides_keep_each_legacy_global_protocol(
        tmp_path, no_io, global_flags, expected):
    result = build_local_bindings(**options(tmp_path), **global_flags)
    assert {flags(binding) for binding in result.values()} == {expected}
    assert not no_io and not list(tmp_path.iterdir())


@pytest.mark.parametrize("global_flags,overrides,expected", [
    ({}, ["review=native_tools"], [(True, False, False), (False, True, False)]),
    ({"hermes_context": True}, ["review=native_tools"],
     [(True, False, True), (False, True, False)]),
    ({"native_tool_calls": True}, ["research=hermes_replay", "review=structured_json"],
     [(True, False, True), (True, False, False)]),
    ({"hermes_context": True}, ["review=structured_json"],
     [(True, False, True), (True, False, False)]),
])
def test_effective_protocol_matches_provider_and_transport_without_io(
        tmp_path, no_io, global_flags, overrides, expected):
    result = build_local_bindings(**options(tmp_path), binding_protocols=overrides,
                                  **global_flags)
    assert [flags(binding) for binding in result.values()] == expected
    for binding in result.values():
        assert binding.port._transport._native_tool_calls is binding.port._native_tool_calls
        assert binding.grounded_recall is False
        assert binding.port._bound_tool_progress is False
    assert not no_io and not list(tmp_path.iterdir())


@pytest.mark.parametrize("overrides", [
    (), {}, True, "review=native_tools", [None], [1], ["review"],
    ["unknown=native_tools"], ["Review=native_tools"], ["=native_tools"],
    ["review=native_tools", "review=structured_json"],
    ["research=structured_json", "review=native_tools", "third=hermes_replay"],
    ["review="], ["review=auto"], ["review=hermes_context"],
    ["review=native_tools "], ["review=Native_Tools"], ["review=native_tools=extra"],
])
def test_invalid_protocol_matrix_refuses_without_io(tmp_path, no_io, overrides):
    with pytest.raises(ValueError, match="^collaboration_refused$"):
        build_local_bindings(**options(tmp_path), binding_protocols=overrides)
    assert not no_io and not list(tmp_path.iterdir())


@pytest.mark.parametrize("guard", ["grounded_recall", "bound_tool_progress"])
@pytest.mark.parametrize("native_alias", ["research", "review"])
def test_native_conflict_in_any_alias_refuses_before_host_selection(
        tmp_path, no_io, monkeypatch, guard, native_alias):
    from apps.jarvis_console import local_model_tool_loop_cli

    selected = []

    def forbidden(**_kwargs):
        selected.append(True)
        raise AssertionError("The complete matrix must validate before selecting any alias")

    monkeypatch.setattr(local_model_tool_loop_cli, "_host_selection", forbidden)
    with pytest.raises(ValueError, match="^collaboration_refused$"):
        build_local_bindings(**options(tmp_path), **{guard: True},
                             binding_protocols=[native_alias + "=native_tools"])
    assert not selected and not no_io and not list(tmp_path.iterdir())


@pytest.mark.parametrize("guard", ["grounded_recall", "bound_tool_progress"])
def test_non_native_protocols_preserve_explicit_guards(tmp_path, no_io, guard):
    result = build_local_bindings(**options(tmp_path), **{guard: True},
                                  binding_protocols=["review=hermes_replay"])
    assert flags(result["research"]) == (True, False, False)
    assert flags(result["review"]) == (True, False, True)
    for binding in result.values():
        if guard == "grounded_recall":
            assert binding.grounded_recall is True
        else:
            assert binding.port._bound_tool_progress is True
            assert binding.port._transport._bound_tool_progress is True
    assert not no_io and not list(tmp_path.iterdir())


@pytest.mark.parametrize("conflict", [
    {"native_tool_calls": True, "hermes_context": True},
    {"native_tool_calls": True, "grounded_recall": True},
    {"native_tool_calls": True, "bound_tool_progress": True},
])
def test_overrides_do_not_hide_invalid_legacy_global_settings(tmp_path, no_io, conflict):
    with pytest.raises(ValueError, match="^collaboration_refused$"):
        build_local_bindings(**options(tmp_path), **conflict,
                             binding_protocols=["research=structured_json",
                                                "review=structured_json"])
    assert not no_io and not list(tmp_path.iterdir())


@pytest.mark.parametrize("override", [False, True])
def test_cli_reports_only_opt_in_protocol_metadata(tmp_path, no_io, monkeypatch, capsys, override):
    from apps.jarvis_console import collaboration_cli, voice_pilot

    seen = []
    monkeypatch.setattr(voice_pilot, "_isolated_core", lambda _path: object())

    def execute(_core, _args, *, model_bindings=None):
        seen.extend(flags(binding) for binding in model_bindings.values())
        return {"model_ref_resolved": True}

    monkeypatch.setattr(collaboration_cli, "_execute", execute)
    arguments = [
        "--runtime-dir", str(tmp_path / "private"), "--authorized-local", "--hermes-context",
        "--model-binding", "research=first-model", "--endpoint", ENDPOINT,
        "--report", "documentation=" + str(tmp_path / "unread"),
        "--acknowledge-upstream-egress",
        *(["--binding-protocol", "research=structured_json"] if override else []),
        "run", "--task-id", "work", "--allow-core-turn",
    ]
    assert main(arguments) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["hermes_context_requested"] is True
    if override:
        assert seen == [(True, False, False)]
        assert output["binding_protocols_requested"] is True
        assert output["binding_protocol_override_count"] == 1
        assert "tool_output_protocol" not in output
    else:
        assert seen == [(True, False, True)]
        assert output["tool_output_protocol"] == "structured_json_with_hermes_replay"
        assert "binding_protocols_requested" not in output
        assert "binding_protocol_override_count" not in output
    assert ENDPOINT not in json.dumps(output) and "first-model" not in json.dumps(output)
    assert not no_io and not list(tmp_path.iterdir())
