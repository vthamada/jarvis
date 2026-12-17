"""Real owned pipes against a synthetic peer, never installed Codex or a model."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import threading
from pathlib import Path

import inference_service.codex_app_server_transport as transport_module
import pytest
from inference_service.codex_app_server_transport import (
    CodexAppServerTransport,
    CodexAppServerTransportError,
)

PEER = Path(__file__).parents[1] / "fixtures" / "codex_app_server_fake_peer.py"


def payload(**changes):
    return {
        "model": "gpt-6.1-sol",
        "instructions": "Core instructions exactly.",
        "messages": [{"role": "user", "content": "Synthetic public context exactly."}],
        "output_schema": None,
        "max_output_chars": 32_000,
        **changes,
    }


class OwnedProcesses:
    def __init__(self, root, mode="normal"):
        self.root, self.mode = root, mode
        self.children = []
        self.options = []
        self.logs = []
        self.markers = []

    def __call__(self, args, **options):
        index = len(self.children)
        log, marker = self.root / f"peer-{index}.jsonl", self.root / f"peer-{index}.pid"
        child = subprocess.Popen(
            [sys.executable, "-u", str(PEER), self.mode, str(log), str(marker)],
            **options,
        )
        self.children.append(child)
        self.options.append((args, options))
        self.logs.append(log)
        self.markers.append(marker)
        return child


def prepared(tmp_path, *, mode="normal", authorized=True):
    parent = tmp_path / "runtimes"
    parent.mkdir()
    processes = OwnedProcesses(tmp_path, mode)
    port = CodexAppServerTransport(
        executable=sys.executable,
        runtime_parent=parent,
        authorized=authorized,
        process_factory=processes,
    )
    return port, processes, parent


def invoke(port, *, seconds=3, cancel=None, value=None):
    return port(
        payload() if value is None else value,
        timeout_seconds=seconds,
        cancellation=threading.Event() if cancel is None else cancel,
    )


def assert_clean(processes, parent):
    assert processes.children
    assert all(child.poll() is not None for child in processes.children)
    assert all(
        child.stdin.closed and child.stdout.closed and child.stderr.closed
        for child in processes.children
    )
    assert list(parent.iterdir()) == []


def logged(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_constructor_is_inert_and_default_route_off(tmp_path):
    calls = []
    port = CodexAppServerTransport(
        executable="not-a-real-codex",
        runtime_parent=tmp_path,
        process_factory=lambda *_args, **_options: calls.append(True),
    )
    assert calls == [] and port.evidence_mode == "injected_transport"
    assert not list(tmp_path.iterdir())
    with pytest.raises(CodexAppServerTransportError) as error:
        invoke(port)
    assert error.value.code == "codex_not_authorized" and calls == []
    assert not list(tmp_path.iterdir())


def test_live_catalog_guard_precedes_token_read_and_process_launch(tmp_path, monkeypatch):
    calls = []
    executable = Path(sys.executable)
    monkeypatch.setattr(
        transport_module, "CLI_SHA256", hashlib.sha256(executable.read_bytes()).hexdigest()
    )
    monkeypatch.setattr(transport_module, "REVIEWED_CATALOG_SHA256", None)

    def forbidden_launch(*_args, **_options):
        calls.append("launch")
        raise AssertionError("Must not launch a real process")

    monkeypatch.setattr(transport_module.subprocess, "Popen", forbidden_launch)
    port = CodexAppServerTransport(
        executable=executable,
        runtime_parent=tmp_path,
        authorized=True,
        token_supplier=lambda: calls.append("token"),
    )
    with pytest.raises(CodexAppServerTransportError) as error:
        invoke(port)
    assert error.value.code == "codex_unsafe_config" and calls == []
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("mode", ["normal", "early-items"])
def test_real_pipe_rpc_handshake_one_turn_and_early_notifications(tmp_path, mode):
    port, processes, parent = prepared(tmp_path, mode=mode)
    result = json.loads(invoke(port))
    assert result == {
        "model": "gpt-6.1-sol",
        "status": "completed",
        "text": "Synthetic exact answer.",
        "input_tokens": None,
        "output_tokens": None,
    }
    records = logged(processes.logs[0])
    assert [item["method"] for item in records] == [
        "initialize",
        "initialized",
        "thread/start",
        "turn/start",
    ]
    thread, turn = records[2]["params"], records[3]["params"]
    assert thread["baseInstructions"] == ""
    assert thread["developerInstructions"] == "Core instructions exactly."
    assert thread["ephemeral"] is True and thread["dynamicTools"] == []
    assert thread["allowProviderModelFallback"] is False
    assert turn["input"] == [{"type": "text", "text": "Synthetic public context exactly."}]
    assert "outputSchema" not in turn
    assert port.evidence_mode == "injected_transport"
    assert_clean(processes, parent)


def test_each_proposal_has_fresh_process_and_home_no_hidden_history(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-must-not-be-inherited")
    monkeypatch.setenv("JARVIS_CODEX_PLAN_TOKEN", "synthetic-must-not-be-inherited")
    port, processes, parent = prepared(tmp_path)
    invoke(port)
    invoke(port)
    assert len(processes.children) == 2
    homes = [options["env"]["CODEX_HOME"] for _, options in processes.options]
    assert len(set(homes)) == 2
    for log in processes.logs:
        assert [item["method"] for item in logged(log)] == [
            "initialize",
            "initialized",
            "thread/start",
            "turn/start",
        ]
    for _, options in processes.options:
        assert "OPENAI_API_KEY" not in options["env"]
        assert "JARVIS_CODEX_PLAN_TOKEN" not in options["env"]
        assert options["cwd"] != str(tmp_path)
    assert_clean(processes, parent)


@pytest.mark.parametrize(
    "mode,code",
    [
        ("server-request", "codex_unsafe_config"),
        ("native:commandExecution", "codex_unsafe_config"),
        ("native:fileChange", "codex_unsafe_config"),
        ("native:mcpToolCall", "codex_unsafe_config"),
        ("native:dynamicToolCall", "codex_unsafe_config"),
        ("native:webSearch", "codex_unsafe_config"),
        ("wrong-turn", "codex_protocol_error"),
        ("wrong-completion", "codex_protocol_error"),
        ("failed-turn", "codex_inference_failed"),
        ("duplicate-final", "codex_protocol_error"),
        ("duplicate-item", "codex_output_limit"),
        ("malformed", "codex_protocol_error"),
        ("duplicate-json", "codex_protocol_error"),
        ("oversize-line", "codex_output_limit"),
        ("wire-limit", "codex_output_limit"),
        ("eof", "codex_process_failed"),
    ],
)
def test_unsafe_invalid_and_incomplete_streams_never_return_partial(tmp_path, mode, code):
    port, processes, parent = prepared(tmp_path, mode=mode)
    with pytest.raises(CodexAppServerTransportError) as error:
        invoke(port)
    assert error.value.code == code
    assert str(error.value) == code
    assert len(processes.children) == 1  # No retry or replacement process.
    assert_clean(processes, parent)


def test_timeout_reaps_owned_child_and_private_runtime(tmp_path):
    port, processes, parent = prepared(tmp_path, mode="stall")
    with pytest.raises(CodexAppServerTransportError) as error:
        invoke(port, seconds=0.8)
    assert (error.value.code, error.value.status) == ("codex_timeout", "timed_out")
    assert len(processes.children) == 1
    assert_clean(processes, parent)


def test_cancel_after_owned_child_starts_reaps_it(tmp_path):
    port, processes, parent = prepared(tmp_path, mode="stall")
    cancel, done = threading.Event(), threading.Event()

    def cancel_when_started():
        while not done.wait(0.01):
            if any(path.exists() for path in processes.markers):
                cancel.set()
                return

    observer = threading.Thread(target=cancel_when_started)
    observer.start()
    try:
        with pytest.raises(CodexAppServerTransportError) as error:
            invoke(port, cancel=cancel)
        assert (error.value.code, error.value.status) == ("codex_cancelled", "cancelled")
    finally:
        done.set()
        observer.join(timeout=1)
    assert not observer.is_alive()
    assert len(processes.children) == 1 and processes.markers[0].is_file()
    assert_clean(processes, parent)


def test_sensitive_stderr_never_appears_in_error_or_repr(tmp_path):
    port, processes, parent = prepared(tmp_path, mode="sensitive-stderr")
    with pytest.raises(CodexAppServerTransportError) as error:
        invoke(port)
    assert error.value.code == "codex_inference_failed"
    assert "synthetic-stderr-secret" not in str(error.value) + repr(error.value) + repr(port)
    assert_clean(processes, parent)


@pytest.mark.parametrize(
    "changes",
    [
        {"model": "other-model"},
        {"max_output_chars": True},
        {"messages": [{"role": "assistant", "content": "Not current user context."}]},
        {"messages": [{"role": "user", "content": " "}]},
        {"messages": [{"role": "user", "content": "x" * 32_001}]},
    ],
)
def test_invalid_payload_rejected_without_launch(tmp_path, changes):
    port, processes, parent = prepared(tmp_path)
    with pytest.raises(CodexAppServerTransportError) as error:
        invoke(port, value=payload(**changes))
    assert error.value.code == "codex_invalid_request"
    assert not processes.children and not list(parent.iterdir())


@pytest.mark.parametrize(
    "field",
    [
        "modelProvider",
        "model",
        "cwd",
        "approvalPolicy",
        "approvalsReviewer",
        "instructionSources",
        "sandbox",
        "runtimeWorkspaceRoots",
        "activePermissionProfile",
    ],
)
def test_unsafe_thread_is_refused_before_turn_start(tmp_path, field):
    port, processes, parent = prepared(tmp_path, mode="admission:" + field)
    with pytest.raises(CodexAppServerTransportError) as error:
        invoke(port)
    assert error.value.code == "codex_unsafe_config"
    assert [row["method"] for row in logged(processes.logs[0])] == [
        "initialize",
        "initialized",
        "thread/start",
    ]
    assert_clean(processes, parent)


def test_retry_controls_cover_native_reconnect_and_proxy_recovery(tmp_path):
    port, processes, parent = prepared(tmp_path)
    invoke(port)
    args = processes.options[0][0]
    values = [args[index + 1] for index, item in enumerate(args[:-1]) if item == "-c"]
    for required in (
        "features.unbounded_connection_retries=false",
        "features.system_proxy_fallback=false",
        "features.respect_system_proxy=false",
        "model_providers.jarvis_plan.request_max_retries=0",
        "model_providers.jarvis_plan.stream_max_retries=0",
        "model_providers.jarvis_plan.supports_websockets=false",
    ):
        assert required in values
    assert_clean(processes, parent)
