"""Real local child pipes with synthetic CLI responses; never launch Claude Code."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from threading import Event

import pytest

from apps.jarvis_console import claude_bridge as bridge

_STATUS = {
    "loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty",
    "subscriptionType": "max", "loginExpiresAt": "2099-01-01T00:00:00Z",
    "email": "not-for-export@example.invalid",
}
_REPLY = {
    "type": "result", "subtype": "success", "is_error": False, "num_turns": 1,
    "stop_reason": "end_turn", "modelUsage": {"claude-sonnet-4-6": {}},
    "result": "texto", "usage": {"input_tokens": 12, "output_tokens": 5, "unknown": "private"},
    "session_id": "private", "total_cost_usd": 0.1,
}
_PROMPT = "texto privado: coração & --tools Bash"


@pytest.fixture
def request_args(monkeypatch, tmp_path):
    fake = tmp_path / "test.exe"
    monkeypatch.setattr(bridge, "discover", lambda: fake)
    monkeypatch.setattr(bridge, "_managed", lambda: False)
    monkeypatch.setattr(bridge.os, "environ", {
        "USERPROFILE": str(tmp_path), "SystemRoot": os.getenv("SystemRoot", "/"),
        "SECRET": "private", "HTTP_PROXY": "http://example.invalid",
    })
    return dict(
        executable=fake, prompt=_PROMPT, model="sonnet", timeout_seconds=10,
        cancellation=Event(), authorized=True, subscription_confirmed=True,
    )


@pytest.fixture
def cli(monkeypatch):
    calls = []
    responses = [json.dumps(_STATUS), json.dumps(_REPLY)]
    launch = subprocess.Popen

    def start(args, **kwargs):
        calls.append((args, kwargs))
        code = (
            "import sys; "
            "data = sys.stdin.buffer.read(); "
            f"assert data == {(_PROMPT.encode() if '-p' in args else b'')!r}; "
            f"print({responses.pop(0)!r})"
        )
        return launch([sys.executable, "-I", "-S", "-c", code], **kwargs)

    monkeypatch.setattr(bridge.subprocess, "Popen", start)
    return calls, responses


def test_only_the_pinned_binary_at_the_npm_location(tmp_path, monkeypatch):
    assert bridge._pinned_binary(Path(".")) is None
    assert bridge._pinned_binary(tmp_path) is None
    candidate = tmp_path / bridge._BINARY
    candidate.parent.mkdir(parents=True)
    candidate.write_bytes(b"fixture")
    assert bridge._pinned_binary(tmp_path) is None
    monkeypatch.setattr(bridge, "_SHA256", hashlib.sha256(b"fixture").hexdigest())
    assert bridge._pinned_binary(tmp_path) == candidate
    candidate.write_bytes(b"replacement")
    assert bridge._pinned_binary(tmp_path) is None


def test_probe_only_never_invokes_print_or_returns_account_fields(request_args, cli):
    calls, responses = cli
    assert bridge.run(**request_args, probe_only=True) == {"status": "subscription_verified"}
    assert len(calls) == len(responses) == 1
    assert calls[0][0][-2:] == ["auth", "status"] and "-p" not in calls[0][0]
    with pytest.raises(bridge.BridgeError):
        bridge.run(**request_args, probe_only=1)
    assert len(calls) == 1


def test_isolated_text_turn(request_args, cli):
    calls, _ = cli
    answer = bridge.run(**request_args)
    assert answer == {
        "text": "texto", "model": "claude-sonnet-4-6", "stop_reason": "end_turn",
        "usage": {
            "input_tokens": 12, "output_tokens": 5,
            "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
        },
    }
    assert len(calls) == 2
    assert calls[0][0][-2:] == ["auth", "status"]
    for args, options in calls:
        assert args[:4] == [str(request_args["executable"]), "--safe-mode", "--setting-sources", ""]
        assert options["shell"] is False
        assert options["stderr"] == subprocess.DEVNULL
        assert _PROMPT not in str(args)
        assert "SECRET" not in options["env"] and "HTTP_PROXY" not in options["env"]
        assert options["env"]["ENABLE_CLAUDEAI_MCP_SERVERS"] == "false"
        assert options["env"]["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] == "1"
        assert options["env"]["APPDATA"] == options["cwd"]
        assert not Path(options["cwd"]).exists()
    turn = calls[1][0]
    assert {"-p", "--strict-mcp-config", "--no-session-persistence"} <= set(turn)
    assert turn[turn.index("--tools") + 1] == ""
    assert turn[turn.index("--model") + 1] == "sonnet"


@pytest.mark.parametrize("changes,code", [
    ({"authorized": 1}, "claude_not_authorized"),
    ({"subscription_confirmed": "yes"}, "claude_subscription_unverified"),
    ({"executable": Path("claude.cmd")}, "claude_untrusted_executable"),
    ({"model": "--tools Bash"}, "claude_invalid_request"),
    ({"prompt": ""}, "claude_invalid_request"),
    ({"timeout_seconds": float("nan")}, "claude_invalid_request"),
])
def test_invalid_request_launches_nothing(request_args, cli, changes, code):
    with pytest.raises(bridge.BridgeError) as exc:
        bridge.run(**(request_args | changes))
    assert exc.value.code == code
    assert not cli[0]


def test_requires_separate_confirmation(request_args, cli):
    request_args.pop("subscription_confirmed")
    with pytest.raises(bridge.BridgeError, match="claude_subscription_unverified"):
        bridge.run(**request_args)
    assert not cli[0]


@pytest.mark.parametrize("key", [
    "ANTHROPIC_API_KEY", "anthropic_base_url", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR",
])
def test_refuses_ambiguous_environment(request_args, cli, monkeypatch, key):
    monkeypatch.setenv(key, "not-for-export")
    with pytest.raises(bridge.BridgeError, match="claude_unsafe_environment"):
        bridge.run(**request_args)
    assert not cli[0]


def test_no_managed_hooks(request_args, cli, monkeypatch):
    monkeypatch.setattr(bridge, "_managed", lambda: True)
    with pytest.raises(bridge.BridgeError, match="claude_unsafe_environment"):
        bridge.run(**request_args)
    assert not cli[0]


@pytest.mark.parametrize("change", [
    {"authMethod": "api_key"}, {"loggedIn": False}, {"apiProvider": "bedrock"},
    {"subscriptionType": "team"}, {"apiKeySource": "/login managed key"},
    {"extraUsageEnabled": True}, {"loginExpiresAt": None},
    {"loginExpiresAt": "2020-01-01T00:00:00Z"},
])
def test_status_must_confirm_personal_session_before_prompt(request_args, cli, change):
    calls, responses = cli
    responses[0] = json.dumps(_STATUS | change)
    with pytest.raises(bridge.BridgeError, match="claude_subscription_unverified"):
        bridge.run(**request_args)
    assert len(calls) == 1 and "-p" not in calls[0][0]


@pytest.mark.parametrize("reply", [
    "private", '{"result":"private","result":"public"}', json.dumps(_REPLY | {"num_turns": 2}),
    json.dumps(_REPLY | {"is_error": True}), json.dumps(_REPLY | {"stop_reason": "tool_use"}),
])
def test_no_retry_no_raw_output(request_args, cli, reply):
    calls, responses = cli
    responses[1] = reply
    with pytest.raises(bridge.BridgeError) as exc:
        bridge.run(**request_args)
    assert exc.value.code == str(exc.value) == "claude_invalid_response"
    assert len(calls) == 2


@pytest.mark.parametrize("cancel", [True, False])
def test_interrupt_hung_cli_and_reap_child(request_args, monkeypatch, cancel):
    children = []
    launch = subprocess.Popen

    def stalled(args, **kwargs):
        child = launch([sys.executable, "-I", "-S", "-c", "import time; time.sleep(15)"], **kwargs)
        children.append(child)
        if cancel:
            request_args["cancellation"].set()
        return child

    monkeypatch.setattr(bridge.subprocess, "Popen", stalled)
    request_args["timeout_seconds"] = 0.5
    expected = "claude_cancelled" if cancel else "claude_timeout"
    with pytest.raises(bridge.BridgeError, match=expected):
        bridge.run(**request_args)
    assert len(children) == 1 and children[0].poll() is not None
