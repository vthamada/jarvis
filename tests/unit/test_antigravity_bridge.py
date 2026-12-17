"""Exercise real ACP pipes with a synthetic Python peer, never a live agy or profile."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from threading import Event

import pytest

from apps.jarvis_console import antigravity_bridge as bridge

_PEER = """
import json, os, sys

def receive(method):
    msg = json.loads(sys.stdin.buffer.readline())
    assert msg["method"] == method
    return msg

def send(**fields):
    print(json.dumps(dict(jsonrpc="2.0", **fields)), flush=True)

request = receive("initialize")
assert not request["params"]["clientCapabilities"]
send(id=request["id"], result={"protocolVersion": 1})
session = receive("session/new")
assert session["params"]["mcpServers"] == []
assert os.path.samefile(session["params"]["cwd"], os.getcwd())
if sys.argv[1] == "auth_required":
    send(id=session["id"], error={"code": -32000, "message": "PRIVATE"})
else:
    mode = "auto" if sys.argv[1] == "action_denied" else "default"
    send(id=session["id"], result={
        "sessionId": "one", "models": {"currentModelId": "model-a"},
        "modes": {"currentModeId": mode},
    })
    request = receive("session/prompt")
    assert request["params"]["prompt"] == [{"type": "text", "text": "texto único"}]
    send(method="session/update", params={"sessionId": "one", "update": {
        "sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": "ok"},
    }})
    send(id=request["id"], result={"stopReason": "end_turn", "usage": {"outputTokens": 2}})
"""


@pytest.fixture
def candidate(tmp_path, monkeypatch):
    monkeypatch.setattr(bridge, "_WINDOWS", True)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("SystemRoot", os.environ.get("SystemRoot", str(tmp_path)))
    monkeypatch.setenv("GEMINI_API_KEY", "PRIVATE")
    monkeypatch.setenv("AGY_ADC_AUTH", "true")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", "PRIVATE")
    binary = tmp_path / "agy" / "bin" / "agy.exe"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"fixture")
    monkeypatch.setattr(bridge, "CLI_SHA256", hashlib.sha256(b"fixture").hexdigest())
    return binary


def invoke(candidate, **changes):
    options = {
        "executable": candidate,
        "prompt": "texto único",
        "model": "model-a",
        "timeout_seconds": 10.0,
        "cancellation": None,
        "authorized": True,
        "subscription_confirmed": True,
        **changes,
    }
    return bridge.run(**options)


@pytest.mark.parametrize("scenario", ["normal", "auth_required", "action_denied"])
def test_one_turn_isolated_profile(candidate, monkeypatch, scenario):
    popen = subprocess.Popen
    calls = []

    def launch(args, **opts):
        cwd = Path(opts["cwd"])
        root = cwd.parent
        assert args == [
            str(candidate), "acp", "--sandbox", "--disable-telemetry",
            "--include-default-customizations=false", "--log-file", str(root / "acp.log"),
        ]
        assert not opts["shell"] and opts["close_fds"]
        assert opts["stderr"] == subprocess.PIPE
        assert not list(cwd.iterdir())
        env = opts["env"]
        assert set(env) == {
            "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "SystemRoot",
        }
        for key in env.keys() - {"SystemRoot"}:
            assert Path(env[key]).parent == root and Path(env[key]) != cwd
        assert env["HOME"] == env["USERPROFILE"]
        settings = Path(env["HOME"]) / ".gemini" / "antigravity-cli" / "settings.json"
        policy = json.loads(settings.read_text(encoding="utf-8"))
        assert policy["permissions"] == {"deny": [
            "command(*)", "read_file(*)", "write_file(*)",
            "read_url(*)", "execute_url(*)", "mcp(*)",
        ]}
        assert policy["toolPermission"] == "strict"
        assert policy["agentMode"] == ""
        assert policy["enableTerminalSandbox"]
        assert not policy["useG1Credits"] and not policy["allowNonWorkspaceAccess"]
        child = popen([sys.executable, "-I", "-S", "-u", "-c", _PEER, scenario], **opts)
        calls.append((child, root))
        return child

    monkeypatch.setattr(subprocess, "Popen", launch)
    if scenario == "normal":
        assert invoke(candidate) == {
            "text": "ok", "model": "model-a", "stop_reason": "end_turn",
            "usage": {"outputTokens": 2},
        }
    else:
        with pytest.raises(bridge.BridgeError) as exc:
            invoke(candidate)
        assert str(exc.value) == exc.value.code == scenario
    [(child, root)] = calls
    assert child.poll() is not None and child.stdin.closed and child.stdout.closed
    assert child.stderr.closed
    assert not root.exists()


def test_guardrails_before_launch(candidate, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected provider execution")

    monkeypatch.setattr(subprocess, "Popen", forbidden)
    cancellation = Event()
    cancellation.set()
    assert bridge.discover() == candidate
    for changes, expected in [
        ({"authorized": 1}, "authorization_required"),
        ({"subscription_confirmed": False}, "subscription_required"),
        ({"subscription_confirmed": "yes"}, "subscription_required"),
        ({"timeout_seconds": float("nan")}, "invalid_request"),
        ({"prompt": " /login"}, "invalid_request"),
        ({"prompt": " "}, "invalid_request"),
        ({"cancellation": cancellation}, "cancelled"),
        ({"executable": Path("agy.exe")}, "executable_unavailable"),
    ]:
        with pytest.raises(bridge.BridgeError) as exc:
            invoke(candidate, **changes)
        assert exc.value.code == expected
    candidate.write_bytes(b"unknown version")
    with pytest.raises(bridge.BridgeError, match="^unreviewed_build$"):
        invoke(candidate)
    monkeypatch.delenv("LOCALAPPDATA")
    assert bridge.discover() is None


def test_launch_failure_sanitized(candidate, monkeypatch):
    roots = []

    def launch(*args, **opts):
        roots.append(Path(opts["cwd"]).parent)
        raise OSError("PRIVATE")

    monkeypatch.setattr(subprocess, "Popen", launch)
    with pytest.raises(bridge.BridgeError, match="^launch_failed$"):
        invoke(candidate)
    assert len(roots) == 1 and not roots[0].exists()
