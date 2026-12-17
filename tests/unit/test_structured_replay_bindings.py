"""Host-selected schema/replay composition is explicit and inert by default."""

import pytest

from apps.jarvis_console.collaboration_cli import main
from apps.jarvis_console.collaboration_models import build_local_bindings


def options(tmp_path):
    return {
        "bindings": ["research=qwen3:4b-instruct"],
        "reports": ["documentation=" + str(tmp_path / "not-read.txt")],
        "endpoint": "http://127.0.0.1:11434/v1/chat/completions",
        "upstream_egress_acknowledged": True,
    }


def test_replay_binding_composes_existing_schema_and_hermes_without_io(tmp_path):
    result = build_local_bindings(**options(tmp_path), hermes_context=True)
    port = result["research"].port
    assert port._structured_tool_output is True
    assert port._hermes_context is True
    assert port._native_tool_calls is False
    assert result["research"].include_canonical_history is False
    assert not list(tmp_path.iterdir())


def test_default_binding_keeps_legacy_wire_and_does_not_enable_history(tmp_path):
    result = build_local_bindings(**options(tmp_path))
    assert result["research"].port._structured_tool_output is True
    assert result["research"].port._hermes_context is False
    assert result["research"].include_canonical_history is False


@pytest.mark.parametrize("value", [None, 0, 1, "true", []])
def test_replay_requires_literal_host_boolean(tmp_path, value):
    with pytest.raises(ValueError, match="^collaboration_refused$"):
        build_local_bindings(**options(tmp_path), hermes_context=value)
    assert not list(tmp_path.iterdir())


def test_replay_and_native_modes_are_refused_before_runtime(tmp_path):
    with pytest.raises(ValueError, match="^collaboration_refused$"):
        build_local_bindings(**options(tmp_path), hermes_context=True, native_tool_calls=True)
    assert not list(tmp_path.iterdir())


def test_cli_replay_without_binding_is_refused_before_runtime(tmp_path, capsys):
    runtime = tmp_path / "private"
    assert main(["--runtime-dir", str(runtime), "--authorized-local", "--hermes-context",
                 "list-agents"]) == 2
    assert "collaboration_refused" in capsys.readouterr().out
    assert not runtime.exists()


def test_cli_conflicting_modes_are_refused_before_runtime(tmp_path, capsys):
    runtime = tmp_path / "private"
    assert main([
        "--runtime-dir", str(runtime), "--authorized-local", "--hermes-context",
        "--native-tool-calls", "--model-binding", "research=qwen3:4b-instruct",
        "--endpoint", "http://127.0.0.1:11434/v1/chat/completions",
        "--report", "doc=" + str(tmp_path / "not-read.txt"),
        "--acknowledge-upstream-egress", "run", "--task-id", "work", "--allow-core-turn",
    ]) == 2
    assert "collaboration_refused" in capsys.readouterr().out
    assert not runtime.exists()
