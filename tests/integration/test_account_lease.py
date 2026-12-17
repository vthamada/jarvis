"""Bound, expiring interactive authorization; no browser or real client."""
from threading import Event
from types import SimpleNamespace

import pytest
from test_durable_conversation_service import identity
from test_native_account_http import profile as live

from apps.jarvis_api import __main__ as startup
from apps.jarvis_api import local_server, native_conversation_profile
from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.native_conversation_profile import MODEL, NativeConversationProfile
from apps.jarvis_console import native_account


@pytest.fixture
def session(tmp_path, monkeypatch):
    clock, calls, owners = [0.0], [], []
    cancelled = Event()
    profile = NativeConversationProfile(
        authorized=True, model=MODEL, executable=tmp_path / "unopened-codex.exe",
        profile_dir=tmp_path / "unused", runtime_parent=tmp_path / "never-used",
        model_catalog=tmp_path / "absent.json", account_binding_sha256="a" * 64,
        reports={}, timeout_seconds=15, max_application_turns=2,
        interaction_scope="dialogue", include_canonical_history=False,
        acknowledge_upstream_egress=True, acknowledge_native_internal_requests=True,
    )

    def check(action, current, *, guard):
        assert current is profile
        guard()
        calls.append(action)
        return "login_required" if action == "status" else "authenticated"

    monkeypatch.setattr(native_account, "check_profile", check, raising=False)
    workspace = ConversationWorkspace(tmp_path / "store", authorized=True)
    try:
        host = AnalysisService(
            workspace.runtime_dir, conversation_workspace=workspace,
            conversation_profile=profile, enable_agent_profiles=True,
            enable_native_accounts=True, clock=lambda: clock[0],
        )
        owner = identity("a")
        owners.append(host)
        host.bind_web_session(owner, lambda _: cancelled)
        yield host, owner, calls, cancelled, clock
        assert profile.application_turns_reserved == 0
    finally:
        if owners:
            owners[0].close()
        else:
            workspace.close()


def probe(host, owner, **extra):
    return host.native_account(owner, model_ref="default", consent=True,
                               action="login" if extra else "status", **extra)


def test_sign_in_is_short_lived_and_consumed_even_on_ambiguous_result(session, monkeypatch):
    host, owner, calls, _, clock = session
    first = probe(host, owner)
    clock[0] += 121
    with pytest.raises(LocalWebRejected):
        probe(host, owner, challenge=first["challenge"])
    second = probe(host, owner)
    assert first != second

    def failed(action, profile, *, guard):
        guard()
        calls.append(action)
        raise OSError("sensitive-data")

    monkeypatch.setattr(native_account, "check_profile", failed)
    assert probe(host, owner, challenge=second["challenge"]) == {"status": "refused"}
    with pytest.raises(LocalWebRejected):
        probe(host, owner, challenge=second["challenge"])
    assert calls == ["status", "status", "login"]


@pytest.mark.parametrize("options", [
    ["--enable-native-accounts"],
    ["--agent-profiles", "--enable-native-accounts"],
    ["--enable-native-accounts", "--enable-native-accounts", "--agent-profiles",
     "--enable-native-conversation", "--native-conversation-profile", "never-open"],
])
def test_unauthorized_composition_creates_no_workspace(tmp_path, options, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("must reject before service, config or socket")

    monkeypatch.setattr(native_conversation_profile, "load_native_conversation_profile", forbidden)
    monkeypatch.setattr(local_server, "create_server", forbidden)
    destination = tmp_path / "not-created"
    assert startup.main(["--authorized", "--conversation-workspace",
                         str(destination), *options]) == 2
    assert not destination.exists()


def test_outstanding_dialogue_prevents_sign_in_and_its_probe(session):
    host, owner, calls, _, _ = session
    pending = probe(host, owner)
    host.issue_dialogue_ticket(owner, consent=True)
    for extra in ({}, {"challenge": pending["challenge"]}):
        with pytest.raises(LocalWebRejected, match="analysis_busy"):
            probe(host, owner, **extra)
    assert calls == ["status"]


def test_revocation_invalidates_probe_during_observation(session, monkeypatch):
    host, owner, _, signal, _ = session

    def revoke(*args, guard):
        signal.set()
        return "authenticated"

    monkeypatch.setattr(native_account, "check_profile", revoke)
    with pytest.raises(LocalWebRejected):
        probe(host, owner)


@pytest.mark.parametrize("option", ["off", "primary", "secondary"])
def test_host_flag_controls_account_actions_without_starting_clients(
    tmp_path, monkeypatch, capsys, option,
):
    profiles = {"primary": live(tmp_path, "default"), "agent": live(tmp_path, "codex-agent")}
    seen = []

    def listen(service, port, **kwargs):
        seen.append(service.native_accounts_enabled)
        return SimpleNamespace(auth=SimpleNamespace(pairing_secret="demo", close=lambda: None),
                               server_port=0, serve_forever=lambda: None, server_close=lambda: None)

    def load(*_, native_slot="primary"):
        return profiles[native_slot]

    monkeypatch.setattr(native_conversation_profile, "load_native_conversation_profile", load)
    monkeypatch.setattr(local_server, "create_server", listen)
    args = ["--authorized", "--conversation-workspace", str(tmp_path / "store"),
            "--agent-profiles"]
    if option != "off":
        args.append("--enable-native-accounts")
    if option == "secondary":
        args.extend(["--enable-local-dialogue", "--enable-adaptive-dialogue",
                     "--enable-local-agents", "--acknowledge-local-egress", "--local-turns", "5",
                     "--local-report", "documents", str(tmp_path / "local.txt"),
                     "--native-agent-profile", str(tmp_path / "b"),
                     "--acknowledge-native-agent-egress"])
    else:
        args.extend(["--enable-native-conversation", "--native-conversation-profile",
                     str(tmp_path / "a")])
    assert startup.main(args) == 0
    assert seen == [option != "off"]
    assert all(p.application_turns_reserved == 0 for p in profiles.values())
    assert ("Account controls" in capsys.readouterr().out) is (option != "off")
