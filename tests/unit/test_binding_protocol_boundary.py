"""Per-alias protocol selection fails before runtime and keeps wire flags paired.

No model/server is used. Sentinels observe genuine I/O/Core boundaries, leaving
binding parsing, endpoint validation and real provider construction untouched.
"""

import copy
import json
import socket
import sqlite3

import pytest

from apps.jarvis_console import collaboration_cli, voice_pilot
from apps.jarvis_console.collaboration_models import build_local_bindings

ENDPOINT = "http://127.0.0.1:11434/v1/chat/completions"


@pytest.fixture
def no_runtime_or_io(monkeypatch):
    attempted = []

    def forbidden(label):
        def refuse(*_args, **_kwargs):
            attempted.append(label)
            raise AssertionError("Protocol validation must precede " + label)
        return refuse

    monkeypatch.setattr(socket, "socket", forbidden("socket"))
    monkeypatch.setattr(sqlite3, "connect", forbidden("sqlite"))
    monkeypatch.setattr(voice_pilot, "_isolated_core", forbidden("core"))
    return attempted


def options(tmp_path):
    return {
        "bindings": ["research=first-local-model", "review=second-local-model"],
        "reports": ["documentation=" + str(tmp_path / "not-read.txt")],
        "endpoint": ENDPOINT, "upstream_egress_acknowledged": True,
    }


def cli_args(tmp_path, *extra):
    return [
        "--runtime-dir", str(tmp_path / "private-runtime"), "--authorized-local",
        "--acknowledge-upstream-egress", "--model-binding", "research=first-local-model",
        "--model-binding", "review=second-local-model", "--endpoint", ENDPOINT,
        "--report", "documentation=" + str(tmp_path / "not-read.txt"), *extra,
        "run", "--task-id", "research-work", "--allow-core-turn",
    ]


@pytest.mark.parametrize("extra", [
    ("--binding-protocol", "review=native_tools", "--grounded-recall"),
    ("--binding-protocol", "review=native_tools", "--bound-tool-progress"),
    ("--binding-protocol", "research=structured_json",
     "--binding-protocol", "review=native_tools", "--grounded-recall"),
    ("--binding-protocol", "research=hermes_replay",
     "--binding-protocol", "review=native_tools", "--bound-tool-progress"),
])
def test_incompatible_unselected_alias_refuses_before_any_runtime_or_io(
        tmp_path, capsys, no_runtime_or_io, extra):
    assert collaboration_cli.main(cli_args(tmp_path, *extra)) == 2
    output = capsys.readouterr()
    assert json.loads(output.out) == {
        "status": "refused", "error_code": "collaboration_refused",
    }
    assert not output.err and ENDPOINT not in output.out
    assert "not-read.txt" not in output.out and "research-work" not in output.out
    assert no_runtime_or_io == []
    assert not (tmp_path / "private-runtime").exists()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("overrides", [
    ("review=native_tools",), {"review": "native_tools"}, "review=native_tools", True,
    [None], [1], [{}], ["review"], ["=native_tools"], ["review="],
    ["unknown=native_tools"], ["researcher=native_tools"],
    ["review=native"], ["review=NATIVE_TOOLS"], ["review=native_tools-extra"],
    ["review=native_tools=extra"], ["review= native_tools"],
    ["review=native_tools", "review=structured_json"],
    ["research=structured_json", "review=native_tools", "extra=hermes_replay"],
])
def test_protocol_overrides_require_exact_list_aliases_and_closed_names(
        tmp_path, no_runtime_or_io, overrides):
    with pytest.raises(ValueError, match="^collaboration_refused$"):
        build_local_bindings(**options(tmp_path), binding_protocols=overrides)
    assert no_runtime_or_io == [] and not list(tmp_path.iterdir())


@pytest.mark.parametrize("override", [
    "researcher=native_tools", "unknown=private-value", "review=native",
    "review=hermes_replay_suffix", "review=NATIVE_TOOLS", "review=private-value",
])
def test_cli_unknown_alias_and_protocol_never_prefix_match_or_echo_values(
        tmp_path, capsys, no_runtime_or_io, override):
    assert collaboration_cli.main(cli_args(tmp_path, "--binding-protocol", override)) == 2
    output = capsys.readouterr()
    assert json.loads(output.out) == {
        "status": "refused", "error_code": "collaboration_refused",
    }
    assert not output.err and override not in output.out
    assert no_runtime_or_io == [] and not list(tmp_path.iterdir())


@pytest.mark.parametrize("flag", [
    "native_tool_calls", "hermes_context", "grounded_recall", "bound_tool_progress",
])
@pytest.mark.parametrize("value", [None, 0, 1, "true", [], {}])
def test_override_does_not_coerce_invalid_global_boolean_configuration(
        tmp_path, no_runtime_or_io, flag, value):
    with pytest.raises(ValueError, match="^collaboration_refused$"):
        build_local_bindings(
            **(options(tmp_path) | {flag: value}),
            binding_protocols=["research=structured_json", "review=structured_json"],
        )
    assert no_runtime_or_io == [] and not list(tmp_path.iterdir())


@pytest.mark.parametrize("globals_", [
    {"native_tool_calls": True, "hermes_context": True},
    {"native_tool_calls": True, "grounded_recall": True},
    {"native_tool_calls": True, "bound_tool_progress": True},
])
def test_overrides_do_not_silently_rescue_legacy_global_conflicts(
        tmp_path, no_runtime_or_io, globals_):
    with pytest.raises(ValueError, match="^collaboration_refused$"):
        build_local_bindings(
            **(options(tmp_path) | globals_),
            binding_protocols=["research=structured_json", "review=structured_json"],
        )
    assert no_runtime_or_io == [] and not list(tmp_path.iterdir())


def _wire_flags(binding):
    port, transport = binding.port, binding.port._transport
    return {
        "structured": port._structured_tool_output,
        "native": port._native_tool_calls,
        "hermes": port._hermes_context,
        "progress": port._bound_tool_progress,
        "transport_native": transport._native_tool_calls,
        "transport_progress": transport._bound_tool_progress,
        "grounded": binding.grounded_recall,
    }


@pytest.mark.parametrize("global_flags,override,first,second", [
    ({}, "review=native_tools", (True, False, False), (False, True, False)),
    ({}, "review=hermes_replay", (True, False, False), (True, False, True)),
    ({"native_tool_calls": True}, "review=structured_json",
     (False, True, False), (True, False, False)),
    ({"hermes_context": True}, "review=structured_json",
     (True, False, True), (True, False, False)),
    ({"hermes_context": True}, "review=native_tools",
     (True, False, True), (False, True, False)),
])
def test_alias_override_does_not_cross_protocol_flags_between_providers_and_transports(
        tmp_path, no_runtime_or_io, global_flags, override, first, second):
    configuration = options(tmp_path) | global_flags | {"binding_protocols": [override]}
    frozen = copy.deepcopy(configuration)
    bindings = build_local_bindings(**configuration)
    for alias, expected in (("research", first), ("review", second)):
        flags = _wire_flags(bindings[alias])
        assert (flags["structured"], flags["native"], flags["hermes"]) == expected
        assert flags["transport_native"] is flags["native"]
        assert flags["transport_progress"] is flags["progress"] is False
        assert flags["grounded"] is False
    assert bindings["research"].port is not bindings["review"].port
    assert configuration == frozen
    assert no_runtime_or_io == [] and not list(tmp_path.iterdir())


@pytest.mark.parametrize("protocol", ["structured_json", "hermes_replay"])
def test_grounded_and_progress_remain_explicit_non_protocol_flags(
        tmp_path, no_runtime_or_io, protocol):
    bindings = build_local_bindings(
        **options(tmp_path), grounded_recall=True, bound_tool_progress=True,
        binding_protocols=["review=" + protocol],
    )
    for binding in bindings.values():
        flags = _wire_flags(binding)
        assert flags["grounded"] is True
        assert flags["progress"] is flags["transport_progress"] is True
        assert flags["native"] is flags["transport_native"] is False
    assert no_runtime_or_io == [] and not list(tmp_path.iterdir())


def test_protocol_option_is_not_an_abbreviated_cli_prefix(tmp_path, capsys, no_runtime_or_io):
    assert collaboration_cli.main(cli_args(tmp_path, "--binding-proto", "review=native_tools")) == 2
    assert "collaboration_refused" in capsys.readouterr().out
    assert no_runtime_or_io == [] and not list(tmp_path.iterdir())


def test_protocol_override_without_model_binding_never_initializes_core(
        tmp_path, capsys, no_runtime_or_io):
    assert collaboration_cli.main([
        "--runtime-dir", str(tmp_path / "private-runtime"), "--authorized-local",
        "--binding-protocol", "review=native_tools", "list-agents",
    ]) == 2
    assert "collaboration_refused" in capsys.readouterr().out
    assert no_runtime_or_io == [] and not list(tmp_path.iterdir())


def test_cli_option_is_real_and_valid_mixed_bindings_reach_only_the_core_boundary(
        tmp_path, monkeypatch, capsys, no_runtime_or_io):
    reached = []

    def create_core(_runtime):
        reached.append("core")
        return object()

    def execute(_core, _args, *, model_bindings=None):
        assert _wire_flags(model_bindings["research"])["native"] is False
        flags = _wire_flags(model_bindings["review"])
        assert flags["native"] is flags["transport_native"] is True
        assert flags["structured"] is flags["hermes"] is False
        reached.append("execute")
        return {"model_ref_resolved": True}

    # Genuine external seams only: do not mock parsing, bindings or providers.
    monkeypatch.setattr(voice_pilot, "_isolated_core", create_core)
    monkeypatch.setattr(collaboration_cli, "_execute", execute)
    arguments = cli_args(tmp_path, "--binding-protocol", "review=native_tools")
    assert collaboration_cli.main(arguments) == 0
    assert json.loads(capsys.readouterr().out)["model_profile_resolved"] is True
    assert reached == ["core", "execute"] and no_runtime_or_io == []
    assert not list(tmp_path.iterdir())
