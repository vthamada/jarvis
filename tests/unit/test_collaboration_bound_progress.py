"""Phase narrowing is an explicit binding/CLI option, not a new grant."""

import json

import pytest

from apps.jarvis_console.collaboration_cli import main
from apps.jarvis_console.collaboration_models import build_local_bindings

ENDPOINT = "http://127.0.0.1:11434/v1/chat/completions"


def options(tmp_path):
    return {
        "bindings": ["research=local-model"],
        "reports": ["documentation=" + str(tmp_path / "unread.txt")],
        "endpoint": ENDPOINT, "upstream_egress_acknowledged": True,
    }


def test_bound_progress_is_explicit_and_legacy_default_stays_off(tmp_path):
    assert build_local_bindings(**options(tmp_path))["research"].port._bound_tool_progress is False
    assert build_local_bindings(**options(tmp_path), bound_tool_progress=True)[
        "research"].port._bound_tool_progress is True
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("value", [1, None, "true", []])
def test_bound_progress_rejects_non_boolean_before_io(tmp_path, value):
    with pytest.raises(ValueError, match="^collaboration_refused$"):
        build_local_bindings(**options(tmp_path), bound_tool_progress=value)
    assert not list(tmp_path.iterdir())


def test_native_mode_cannot_silently_disable_bound_progress(tmp_path):
    with pytest.raises(ValueError, match="^collaboration_refused$"):
        build_local_bindings(**options(tmp_path), native_tool_calls=True,
                             bound_tool_progress=True)
    assert not list(tmp_path.iterdir())


def test_bound_progress_without_binding_refuses_before_runtime(tmp_path, capsys):
    runtime = tmp_path / "private"
    assert main(["--runtime-dir", str(runtime), "--authorized-local", "--bound-tool-progress",
                 "list-agents"]) == 2
    assert "collaboration_refused" in capsys.readouterr().out
    assert not runtime.exists()


@pytest.mark.parametrize("bound", [False, True])
def test_cli_metadata_reports_only_explicit_progress_request(tmp_path, monkeypatch, capsys, bound):
    from apps.jarvis_console import collaboration_cli as cli
    from apps.jarvis_console import voice_pilot

    monkeypatch.setattr(voice_pilot, "_isolated_core", lambda _path: object())
    received = []

    def execute(_core, _args, *, model_bindings=None):
        received.append(model_bindings["research"].port._bound_tool_progress)
        return {"model_ref_resolved": True}

    monkeypatch.setattr(cli, "_execute", execute)
    arguments = [
        "--runtime-dir", str(tmp_path / "private"), "--authorized-local",
        "--acknowledge-upstream-egress", "--model-binding", "research=local-model",
        "--endpoint", ENDPOINT, "--report", "documentation=" + str(tmp_path / "unread"),
        *(["--bound-tool-progress"] if bound else []),
        "run", "--task-id", "work", "--allow-core-turn",
    ]
    assert main(arguments) == 0
    output = json.loads(capsys.readouterr().out)
    assert received == [bound]
    assert ("bound_tool_progress_requested" in output) is bound
    if bound:
        assert output["bound_tool_progress_requested"] is True
    assert not list(tmp_path.iterdir())


def test_cli_conflicting_progress_and_native_refuse_before_runtime(tmp_path, capsys):
    runtime = tmp_path / "private"
    assert main([
        "--runtime-dir", str(runtime), "--authorized-local", "--acknowledge-upstream-egress",
        "--model-binding", "research=local-model", "--endpoint", ENDPOINT,
        "--bound-tool-progress", "--native-tool-calls",
        "--report", "documentation=" + str(tmp_path / "unread"),
        "run", "--task-id", "work", "--allow-core-turn",
    ]) == 2
    assert "collaboration_refused" in capsys.readouterr().out
    assert not runtime.exists()
