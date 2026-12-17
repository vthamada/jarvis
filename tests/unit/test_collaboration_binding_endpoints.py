"""Explicit per-alias destinations stay inert and never broaden loopback policy."""

import socket

import pytest

from apps.jarvis_console.collaboration_cli import main
from apps.jarvis_console.collaboration_models import build_local_bindings

FIRST = "http://127.0.0.1:11434/v1/chat/completions"
SECOND = "http://127.0.0.1:1234/v1/chat/completions"


def options(tmp_path):
    return {
        "bindings": ["research=first-local-model", "review=second-local-model"],
        "reports": ["documentation=" + str(tmp_path / "unread.txt")],
        "endpoint": FIRST, "upstream_egress_acknowledged": True,
    }


@pytest.fixture
def no_io(monkeypatch):
    attempts = []

    def forbidden(*_args, **_kwargs):
        attempts.append("socket")
        raise AssertionError("Configuration must not connect")

    monkeypatch.setattr(socket, "socket", forbidden)
    return attempts


def test_alias_override_keeps_global_fallback_and_exact_model(tmp_path, no_io):
    result = build_local_bindings(**options(tmp_path), binding_endpoints=["review=" + SECOND])
    assert result["research"].model == "first-local-model"
    assert result["review"].model == "second-local-model"
    assert result["research"].port._transport._port == 11434
    assert result["review"].port._transport._port == 1234
    assert not no_io and not list(tmp_path.iterdir())


def test_complete_explicit_matrix_needs_no_global_endpoint(tmp_path, no_io):
    result = build_local_bindings(**(options(tmp_path) | {"endpoint": None}),
                                  binding_endpoints=["research=" + FIRST, "review=" + SECOND])
    assert result["research"].port._transport._port == 11434
    assert result["review"].port._transport._port == 1234
    assert not no_io and not list(tmp_path.iterdir())


def test_ipv6_override_uses_existing_numeric_loopback_policy(tmp_path, no_io):
    result = build_local_bindings(**options(tmp_path),
                                  binding_endpoints=["review=http://[::1]:1234/v1/chat/completions"])
    assert result["review"].port._transport._host == "::1"
    assert not no_io and not list(tmp_path.iterdir())


@pytest.mark.parametrize("overrides", [
    ("review=" + SECOND,), {}, "review=" + SECOND, 1,
    [None], ["review"], ["unknown=" + SECOND], ["=" + SECOND],
    ["review=" + SECOND, "review=" + FIRST],
    ["research=" + FIRST, "review=" + SECOND, "unknown=" + SECOND],
    ["review="], ["review=http://localhost:1234/v1/chat/completions"],
    ["review=https://remote.example/v1/chat/completions"],
    ["review=http://192.168.1.2:1234/v1/chat/completions"],
    ["review=http://127.0.0.1:1234/v1/chat/completions?token=private-value"],
    ["review=http://user:private-value@127.0.0.1:1234/v1/chat/completions"],
    ["review=http://127.0.0.1:0/v1/chat/completions"],
    ["review=http://127.0.0.1:1234/v1/chat/completions#fragment"],
    ["review=http://127.0.0.1:1234/api/chat"],
])
def test_invalid_override_refuses_before_io(tmp_path, no_io, overrides):
    with pytest.raises(ValueError, match="^collaboration_refused$"):
        build_local_bindings(**options(tmp_path), binding_endpoints=overrides)
    assert not no_io and not list(tmp_path.iterdir())


@pytest.mark.parametrize("fallback", [None, "", "https://remote.example/v1/chat/completions"])
def test_incomplete_or_invalid_fallback_is_not_silently_ignored(tmp_path, no_io, fallback):
    overrides = ["review=" + SECOND]
    if fallback is not None:
        overrides.append("research=" + FIRST)
    with pytest.raises(ValueError, match="^collaboration_refused$"):
        build_local_bindings(**(options(tmp_path) | {"endpoint": fallback}),
                             binding_endpoints=overrides)
    assert not no_io and not list(tmp_path.iterdir())


def test_legacy_global_configuration_remains_unchanged(tmp_path, no_io):
    result = build_local_bindings(**options(tmp_path))
    assert {binding.port._transport._port for binding in result.values()} == {11434}
    assert not no_io and not list(tmp_path.iterdir())


def test_cli_endpoint_override_without_model_refuses_before_runtime(tmp_path, no_io, capsys):
    runtime = tmp_path / "private-runtime"
    assert main(["--runtime-dir", str(runtime), "--authorized-local",
                 "--binding-endpoint", "research=" + FIRST, "list-agents"]) == 2
    assert not runtime.exists() and not no_io
    assert "collaboration_refused" in capsys.readouterr().out


@pytest.mark.parametrize("override", ["unknown=" + SECOND, "review=http://private-value"])
def test_cli_invalid_override_does_not_create_runtime_or_echo_value(
        tmp_path, no_io, capsys, override):
    runtime = tmp_path / "private-runtime"
    assert main([
        "--runtime-dir", str(runtime), "--authorized-local", "--acknowledge-upstream-egress",
        "--model-binding", "research=first-local-model", "--endpoint", FIRST,
        "--binding-endpoint", override, "--report", "documentation=" + str(tmp_path / "unread"),
        "run", "--task-id", "task", "--allow-core-turn",
    ]) == 2
    output = capsys.readouterr()
    assert "collaboration_refused" in output.out and override not in output.out + output.err
    assert not runtime.exists() and not no_io


def test_cli_override_does_not_replace_egress_consent(tmp_path, no_io, capsys):
    runtime = tmp_path / "private-runtime"
    assert main([
        "--runtime-dir", str(runtime), "--authorized-local", "--model-binding", "research=model",
        "--binding-endpoint", "research=" + FIRST,
        "--report", "documentation=" + str(tmp_path / "unread"),
        "run", "--task-id", "task", "--allow-core-turn",
    ]) == 2
    assert not runtime.exists() and not no_io
    assert "collaboration_refused" in capsys.readouterr().out


def test_cli_override_is_run_only_even_with_model_binding(tmp_path, no_io, capsys):
    runtime = tmp_path / "private-runtime"
    assert main([
        "--runtime-dir", str(runtime), "--authorized-local", "--acknowledge-upstream-egress",
        "--model-binding", "research=model", "--binding-endpoint", "research=" + FIRST,
        "--report", "documentation=" + str(tmp_path / "unread"), "list-agents",
    ]) == 2
    assert not runtime.exists() and not no_io
    assert "collaboration_refused" in capsys.readouterr().out
