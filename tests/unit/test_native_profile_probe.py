"""Account-only probes against a composed synthetic profile. No client, browser or files."""

from types import SimpleNamespace

import inference_service.codex_native_app_server_transport as transport
import pytest

from apps.jarvis_api import native_conversation_profile as profiles
from apps.jarvis_console import native_account

BOUND = "a" * 64
SIGNED_OUT = {"status": "login_required", "auth_mode": None, "account_binding_sha256": None}
AUTHENTICATED = {"status": "authenticated", "auth_mode": "chatgpt_native",
                 "account_binding_sha256": BOUND}
URL = "https://auth.openai.com/oauth/authorize?state=synthetic"


def profile(root, slot="primary", **changes):
    folder = root / "agent" if slot == "agent" else root
    options = dict(authorized=True, native_slot=slot, model=profiles.MODEL,
                   executable=root / "codex.exe", model_catalog=folder / "catalog.json",
                   profile_dir=folder / "codex-native",
                   runtime_parent=folder / "codex-setup-runtime",
                   account_binding_sha256=BOUND, reports={}, timeout_seconds=30,
                   max_application_turns=2, include_canonical_history=False,
                   acknowledge_upstream_egress=True, acknowledge_native_internal_requests=True,
                   interaction_scope="dialogue")
    return profiles.NativeConversationProfile(**(options | changes))


@pytest.fixture
def probe(tmp_path, monkeypatch):
    account = SimpleNamespace(calls=[], checks=[], replies=[], cancel_at=None, changed_at=None,
                              cleanup=True, turns=0, completed=True, slot=None, paths=None)
    monkeypatch.setattr(transport, "_PROFILE", tmp_path / "codex-native")
    monkeypatch.setattr(profiles, "load_native_conversation_profile",
                        lambda *_a, **_k: pytest.fail("host must use the composed profile"))
    monkeypatch.setattr(profiles.NativeConversationProfile, "_provider",
                        lambda *_a: pytest.fail("no inference port"))

    def guard():
        phase = account.calls[-1] if account.calls else "before_session"
        account.checks.append(phase)
        if phase == account.cancel_at:
            raise RuntimeError("synthetic secret")
        if phase == account.changed_at:
            account.active._account = "b" * 64

    class Peer:
        def __init__(self, *paths, authorized, native_slot="primary"):
            assert authorized is True
            account.paths, account.slot = paths, native_slot
            account.calls.append("constructed")

        def start(self, *, cancellation):
            account.calls.append("started")
            self.signal = cancellation

        def account_metadata(self):
            account.calls.append("read" if "wait" not in account.calls else "reread")
            return account.replies.pop(0)

        def start_login(self):
            account.calls.append("login")
            return {"status": "pending", "auth_url": URL}

        def wait_login(self, *, timeout_seconds):
            assert 0 < timeout_seconds <= 180
            account.calls.append("waiting")
            if self.signal.is_set():
                account.cancel_at = None
                assert self.signal.is_set()  # revocation is latched
                raise RuntimeError("cancelled")
            account.calls.append("wait")
            if not account.completed:
                return {"status": "pending"}
            return {"status": "completed", "success": True}

        def close(self):
            account.calls.append("closed")

        def snapshot(self):
            assert account.calls[-1] == "closed"
            return {"cleanup_confirmed": account.cleanup, "native_turns_started": account.turns}

    def browser(url, **kwargs):
        assert url == URL and kwargs == {"new": 1, "autoraise": True}
        account.calls.append("browser")
        return True

    def check(action, selected, *replies):
        account.active = selected
        account.replies.extend(replies)
        return native_account.check_profile(action, selected, guard=guard)

    monkeypatch.setattr(transport, "NativeSession", Peer)
    monkeypatch.setattr(native_account.webbrowser, "open", browser)
    account.check = check
    return account


@pytest.mark.parametrize("slot", ["primary", "agent"])
@pytest.mark.parametrize(("action", "replies", "expected"), [
    ("status", [SIGNED_OUT], "login_required"),
    ("status", [AUTHENTICATED], "authenticated"),
    ("login", [AUTHENTICATED], "authenticated"),
    ("login", [SIGNED_OUT, AUTHENTICATED], "authenticated"),
    ("login", [SIGNED_OUT, AUTHENTICATED | {"account_binding_sha256": "d" * 64}], "refused"),
    ("login", [SIGNED_OUT, SIGNED_OUT], "refused"),
    ("login", [AUTHENTICATED | {"account_binding_sha256": "d" * 64}], "refused"),
    ("login", [SIGNED_OUT | {"auth_mode": "api_key"}], "refused"),
])
def test_explicit_action_uses_one_bound_session_without_inference(
    probe, tmp_path, capsys, slot, action, replies, expected,
):
    selected = profile(tmp_path, slot)
    assert probe.check(action, selected, *replies) == expected
    assert not probe.replies and probe.slot == slot and probe.paths == selected._paths
    extra = ["login", "browser", "waiting", "wait", "reread"] if len(replies) > 1 else []
    assert probe.calls == ["constructed", "started", "read", *extra, "closed"]
    assert selected.application_turns_reserved == 0 and selected._account == BOUND
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("phase", ["before_session", "constructed", "started", "read", "login",
                                   "browser", "waiting", "wait", "reread", "closed"])
def test_expiration_prevents_next_step_and_closes(probe, tmp_path, phase):
    probe.cancel_at = phase
    assert probe.check("login", profile(tmp_path), SIGNED_OUT, AUTHENTICATED) == "refused"
    assert phase in probe.checks
    if phase == "before_session":
        assert not probe.calls
    else:
        assert probe.calls[-1] == "closed"
        if phase != "closed":
            assert probe.calls[-2] == phase


@pytest.mark.parametrize("case", ["action", "type", "injected", "tampered", "guard", "denied"])
def test_invalid_probe_is_inert(probe, tmp_path, case):
    selected = profile(tmp_path, port_factory=(lambda: None) if case == "injected" else None)
    if case == "tampered":
        selected._native_slot = "agent"
    if case == "guard":
        result = native_account.check_profile("status", selected, guard=None)
    elif case == "denied":
        result = native_account.check_profile("status", selected, guard=lambda: False)
    else:
        result = probe.check("connect" if case == "action" else "status",
                             object() if case == "type" else selected, AUTHENTICATED)
    assert result == "refused" and not probe.calls


@pytest.mark.parametrize(("field", "value"), [
    ("cleanup", False), ("completed", False), ("turns", 1), ("changed_at", "login"),
])
def test_no_success_after_failed_cleanup_timeout_or_changed_binding(
    probe, tmp_path, field, value,
):
    setattr(probe, field, value)
    assert probe.check("login", profile(tmp_path), SIGNED_OUT, AUTHENTICATED) == "refused"
    assert probe.calls[-1] == "closed" and probe.calls.count("login") == 1
    if field == "changed_at":
        assert "browser" not in probe.calls
    if field == "completed":
        assert "reread" not in probe.calls
