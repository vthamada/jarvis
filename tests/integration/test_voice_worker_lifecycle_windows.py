"""Real Windows base/venv process handles and synthetic exclusive capture, no ML SDK."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from apps.jarvis_voice_lab import worker_lifecycle as lifecycle
from apps.jarvis_voice_lab.lab import _stop, worker_environment

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows process handle integration")

CHILD = r'''
import ctypes
import importlib.util
import json
import os
import sys
import time
from ctypes import wintypes
from pathlib import Path

def mark_stage(stage):
    (Path.cwd() / "worker-stage.tmp").write_text(stage, encoding="ascii")

mark_stage("lifecycle_import_started")
spec = importlib.util.spec_from_file_location("private_lifecycle", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
mark_stage("lifecycle_import_completed")
request = json.loads(sys.stdin.buffer.read(16384))
mark_stage("stdin_received")
module.acknowledge_worker(request)
mark_stage("handshake_acknowledged")
# A synthetic file, never a physical microphone, reference voice, provider, or SDK.
kernel = ctypes.WinDLL("kernel32", use_last_error=True)
kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                              wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
kernel.CreateFileW.restype = wintypes.HANDLE
kernel.CloseHandle.argtypes = [wintypes.HANDLE]
kernel.CloseHandle.restype = wintypes.BOOL
mark_stage("capture_open_started")
handle = kernel.CreateFileW(str(Path.cwd() / "capture-synthetic.wav"),
                            0xC0000000, 0, None, 1, 0x80, None)
if not handle or handle == ctypes.c_void_p(-1).value:
    raise SystemExit(2)
try:
    mark_stage("capture_opened")
    (Path.cwd() / "capture-ready.tmp").write_bytes(b"ready")
    mark_stage("capture_ready")
    if sys.argv[2] == "linger":
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            time.sleep(min(0.01, max(0, deadline - time.monotonic())))
finally:
    kernel.CloseHandle(handle)
mark_stage("capture_closed")
print(json.dumps({"status": "completed"}))
mark_stage("completed")
'''


def _worker_diagnostics(directory, process, elapsed_seconds):
    """Bounded synthetic diagnostics; never read the private READY/ACK payloads."""
    def read(name, limit):
        try:
            with (directory / name).open("rb") as source:
                return source.read(limit)
        except OSError:
            return b""

    def present(name):
        try:
            return (directory / name).is_file()
        except OSError:
            return False

    stages = {
        "lifecycle_import_started", "lifecycle_import_completed", "stdin_received",
        "handshake_acknowledged", "capture_open_started", "capture_opened",
        "capture_ready", "capture_closed", "completed",
    }
    stage = read("worker-stage.tmp", 64).decode("ascii", errors="replace")
    stderr = read("worker-stderr.tmp", 4096).decode("utf-8", errors="replace")
    # Synthetic tracebacks should not contain bindings; redact their spellings
    # defensively rather than expose a nonce/run identifier in assertion output.
    stderr = re.sub(r"\b[a-fA-F0-9]{32,64}\b", "<redacted_id>", stderr)
    try:
        returncode = process.poll() if process is not None else None
    except OSError:
        returncode = "unavailable"
    return json.dumps({
        "returncode": returncode, "elapsed_seconds": round(elapsed_seconds, 3),
        "stage": stage if stage in stages else "unavailable",
        "ready": present(lifecycle.READY), "ack": present(lifecycle.ACK),
        "capture_ready": present("capture-ready.tmp"), "stderr_excerpt": stderr,
    }, ensure_ascii=True, sort_keys=True)


@pytest.mark.parametrize("python_source", ["active", "base"])
@pytest.mark.parametrize("mode", ["normal", "linger"])
def test_real_worker_exit_precedes_synthetic_capture_cleanup(tmp_path, python_source, mode):
    executable = Path(sys.executable if python_source == "active" else sys._base_executable)
    script = tmp_path / "synthetic_worker.py"
    script.write_text(CHILD, encoding="utf-8")
    for name in ("home", "tmp", "cache"):
        (tmp_path / name).mkdir()
    binding = lifecycle.new_binding("a" * 32)
    request = dict(run_id="a" * 32, output_directory=str(tmp_path), worker_lifecycle=binding)
    payload = json.dumps(request).encode("ascii")
    helper = Path(lifecycle.__file__).absolute()
    process, owner, first = None, None, True
    status_path = tmp_path / "worker-status.tmp"
    started = time.monotonic()
    with status_path.open("xb") as status, (tmp_path / "worker-stderr.tmp").open("xb") as stderr:
        try:
            process = subprocess.Popen(
                [str(executable), "-I", str(script), str(helper), mode],
                cwd=tmp_path, stdin=subprocess.PIPE, stdout=status, stderr=stderr,
                env=worker_environment(executable, tmp_path),
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            owner = lifecycle.OwnedWorkerSupervisor(
                process=process, directory=tmp_path, binding=binding,
                expected_image=lifecycle.expected_worker_image(executable),
            )
            deadline = time.monotonic() + 7
            while time.monotonic() < deadline:
                owner.poll_handshake()
                if (tmp_path / "capture-ready.tmp").exists():
                    break
                try:
                    process.communicate(input=payload if first else None, timeout=0.02)
                    first = False
                    if mode == "normal":
                        break
                except subprocess.TimeoutExpired:
                    first = False
            assert owner.handle is not None, "worker did not complete the private handshake"
            assert (tmp_path / "capture-ready.tmp").exists()
            if mode == "linger":
                # The launcher is not evidence of the worker's exit. Keep the real
                # attested handle while exercising the legacy Popen stop topology.
                _stop(process)
                owner.confirm_exit(terminate=True)
            else:
                process.communicate(input=payload if first else None, timeout=3)
                owner.confirm_exit()
            assert owner.exit_confirmed
            assert owner.api.exited(owner.handle)
            # One attempt only, after the kernel has signalled the owned worker.
            (tmp_path / "capture-synthetic.wav").unlink()
        except BaseException as error:
            error.add_note("synthetic_worker_diagnostics=" + _worker_diagnostics(
                tmp_path, process, time.monotonic() - started,
            ))
            raise
        finally:
            if owner is not None:
                if owner.handle is not None and not owner.exit_confirmed:
                    owner.confirm_exit(terminate=True)
                owner.close()
            if process is not None:
                _stop(process)
    if mode == "normal":
        assert json.loads(status_path.read_bytes()) == {"status": "completed"}
    assert not (tmp_path / "capture-synthetic.wav").exists()


def test_synthetic_worker_diagnostics_missing_files(tmp_path):
    value = json.loads(_worker_diagnostics(tmp_path, None, 1.25))
    assert value == {
        "returncode": None, "elapsed_seconds": 1.25, "stage": "unavailable",
        "ready": False, "ack": False, "capture_ready": False, "stderr_excerpt": "",
    }


def test_synthetic_worker_diagnostics_bounds_stderr_and_ignores_identity_content(tmp_path):
    (tmp_path / "worker-stderr.tmp").write_bytes(b"x" * 4096 + b"must-not-be-read")
    (tmp_path / "worker-stage.tmp").write_bytes(b"handshake_acknowledged")
    (tmp_path / lifecycle.READY).write_bytes(b"private binding is never read")
    (tmp_path / lifecycle.ACK).write_bytes(b"private binding is never read")
    (tmp_path / "capture-ready.tmp").write_bytes(b"ready")

    class Process:
        def poll(self):
            return 17

    value = json.loads(_worker_diagnostics(tmp_path, Process(), 2.125))
    assert value["returncode"] == 17
    assert value["stage"] == "handshake_acknowledged"
    assert value["ready"] is value["ack"] is value["capture_ready"] is True
    assert value["stderr_excerpt"] == "x" * 4096


def test_synthetic_worker_diagnostics_redacts_bindings_and_refuses_unknown_stage(tmp_path):
    binding = "ab" * 32
    (tmp_path / "worker-stderr.tmp").write_bytes(
        ("ValueError: " + binding + "\n").encode("ascii") + b"\xff"
    )
    (tmp_path / "worker-stage.tmp").write_bytes(b"unknown-stage-with-private-data")
    value = json.loads(_worker_diagnostics(tmp_path, None, 0))
    assert binding not in value["stderr_excerpt"]
    assert "ValueError: <redacted_id>" in value["stderr_excerpt"]
    assert value["stage"] == "unavailable"
