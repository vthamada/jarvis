"""One ephemeral, operator-pinned Docker guest for the synthetic browser pilot.

The host, not the model or the guest, supplies the reviewed image ID. No CLI,
URLs, scripts or mounts are accepted. Failure to reconcile is never success.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

_LABEL = "io.jarvis.browser.owner"
_HEX = re.compile("[0-9a-f]{64}")
_LIMIT = 4096
_ORDERS = ("P-101", "P-202", "P-303")
_IMAGE = '{{.Id}}|{{.Os}}|{{json (index .Config "Volumes")}}'
_OWNER = '{{.Id}}|{{.Name}}|{{.Image}}|{{index .Config.Labels "' + _LABEL + '"}}'


class BrowserError(RuntimeError):
    """Only stable codes, no Docker diagnostics or guest text."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _client(config):
    if sys.platform == "win32":
        path = Path(r"C:\Program Files\Docker\Docker\resources\bin\docker.exe")
        host = "npipe:////./pipe/dockerDesktopLinuxEngine"
    elif sys.platform == "linux":
        path = Path("/usr/bin/docker")
        host = "unix:///var/run/docker.sock"
    else:
        raise BrowserError("docker_unavailable")
    if not path.is_file():
        raise BrowserError("docker_unavailable")
    return [str(path), "--config", config, "--host", host]


def _check(deadline, cancelled):
    if cancelled is not None:
        try:
            value = cancelled()
        except (Exception, KeyboardInterrupt):
            raise BrowserError("cancelled") from None
        if value is not False:
            raise BrowserError("cancelled")
    if time.monotonic() >= deadline:
        raise BrowserError("timeout")


def _invoke(client, args, deadline, cancelled=None, data=None):
    """Bound pipes in memory; reserve cleanup separately from the work deadline."""
    _check(deadline, cancelled)
    env = {k: v for k, v in os.environ.items()
           if k.upper() in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG"}}
    try:
        child = subprocess.Popen(
            client + args, shell=False, env=env, close_fds=True, bufsize=0,
            stdin=subprocess.PIPE if data else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError:
        raise BrowserError("docker_unavailable") from None
    out = bytearray()
    broken = threading.Event()

    def read():
        try:
            while len(out) <= _LIMIT:
                chunk = child.stdout.read(min(_LIMIT + 1 - len(out), 1024))
                if not chunk:
                    return
                out.extend(chunk)
        except (ValueError, OSError):
            broken.set()

    reader = threading.Thread(target=read, daemon=True)
    try:
        reader.start()
        if data:
            _check(deadline, cancelled)
            with child.stdin as stream:
                if stream.write(data) != len(data):
                    raise BrowserError("guest_failed")
        while True:
            _check(deadline, cancelled)
            if not reader.is_alive():
                if len(out) > _LIMIT:
                    raise BrowserError("output_limit")
                if broken.is_set():
                    raise BrowserError("broker_failed")
                if child.poll() is not None:
                    break
            time.sleep(0.02)
        if child.returncode != 0:
            raise BrowserError("guest_failed" if data else "docker_unavailable")
        return bytes(out).decode("utf-8").strip()
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=1)
        if child.stdin is not None:
            child.stdin.close()
        if reader.ident is not None:
            reader.join(timeout=1)
        child.stdout.close()
        if reader.is_alive():
            raise BrowserError("cleanup_unconfirmed")


def _reconcile(client, name, owner, image_id):
    # No launch retry. Docker --rm normally leaves nothing. A cancelled CLI
    # may leave a guest behind: verify identity and remove only by immutable ID.
    deadline = time.monotonic() + 10
    lookup = ["container", "ls", "--all", "--no-trunc", "--filter",
              f"name=^/{name}$", "--format", "{{.ID}}"]
    try:
        cid = _invoke(client, lookup, deadline)
        if not cid:
            return
        if not _HEX.fullmatch(cid):
            raise ValueError
        record = _invoke(client, ["container", "inspect", "--format", _OWNER, cid], deadline)
        if record != f"{cid}|/{name}|{image_id}|{owner}":
            raise ValueError
        _invoke(client, ["container", "rm", "--force", cid], deadline)
        if _invoke(client, lookup, deadline):
            raise ValueError
    except (Exception, KeyboardInterrupt):
        raise BrowserError("cleanup_unconfirmed") from None


def _unique(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError
    return value


def _parse(text, request):
    try:
        reply = json.loads(text, object_pairs_hook=_unique)
        if type(reply) is dict and set(reply) == {"catalog", "order_id", "status", "quote"}:
            quote = reply["quote"]
            valid = ((reply["status"] == "missing" and quote is None)
                     or (reply["status"] == "found" and type(quote) is str
                         and 0 < len(quote) <= 120 and quote.isprintable()))
            if valid and all(reply[k] == v for k, v in request.items()):
                return reply
    except (ValueError, RecursionError):
        pass
    raise BrowserError("invalid_result")


def run_browser(request, *, image_id, timeout_seconds, cancelled):
    """Called once per authorized claim. Result still needs the Core's source check."""
    if type(request) is not dict:
        raise BrowserError("invalid_request")
    request = request.copy()
    if (set(request) != {"catalog", "order_id"}
            or any(type(v) is not str for v in request.values())
            or request["catalog"] != "orders-v1" or request["order_id"] not in _ORDERS):
        raise BrowserError("invalid_request")
    if (type(image_id) is not str or not re.fullmatch("sha256:[0-9a-f]{64}", image_id)
            or type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 120
            or not callable(cancelled)):
        raise BrowserError("invalid_options")
    deadline = time.monotonic() + timeout_seconds
    _check(deadline, cancelled)
    name = "jarvis-browser-" + secrets.token_hex(16)
    owner = secrets.token_hex(32)
    args = [
        "run", "--rm", "-i", "--pull", "never", "--name", name, "--label", f"{_LABEL}={owner}",
        "--network", "none", "--read-only", "--user", "10001:10001",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--memory", "768m", "--memory-swap", "768m", "--cpus", "1", "--pids-limit", "128",
        "--shm-size", "128m", "--tmpfs", "/tmp:rw,nosuid,nodev,size=128m,mode=1777",
        "--log-driver", "none", "--init", image_id,
    ]
    data = (json.dumps(request, separators=(",", ":")) + "\n").encode("ascii")
    try:
        # Empty config prevents inheritance of registries, proxy settings or contexts.
        with tempfile.TemporaryDirectory(prefix="jarvis-browser-") as config:
            client = _client(config)
            record = _invoke(client, ["image", "inspect", "--format", _IMAGE, image_id],
                             deadline, cancelled)
            if record not in (image_id + "|linux|null", image_id + "|linux|{}"):
                raise BrowserError("image_unverified")
            _check(deadline, cancelled)
            try:
                text = _invoke(client, args, deadline, cancelled, data)
            finally:
                _reconcile(client, name, owner, image_id)
            _check(deadline, cancelled)
            return _parse(text, request)
    except BrowserError:
        raise
    except KeyboardInterrupt:
        raise BrowserError("cancelled") from None
    except Exception:
        raise BrowserError("broker_failed") from None
