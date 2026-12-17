"""Native account CLI through the Web profile reader and synthetic App Server RPCs."""

import hashlib
import json
import webbrowser

import inference_service.codex_native_app_server_transport as native
import pytest

from apps.jarvis_console import native_account

PROFILE_ID = "native-" + "1" * 32
ACCOUNT = "synthetic-private-account"
BINDING = hashlib.sha256(
    json.dumps([PROFILE_ID, "account_id_descriptor", ACCOUNT]).encode()
).hexdigest()
URL = "https://auth.openai.com/oauth/authorize?state=synthetic-private-state"


def _authenticated(identity=ACCOUNT):
    return {
        "requiresOpenaiAuth": True,
        "account": {"type": "chatgpt", "email": "synthetic@example.invalid"},
        "workspaceRouting": {"chatgptAccountId": identity},
    }


SIGNED_OUT = {"requiresOpenaiAuth": True, "account": None}


@pytest.fixture
def cli(tmp_path, monkeypatch, capsys):
    profile = tmp_path / "private-conversation.json"
    data = {
        "schema_version": "jarvis-native-conversation-profile-v2",
        "interaction_scope": "dialogue",
        "model": "gpt-6.1-sol",
        "executable": str(tmp_path / "not-a-real-program"),
        "model_catalog": str(tmp_path / "catalog.json"),
        "profile_dir": str(tmp_path / "synthetic-profile"),
        "runtime_parent": str(tmp_path / "synthetic-runtime"),
        "account_binding_sha256": BINDING,
        "reports": {},
        "timeout_seconds": 85,
        "max_application_turns": 3,
        "include_canonical_history": True,
        "acknowledge_upstream_egress": True,
        "acknowledge_native_internal_requests": True,
    }
    profile.write_text(json.dumps(data), encoding="utf-8")
    calls, opened, sessions = [], [], []
    replies = []
    settings = {"url": URL, "browser": True, "success": True}

    def start(self, **_options):
        assert self._authorized is True
        assert str(self._profile) == data["profile_dir"]
        self._profile_id = PROFILE_ID
        sessions.append(self)
        return self

    def rpc(self, method, params, deadline, cancellation=None):
        calls.append(method)
        if method == "account/read":
            assert params == {"refreshToken": False}
            if not replies:
                pytest.fail("Unexpected account read")
            reply = replies.pop(0)
            if isinstance(reply, BaseException):
                raise reply
            return reply
        if method != "account/login/start" or params != {"type": "chatgpt"}:
            pytest.fail("Unexpected RPC")
        self._pending.append({
            "method": "account/login/completed",
            "params": {"loginId": "private-login", "success": settings["success"]},
        })
        return {"type": "chatgpt", "authUrl": settings["url"], "loginId": "private-login"}

    def browser(url, **_options):
        opened.append(url)
        return settings["browser"]

    monkeypatch.setattr(native.NativeSession, "start", start)
    monkeypatch.setattr(native.NativeSession, "_rpc", rpc)
    monkeypatch.setattr(webbrowser, "open", browser)

    def run(action, *responses, expected="authenticated", code=0):
        replies.extend(responses)
        result = native_account.main([
            action, "--authorized", "--native-conversation-profile", str(profile),
        ])
        captured = capsys.readouterr()
        assert result == code
        assert captured.err == ""
        assert json.loads(captured.out) == {"status": expected}
        for session in sessions:
            assert session.snapshot()["cleanup_confirmed"] is True
            assert session.snapshot()["native_turns_started"] == 0

    return run, calls, opened, settings, profile


@pytest.mark.parametrize("action", ["status", "login"])
def test_bound_account_reused_without_browser(cli, action):
    run, calls, opened, *_ = cli
    run(action, _authenticated())
    assert calls == ["account/read"]
    assert not opened


def test_status_does_not_connect_or_refresh(cli):
    run, calls, opened, *_ = cli
    run("status", SIGNED_OUT, expected="login_required", code=3)
    assert calls == ["account/read"]
    assert not opened


def test_login_waits_once_and_rechecks_binding(cli):
    run, calls, opened, *_ = cli
    run("login", SIGNED_OUT, _authenticated())
    assert calls == ["account/read", "account/login/start", "account/read"]
    assert opened == [URL]


@pytest.mark.parametrize("reply", [
    _authenticated("another-account"),
    {"requiresOpenaiAuth": True, "account": {"type": "apiKey"}},
    {"requiresOpenaiAuth": True, "account": {"type": "chatgpt"}},
    {"requiresOpenaiAuth": False, "account": None},
    RuntimeError(URL + ACCOUNT),
])
def test_unverified_account_or_error_never_leads_to_login(cli, reply):
    run, calls, opened, *_ = cli
    run("login", reply, expected="refused", code=4)
    assert calls == ["account/read"]
    assert not opened


@pytest.mark.parametrize("after", [SIGNED_OUT, _authenticated("different"), RuntimeError(URL)])
def test_login_completion_is_not_identity_proof(cli, after):
    run, calls, opened, *_ = cli
    run("login", SIGNED_OUT, after, expected="refused", code=4)
    assert calls == ["account/read", "account/login/start", "account/read"]
    assert opened == [URL]


@pytest.mark.parametrize("url", [
    "https://auth.openai.com.evil.invalid/oauth/authorize?state=x",
    "https://auth.openai.com@other.invalid/oauth/authorize?state=x",
    "https://auth.openai.com/other?state=x",
    "https://auth.openai.com/oauth/authorize?state=x\n",
    "http://auth.openai.com/oauth/authorize?state=x",
])
def test_login_filters_browser_destination(cli, url):
    run, calls, opened, settings, _ = cli
    settings["url"] = url
    run("login", SIGNED_OUT, expected="refused", code=4)
    assert calls == ["account/read", "account/login/start"]
    assert not opened


@pytest.mark.parametrize("failure", ["browser", "success", "timeout"])
def test_login_failure_does_not_retry(cli, failure, monkeypatch):
    run, calls, opened, settings, _ = cli
    if failure == "timeout":
        monkeypatch.setattr(
            native.NativeSession, "wait_login", lambda *a, **kw: {"status": "pending"}
        )
    else:
        settings[failure] = False
    run("login", SIGNED_OUT, expected="refused", code=4)
    assert calls == ["account/read", "account/login/start"]
    assert opened == [URL]


def test_invalid_profile_never_starts_client(cli):
    run, calls, opened, _, profile = cli
    profile.write_text(json.dumps({"bad": ACCOUNT}), encoding="utf-8")
    run("status", expected="refused", code=4)
    assert not calls and not opened


@pytest.mark.parametrize("name", ["AUTH.JSON", ".jarvis-native-profile.json"])
def test_rejects_reserved_files_before_reader(cli, capsys, monkeypatch, name):
    from apps.jarvis_api import native_conversation_profile

    _, calls, opened, _, profile = cli
    monkeypatch.setattr(
        native_conversation_profile, "load_native_conversation_profile",
        lambda *_: pytest.fail("Reserved path was sent to reader"),
    )
    assert native_account.main([
        "status", "--authorized", "--native-conversation-profile", str(profile.with_name(name)),
    ]) == 4
    assert capsys.readouterr() == ('{"status": "refused"}\n', "")
    assert not calls and not opened


def test_interrupt_after_browser_closes_session_without_retry(cli, monkeypatch):
    run, calls, opened, *_ = cli

    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(native.NativeSession, "wait_login", interrupted)
    run("login", SIGNED_OUT, expected="refused", code=4)
    assert calls == ["account/read", "account/login/start"]
    assert opened == [URL]


def test_cleanup_failure_never_returns_success(cli, monkeypatch):
    run, calls, opened, *_ = cli
    close = native.NativeSession.close

    def fail_after_cleanup(self):
        close(self)
        raise RuntimeError(ACCOUNT)

    monkeypatch.setattr(native.NativeSession, "close", fail_after_cleanup)
    run("status", _authenticated(), expected="refused", code=4)
    assert calls == ["account/read"]
    assert not opened


@pytest.mark.parametrize("args", [
    ["login", "--native-conversation-profile", "private"],
    ["status", "--auth", "--native-conversation-profile", "private"],
    ["login", "--authorized", "--native-conversation-profile", "private",
     "--native-conversation-profile", "other"],
    ["login", "--authorized", "--native-conversation-profile", "private", "--token", URL],
])
def test_invalid_cli_options_are_redacted_and_inert(cli, capsys, args):
    _, calls, opened, *_ = cli
    assert native_account.main(args) == 2
    captured = capsys.readouterr()
    assert not captured.err
    assert json.loads(captured.out) == {"status": "invalid_options"}
    assert not calls and not opened
