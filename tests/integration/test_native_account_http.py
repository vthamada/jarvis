"""Real loopback and session fences. Only the account-only probe is scripted."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from inference_service.codex_native_app_server_transport import NativeSession
from test_local_web_http import pair, request
from test_local_web_http import running as running

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.native_conversation_profile import MODEL, NativeConversationProfile
from apps.jarvis_console import native_account

PATH = "/api/native-account"
AGENT = "codex-agent"
STATUS = {"action": "status", "model_ref": AGENT, "consent": True}


def profile(root, ref):
    slot = root / ref
    return NativeConversationProfile(
        model=MODEL, authorized=True, native_slot="agent" if ref == AGENT else "primary",
        executable=root / "unopened-codex.exe", profile_dir=slot / "synthetic-profile",
        model_catalog=slot / "catalog.json", runtime_parent=slot / "runtime",
        account_binding_sha256=("a" if ref == "default" else "b") * 64,
        reports={}, interaction_scope="dialogue", timeout_seconds=15, max_application_turns=2,
        include_canonical_history=False, acknowledge_upstream_egress=True,
        acknowledge_native_internal_requests=True,
    )


class Probe:
    def __init__(self, profiles):
        self.profiles = profiles
        self.calls = []
        self.answer = "login_required"
        self.effect = None

    def check(self, action, profile, *, guard):
        self.calls.append((action, profile))
        guard()
        if self.effect:
            self.effect(guard)
        return self.answer


@pytest.fixture
def setup_accounts(running, monkeypatch, tmp_path):
    profiles = {ref: profile(tmp_path, ref) for ref in ("default", AGENT)}
    probe = Probe(profiles)
    unexpected = []

    def forbidden(*args, **kwargs):
        unexpected.append(True)
        raise AssertionError("unexpected native, model or browser access")

    monkeypatch.setattr(NativeSession, "start", forbidden)
    monkeypatch.setattr(NativeConversationProfile, "_provider", forbidden)
    monkeypatch.setattr(native_account.webbrowser, "open", forbidden)
    monkeypatch.setattr(native_account, "check_profile", probe.check)
    workspace = ConversationWorkspace(tmp_path / "workspace", authorized=True)
    services = []

    def install(*, enabled=True):
        service = AnalysisService(
            workspace.runtime_dir, conversation_workspace=workspace, enable_agent_profiles=True,
            conversation_profile=profiles["default"], native_agent_profile=profiles[AGENT],
            **({"enable_native_accounts": True} if enabled else {}),
        )
        services.append(service)
        running["server"].analysis_service = service
        return running, probe

    yield install
    for service in services:
        service.close()
    assert not unexpected
    assert all(p.application_turns_reserved == 0 for p in profiles.values())


def post(ctx, body, **options):
    code, headers, raw = request(ctx, "POST", PATH, body, **options)
    assert headers["Cache-Control"] == "no-store"
    assert "Set-Cookie" not in headers and "Location" not in headers
    wire = json.dumps(headers) + raw.decode("utf-8")
    for secret in ("a" * 64, "b" * 64, "synthetic-profile", "private.invalid",
                   "unopened-codex.exe", "catalog.json", ctx.get("csrf", "no-pairing")):
        assert secret not in wire
    data = json.loads(raw)
    if code != 200:
        assert set(data) == {"error_code"}
        assert re.fullmatch("[a-z_]+", data["error_code"])
    return code, data


def challenge(ctx, ref=AGENT):
    code, data = post(ctx, dict(STATUS, model_ref=ref))
    assert code == 200 and set(data) == {"status", "challenge"}
    assert data["status"] == "login_required"
    assert re.fullmatch("[a-f0-9]{32}", data["challenge"])
    return dict(STATUS, model_ref=ref, action="login", challenge=data["challenge"])


def test_no_access_without_host_opt_in(setup_accounts):
    ctx, probe = setup_accounts(enabled=False)
    pair(ctx)
    assert post(ctx, STATUS)[0] in {403, 409}
    assert not probe.calls


def test_status_requires_paired_post_csrf_alias_and_consent(setup_accounts):
    ctx, probe = setup_accounts()
    assert post(ctx, STATUS)[0] == 401
    pair(ctx)
    assert request(ctx, "GET", PATH)[0] in {400, 404, 405}
    without_cookie = {key: value for key, value in ctx.items() if key != "cookie"}
    assert post(without_cookie, STATUS, headers={"Cookie": ctx["cookie"]})[0] == 403
    assert post(ctx, STATUS, origin=False)[0] == 403
    for changes in ({"consent": False}, {"model_ref": "ollama-qwen"}, {"model_ref": "other"}):
        assert post(ctx, STATUS | changes)[0] in {403, 409}
    assert not probe.calls


def test_strict_body_no_destination_override(setup_accounts):
    ctx, probe = setup_accounts()
    pair(ctx)
    invalid = [
        {"action": "status", "model_ref": AGENT},
        dict(STATUS, action="login"),
        dict(STATUS, challenge="d" * 32),
        dict(STATUS, profile_dir="synthetic-profile"),
        dict(STATUS, endpoint="https://private.invalid"),
        dict(STATUS, account_binding_sha256="a" * 64),
        dict(STATUS, native_slot="primary"),
    ]
    for body in invalid:
        assert post(ctx, body)[0] == 400
    duplicate = b'{"action":"login","action":"status","model_ref":"default","consent":true}'
    assert post(ctx, duplicate, headers={"Content-Type": "application/json"})[0] == 400
    for value in (None, "D" * 32, "e" * 31, "x" * 32, "f" * 33, "f" * 32 + "\n"):
        assert post(ctx, dict(STATUS, action="login", challenge=value))[0] == 400
    assert not probe.calls


@pytest.mark.parametrize("ref", ["default", AGENT])
@pytest.mark.parametrize("result", ["authenticated", "refused"])
def test_login_consumes_challenge_even_on_refusal(setup_accounts, ref, result):
    ctx, probe = setup_accounts()
    pair(ctx)
    login = challenge(ctx, ref)
    probe.answer = result
    assert post(ctx, login) == (200, {"status": result})
    assert post(ctx, login)[0] in {403, 409}
    assert post(ctx, dict(STATUS, model_ref=ref)) == (200, {"status": result})
    selected = probe.profiles[ref]
    assert probe.calls == [("status", selected), ("login", selected), ("status", selected)]


@pytest.mark.parametrize("field", ["model_ref", "challenge", "consent"])
def test_wrong_or_cross_profile_confirmation_never_opens_login(setup_accounts, field):
    ctx, probe = setup_accounts()
    pair(ctx)
    login = challenge(ctx)
    wrong = "a" * 32 if login["challenge"] != "a" * 32 else "b" * 32
    change = {"model_ref": "default", "challenge": wrong, "consent": False}
    assert post(ctx, login | {field: change[field]})[0] in {403, 409}
    assert probe.calls == [("status", probe.profiles[AGENT])]


def test_concurrent_confirmation_can_open_only_one_login(setup_accounts):
    ctx, probe = setup_accounts()
    pair(ctx)
    login = challenge(ctx)
    probe.answer = "authenticated"
    barrier = Barrier(2, timeout=5)

    def confirm():
        barrier.wait()
        return post(ctx, login)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(confirm) for _ in range(2)]
        responses = [future.result(timeout=5) for future in futures]
    accepted, rejected = sorted(responses, key=lambda row: row[0])
    assert accepted == (200, {"status": "authenticated"})
    assert rejected[0] in {403, 409}
    assert probe.calls == [("status", probe.profiles[AGENT]), ("login", probe.profiles[AGENT])]


def test_expired_session_cannot_confirm_pending_login(setup_accounts):
    ctx, probe = setup_accounts()
    _, session = pair(ctx)
    login = challenge(ctx)
    ctx["clock"].value += session["expires_in_seconds"]
    assert post(ctx, login)[0] == 401
    assert probe.calls == [("status", probe.profiles[AGENT])]


def test_expiry_inside_probe_blocks_effect_without_polling(setup_accounts):
    ctx, probe = setup_accounts()
    _, session = pair(ctx)
    login = challenge(ctx)
    effects = []

    def expire(guard):
        ctx["clock"].value += session["expires_in_seconds"]
        guard()
        effects.append("would open browser")

    probe.effect = expire
    probe.answer = "authenticated"
    assert post(ctx, login)[0] in {401, 403, 409}
    assert not effects
    assert probe.calls == [("status", probe.profiles[AGENT]), ("login", probe.profiles[AGENT])]


def test_probe_error_never_discloses_private_data_or_issues_challenge(setup_accounts):
    ctx, probe = setup_accounts()
    pair(ctx)

    def fail(guard):
        raise OSError("synthetic-profile https://private.invalid")

    probe.effect = fail
    code, data = post(ctx, STATUS)
    assert (code, data) == (200, {"status": "refused"}) or code in {403, 409, 503}
    assert probe.calls == [("status", probe.profiles[AGENT])]
