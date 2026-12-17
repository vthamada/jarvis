"""Local, operator-only experiment with the unmodified Windows Claude Code CLI.

Never sign in here. The operator must attest, per call, to an unmanaged personal
profile with no saved Console credentials, no other active login, and usage credits
off. The CLI's auth status cannot attest to those billing settings. No session is
saved; the CLI still owns its private operational state and credential refresh.
"""

import hashlib
import json
import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

# npm @anthropic-ai/claude-code 2.1.332, Authenticode verified: Anthropic, PBC.
# A CLI upgrade needs a new review of isolation, billing and JSON contracts.
_BINARY = "npm/node_modules/@anthropic-ai/claude-code/bin/claude.exe"
_SHA256 = "e6652f9170a07df45f1db3e0520f1df0f7b385181ff74f70f49398a67b5fd320"
_MODEL = re.compile(r"(?:claude-)?(?:opus|sonnet|haiku)(?:-\d{1,8}){0,3}")
_LIMIT = 1 << 20
_UNVERIFIED = "claude_subscription_unverified"
_INVALID = "claude_invalid_response"


class BridgeError(RuntimeError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def discover() -> Path | None:
    """Never resolve a shell shim, a repository executable or a PATH entry."""
    if os.name != "nt":
        return None
    return _pinned_binary(Path(os.getenv("APPDATA", "")))


def _pinned_binary(root: Path) -> Path | None:
    if not root.is_absolute() or root.drive.startswith("\\\\"):
        return None
    candidate = root / _BINARY
    try:
        if candidate.resolve(strict=True) != candidate or not candidate.is_file():
            return None
        with candidate.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() == _SHA256:
                return candidate
    except (OSError, RuntimeError, ValueError):
        return None
    return None


def _managed() -> bool:
    # Safe mode still runs managed hooks. Decline managed machines entirely.
    import winreg

    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(root, r"SOFTWARE\Policies\ClaudeCode"):
                return True
        except FileNotFoundError:
            pass
    for path in (
        Path(r"C:\Program Files\ClaudeCode"),
        Path(os.environ["USERPROFILE"]) / ".claude" / "remote-settings.json",
    ):
        try:
            path.lstat()
            return True
        except FileNotFoundError:
            pass
    return False


def _environment(directory: str) -> dict[str, str]:
    if any(key.upper().startswith(("CLAUDE_", "ANTHROPIC_")) for key in os.environ):
        raise BridgeError("claude_unsafe_environment")
    if _managed():
        raise BridgeError("claude_unsafe_environment")
    # Keep the CLI's default Windows login, not ant's %APPDATA% profiles.
    return {
        "USERPROFILE": os.environ["USERPROFILE"],
        "SystemRoot": os.environ["SystemRoot"],
        "APPDATA": directory,
        "LOCALAPPDATA": directory,
        "TEMP": directory,
        "TMP": directory,
        "CLAUDE_CODE_SAFE_MODE": "1",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL": "1",
        "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
        "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
        "CLAUDE_CODE_SKIP_PROMPT_HISTORY": "1",
        "CLAUDE_CODE_MAX_RETRIES": "0",
        "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
        "DISABLE_LOGIN_COMMAND": "1",
        "DISABLE_EXTRA_USAGE_COMMAND": "1",
    }


def _unique(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def _invoke(
    args: list[str], data: bytes, directory: str, env: dict[str, str],
    deadline: float, cancellation: Event | None,
) -> dict:
    def check():
        if cancellation is not None and cancellation.is_set():
            raise BridgeError("claude_cancelled")
        if time.monotonic() >= deadline:
            raise BridgeError("claude_timeout")

    check()
    with subprocess.Popen(
        args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        cwd=directory, env=env, shell=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as child, ThreadPoolExecutor(max_workers=2) as pool:
        def send():
            with child.stdin:
                child.stdin.write(data)

        try:
            # Bound both output and time, including a blocked Windows pipe write.
            output = pool.submit(child.stdout.read, _LIMIT + 1)
            sent = pool.submit(send)
            while not output.done() or not sent.done() or child.poll() is None:
                check()
                if output.done() and len(output.result()) > _LIMIT:
                    raise BridgeError(_INVALID)
                wait([sent, output], timeout=0.05)
                if output.done() and sent.done() and child.poll() is None:
                    time.sleep(0.01)
            check()
            if child.returncode:
                raise BridgeError("claude_cli_failed" if data else _UNVERIFIED)
            sent.result()
            raw = output.result()
        finally:
            if child.poll() is None:
                child.kill()

    if len(raw) > _LIMIT:
        raise BridgeError(_INVALID)
    try:
        payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise BridgeError(_INVALID) from None
    if not isinstance(payload, dict):
        raise BridgeError(_INVALID)
    return payload


def _verify(status: dict, timeout: float) -> None:
    if (
        status.get("loggedIn") is not True or status.get("authMethod") != "claude.ai"
        or status.get("apiProvider") != "firstParty"
        or status.get("subscriptionType") not in ("pro", "max", "ultra")
        or status.get("apiKeySource") not in (None, "none")
        or status.get("extraUsageEnabled", False) is not False
    ):
        raise BridgeError(_UNVERIFIED)
    try:
        expires = datetime.fromisoformat(status["loginExpiresAt"])
        # Last expected end is up to three days after the earliest end.
        if expires.tzinfo is None or expires.timestamp() <= time.time() + timeout + 3 * 86400:
            raise BridgeError(_UNVERIFIED)
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        raise BridgeError(_UNVERIFIED) from None


def _result(reply: dict) -> dict:
    models = reply.get("modelUsage")
    usage = reply.get("usage")
    text = reply.get("result")
    if (
        reply.get("type") != "result" or reply.get("subtype") != "success"
        or reply.get("is_error") is not False or reply.get("stop_reason") != "end_turn"
        or reply.get("permission_denials") or reply.get("num_turns") != 1
        or not isinstance(models, dict) or len(models) != 1
        or not _MODEL.fullmatch(next(iter(models)))
        or not isinstance(text, str) or not text.strip()
        or not isinstance(usage, dict)
    ):
        raise BridgeError(_INVALID)
    counts = {}
    for name in (
        "input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens",
    ):
        count = usage.get(name, 0)
        if type(count) is not int or not 0 <= count < 2**63:
            raise BridgeError(_INVALID)
        counts[name] = count
    return {
        "text": text, "model": next(iter(models)), "stop_reason": "end_turn", "usage": counts,
    }


def run(
    *, executable: Path, prompt: str, model: str | None, timeout_seconds: float,
    cancellation: Event | None, authorized: bool, subscription_confirmed: bool = False,
    probe_only: bool = False,
) -> dict:
    """Read status only or run a single text turn. Requires fresh operator consent."""
    if authorized is not True:
        raise BridgeError("claude_not_authorized")
    if subscription_confirmed is not True:
        raise BridgeError(_UNVERIFIED)
    if (
        type(probe_only) is not bool
        or type(prompt) is not str or not prompt.strip() or len(prompt) > _LIMIT
        or (model is not None and (type(model) is not str or not _MODEL.fullmatch(model)))
        or type(timeout_seconds) not in (int, float) or not 0 < timeout_seconds <= 3600
    ):
        raise BridgeError("claude_invalid_request")
    deadline = time.monotonic() + timeout_seconds
    if cancellation is not None and cancellation.is_set():
        raise BridgeError("claude_cancelled")
    pinned = discover()
    if pinned is None or pinned != executable:
        raise BridgeError("claude_untrusted_executable")
    # --bare would silently exclude subscription authentication.
    base = [str(pinned), "--safe-mode", "--setting-sources", ""]
    flags = [
        "-p", "--output-format", "json", "--max-turns", "1", "--tools", "",
        "--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands",
        "--permission-mode", "dontAsk",
    ]
    if model is not None:
        flags.extend(("--model", model))
    try:
        data = prompt.encode("utf-8")
        if len(data) > _LIMIT:
            raise BridgeError("claude_invalid_request")
        with TemporaryDirectory(prefix="jarvis-claude-") as directory:
            env = _environment(directory)
            context = (directory, env, deadline, cancellation)
            _verify(_invoke(base + ["auth", "status"], b"", *context), timeout_seconds)
            if probe_only:
                return {"status": "subscription_verified"}
            return _result(_invoke(base + flags, data, *context))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        raise BridgeError("claude_cli_failed") from None
