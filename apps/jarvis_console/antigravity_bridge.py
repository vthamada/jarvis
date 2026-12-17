"""Opt-in, one-turn Antigravity ACP launcher for the local Windows operator.

Only agy may reuse a cached OS sign-in. Never import credentials or fall back
to the real profile. Subscription and excess-spend settings are operator
attestations, not claims verified by ACP. This is not an OS sandbox for agy.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
import tempfile
import time
from pathlib import Path
from threading import Event

from apps.jarvis_console.acp_client import AcpError, run_acp

# Google LLC signed Windows agy 1.5.30. Recheck ACP flags and policy on upgrade.
CLI_SHA256 = "5e7a6620d8b46f020381b7e0b39b40eb962714e6c41f603dbb3311085c8efd66"
_WINDOWS = os.name == "nt"


class BridgeError(RuntimeError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def discover() -> Path | None:
    """Installation hint only. Never search PATH or launch a provider on discovery."""
    base = Path(os.environ.get("LOCALAPPDATA", ""))
    if not _WINDOWS or not base.is_absolute() or base.drive.startswith("\\"):
        return None
    candidate = base / "agy" / "bin" / "agy.exe"
    try:
        if candidate.resolve(strict=True) == candidate and candidate.is_file():
            return candidate
    except (OSError, RuntimeError):
        return None
    return None


def _prepare(root: Path) -> dict[str, str]:
    # CLI permission rules also apply to ACP. A sandbox alone is insufficient:
    # commands can run inside it without a permission request, or it may be absent.
    # https://antigravity.google/docs/permissions/
    # https://antigravity.google/docs/cli/reference/
    profile = root / "profile"
    settings = profile / ".gemini" / "antigravity-cli" / "settings.json"
    settings.parent.mkdir(parents=True)
    policy = {
        "agentMode": "",
        "toolPermission": "strict",
        "allowNonWorkspaceAccess": False,
        "enableTerminalSandbox": True,
        "historySize": 0,
        "useG1Credits": False,
        "permissions": {
            "deny": [
                "command(*)", "read_file(*)", "write_file(*)",
                "read_url(*)", "execute_url(*)", "mcp(*)",
            ],
        },
    }
    settings.write_text(json.dumps(policy), encoding="utf-8")
    env = {"HOME": str(profile), "USERPROFILE": str(profile)}
    for name in ("APPDATA", "LOCALAPPDATA", "TEMP"):
        path = root / name
        path.mkdir()
        env[name] = str(path)
    env["TMP"] = env["TEMP"]
    if _WINDOWS:
        env["SystemRoot"] = os.environ["SystemRoot"]
    return env


def run(
    *,
    executable: Path,
    prompt: str,
    model: str | None,
    timeout_seconds: float,
    cancellation: Event | None,
    authorized: bool,
    subscription_confirmed: bool = False,
    probe_only: bool = False,
) -> dict:
    if authorized is not True:
        raise BridgeError("authorization_required")
    if subscription_confirmed is not True:
        raise BridgeError("subscription_required")
    if cancellation is not None and cancellation.is_set():
        raise BridgeError("cancelled")
    if (
        type(probe_only) is not bool
        or not isinstance(prompt, str)
        or not prompt.strip()
        or prompt.lstrip().startswith("/")
        or not math.isfinite(timeout_seconds)
        or timeout_seconds <= 0
    ):
        raise BridgeError("invalid_request")
    deadline = time.monotonic() + timeout_seconds
    candidate = discover()
    if candidate is None or candidate != executable:
        raise BridgeError("executable_unavailable")
    try:
        with candidate.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != CLI_SHA256:
                raise BridgeError("unreviewed_build")
    except OSError:
        raise BridgeError("executable_unavailable") from None

    try:
        with tempfile.TemporaryDirectory(prefix="jarvis-agy-") as temporary:
            root = Path(temporary).resolve(strict=True)
            cwd = root / "workspace"
            cwd.mkdir()
            env = _prepare(root)
            if cancellation is not None and cancellation.is_set():
                raise BridgeError("cancelled")
            if deadline <= time.monotonic():
                raise BridgeError("timeout")
            try:
                process = subprocess.Popen(
                    [
                        str(candidate), "acp", "--sandbox", "--disable-telemetry",
                        "--include-default-customizations=false",
                        "--log-file", str(root / "acp.log"),
                    ],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    cwd=str(cwd),
                    env=env,
                    shell=False,
                    close_fds=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except OSError:
                raise BridgeError("launch_failed") from None
            # run_acp owns the process and pipes, including on authentication failure.
            return run_acp(
                process=process,
                prompt=None if probe_only else prompt,
                split_level=True,
                cwd=str(cwd),
                model=model,
                timeout_seconds=max(0.0, deadline - time.monotonic()),
                cancellation=cancellation,
            )
    except AcpError as exc:
        raise BridgeError(exc.code) from None
    except (OSError, KeyError):
        raise BridgeError("isolation_unavailable") from None
