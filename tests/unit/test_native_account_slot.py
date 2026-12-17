"""Explicit agent account status/login with a synthetic pipe peer and no actual browser."""

import hashlib
import json
from pathlib import Path

import inference_service.codex_native_app_server_transport as native
import pytest
from test_codex_native_session import ACCOUNT_ID, OwnedProcesses, logged
from test_native_agent_slot import slots as slots
from test_native_setup import _REAL_SESSION, ENROLL
from test_native_setup import lab as lab

from apps.jarvis_console import native_account, native_setup


@pytest.fixture
def agent_account(slots, monkeypatch, capsys):
    root, _, secondary, _ = slots
    agent = root / "agent"
    assert native_setup.main(["prepare", *secondary]) == 0
    marker = json.loads((agent / "codex-native" / native._MARKER).read_bytes())
    bound = hashlib.sha256(json.dumps(
        [marker["profile_id"], "account_id_descriptor", ACCOUNT_ID],
    ).encode()).hexdigest()
    monkeypatch.setattr(native_setup, "_verified_account", lambda *_a, **_kw: bound)
    assert native_setup.main(["connect", *secondary]) == 0
    assert native_setup.main(["enroll", *secondary, *ENROLL]) == 0
    capsys.readouterr()
    path = agent / "conversation-v2.json"
    peer = OwnedProcesses(root, "normal")
    opened = []
    monkeypatch.setattr(native, "NativeSession",
                        lambda *a, **kw: _REAL_SESSION(*a, **kw, process_factory=peer))
    monkeypatch.setattr(native_account.webbrowser, "open",
                        lambda url, **kw: not opened.append(url))
    original = Path.open

    def no_credentials(file, *args, **kwargs):
        if file.name.casefold() == "auth.json":
            pytest.fail("native account probe must not inspect credentials")
        return original(file, *args, **kwargs)

    monkeypatch.setattr(Path, "open", no_credentials)
    return path, peer, opened


@pytest.mark.parametrize(("action", "mode", "wrong", "status", "expected", "login"), [
    ("status", "normal", False, 0, "authenticated", False),
    ("status", "login-normal", False, 3, "login_required", False),
    ("login", "normal", False, 0, "authenticated", False),
    ("login", "login-normal", False, 0, "authenticated", True),
    ("status", "normal", True, 4, "refused", False),
    ("login", "normal", True, 4, "refused", False),
    ("login", "login-normal", True, 4, "refused", True),
])
def test_bound_agent_account(agent_account, capsys, action, mode, wrong, status, expected, login):
    path, peer, opened = agent_account
    peer.mode = mode
    if wrong:
        body = json.loads(path.read_bytes())
        body["account_binding_sha256"] = "f" * 64
        path.write_bytes(json.dumps(body).encode())
    original = path.read_bytes()
    args = [action, "--authorized", "--agent-slot", "--native-conversation-profile", str(path)]
    assert native_account.main(args) == status
    captured = capsys.readouterr()
    assert not captured.err and json.loads(captured.out) == {"status": expected}
    assert path.read_bytes() == original
    assert len(peer.children) == 1 and peer.children[0].poll() is not None
    assert Path(peer.options[0][1]["env"]["CODEX_HOME"]) == path.parent / "codex-native"
    assert len(opened) == int(login)
    rows = logged(peer)
    methods = ["initialize", "initialized", "account/read"]
    if login:
        methods += ["account/login/start", "account/read"]
    assert [row["method"] for row in rows] == methods
    assert all(row["params"] == {"refreshToken": False}
               for row in rows if row["method"] == "account/read")


def test_account_slot_is_never_implicit_or_redirected(agent_account, capsys):
    path, peer, opened = agent_account
    profile = ["--native-conversation-profile", str(path)]
    args = ["login", "--authorized", "--agent-slot"]
    for call in (args, [*args, "--agent-slot", *profile], ["login", "--agent-slot", *profile]):
        assert native_account.main(call) == 2
        assert json.loads(capsys.readouterr().out) == {"status": "invalid_options"}
    assert native_account.main(["login", "--authorized", *profile]) == 4
    for other in (path.parent.parent / path.name, path.with_name("AUTH.JSON"),
                  path.with_name(native._MARKER), path.parent / ".codex" / path.name):
        assert native_account.main([*args, "--native-conversation-profile", str(other)]) == 4
    assert not opened and not peer.children


@pytest.mark.parametrize("stage", ["read", "before_browser", "after_login"])
def test_changed_profile_cannot_prompt_or_confirm_agent_login(
    agent_account, monkeypatch, capsys, stage,
):
    path, peer, opened = agent_account
    peer.mode = "login-normal"
    hook = {"read": "account_metadata", "before_browser": "start_login",
            "after_login": "wait_login"}[stage]
    original = getattr(_REAL_SESSION, hook)

    def replace_after(session, *args, **kwargs):
        result = original(session, *args, **kwargs)
        data = json.loads(path.read_bytes())
        data["account_binding_sha256"] = "e" * 64
        path.write_bytes(json.dumps(data).encode())
        return result

    monkeypatch.setattr(_REAL_SESSION, hook, replace_after)
    assert native_account.main([
        "login", "--authorized", "--agent-slot", "--native-conversation-profile", str(path),
    ]) == 4
    assert json.loads(capsys.readouterr().out) == {"status": "refused"}
    assert len(opened) == int(stage == "after_login")
    assert len(peer.children) == 1 and peer.children[0].poll() is not None
    assert json.loads(path.read_bytes())["account_binding_sha256"] == "e" * 64
