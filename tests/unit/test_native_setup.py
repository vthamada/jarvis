"""First native account setup. Synthetic files and account descriptors only."""
import hashlib
import json

import inference_service.codex_native_app_server_transport as transport
import pytest

from apps.jarvis_api.native_conversation_profile import load_native_conversation_profile
from apps.jarvis_console import native_setup as setup

_REAL_SESSION = transport.NativeSession


@pytest.fixture
def lab(tmp_path, monkeypatch):
    private = tmp_path / "private"
    private.mkdir()
    executable = private / "codex.exe"
    catalog = private / "catalog.json"
    executable.write_bytes(b"not executable")
    catalog.write_bytes(b'{"models":[]}')
    monkeypatch.setattr(transport, "_PROFILE", private / "codex-native")
    monkeypatch.setattr(transport, "CLI_SHA256",
                        hashlib.sha256(executable.read_bytes()).hexdigest())
    monkeypatch.setattr(transport, "REVIEWED_CATALOG_SHA256",
                        hashlib.sha256(catalog.read_bytes()).hexdigest())
    fake = []
    monkeypatch.setattr(transport, "NativeSession", lambda *a, **k: fake.append((a, k)))
    args = ["--authorized", "--confirm-private-directory", "--executable", str(executable),
            "--model-catalog", str(catalog)]
    return private, args, fake


def test_prepare_offline_is_exclusive_and_not_an_account(lab, capsys):
    private, args, fake = lab
    assert setup.main(["prepare", *args]) == 0
    marker = transport._PROFILE / transport._MARKER
    first = marker.read_bytes()
    assert json.loads(first)["auth_mode"] == "chatgpt_native"
    assert not (private / "conversation-v2.json").exists()
    assert setup.main(["prepare", *args]) != 0
    assert not fake and marker.read_bytes() == first
    assert str(private) not in capsys.readouterr().out


def test_connect_without_login_switch_only_checks_existing_identity(lab, monkeypatch):
    private, args, _ = lab
    assert setup.main(["prepare", *args]) == 0
    sessions = fake_sessions(monkeypatch, [None])
    assert setup.main(["connect", *args]) != 0
    assert sessions == [(None, ["start", "account", "close"])]
    assert not (private / "codex-pairing-pending.json").exists()


@pytest.mark.parametrize("identity", ["same", "signed_out", "different", "wrong_login"])
def test_resume_pending_never_enrolls_or_replaces_binding(lab, monkeypatch, capsys, identity):
    private, args, _ = lab
    assert setup.main(["prepare", *args]) == 0
    expected = "d" * 64
    fake_sessions(monkeypatch, [expected])
    assert setup.main(["connect", *args]) == 0
    pending = private / "codex-pairing-pending.json"
    original = pending.read_bytes()
    output = private / "conversation-v2.json"
    assert setup.main(["connect", *args, *CONNECT]) != 0
    values = {
        "same": [expected], "signed_out": [None, expected],
        "different": ["e" * 64], "wrong_login": [None, "e" * 64],
    }
    sessions = fake_sessions(monkeypatch, values[identity])
    result = setup.main(["resume", *args, *CONNECT])
    assert (result == 0) is (identity in {"same", "signed_out"})
    login = ["login", "account"] if identity in {"signed_out", "wrong_login"} else []
    assert sessions == [(None, ["start", "account", *login, "close"])]
    assert pending.read_bytes() == original and not output.exists()
    assert expected not in capsys.readouterr().out
    if result == 0:
        sessions = fake_sessions(monkeypatch, [expected])
        assert setup.main(["enroll", *args, *ENROLL]) == 0
        assert sessions == [(expected, ["start", "account", "close"])]
        assert load_native_conversation_profile(output, setup.ROOT)._account == expected


def test_resume_without_login_never_starts_browser(lab, monkeypatch, capsys):
    private, args, _ = lab
    assert setup.main(["prepare", *args]) == 0
    sessions = fake_sessions(monkeypatch, ["e" * 64, None])
    assert setup.main(["resume", *args]) != 0
    assert not sessions
    assert setup.main(["connect", *args]) == 0
    capsys.readouterr()
    assert setup.main(["resume", *args]) != 0
    assert json.loads(capsys.readouterr().out) == {"status": "login_required"}
    assert sessions[-1] == (None, ["start", "account", "close"])
    assert not (private / "conversation-v2.json").exists()


@pytest.mark.parametrize("stage", ["read", "before_browser", "no_login"])
def test_pending_receipt_change_cannot_prompt_login(lab, monkeypatch, capsys, stage):
    import webbrowser

    from apps.jarvis_console.native_account import _sign_in

    private, args, _ = lab
    assert setup.main(["prepare", *args]) == 0
    fake_sessions(monkeypatch, ["e" * 64])
    assert setup.main(["connect", *args]) == 0
    capsys.readouterr()
    proof = private / "codex-pairing-pending.json"
    attempted = []

    class Race:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            pass

        def account_metadata(self):
            if stage != "before_browser":
                proof.write_bytes(b"changed")
            return {"status": "login_required"}

        def start_login(self):
            attempted.append("start_login")
            proof.write_bytes(b"changed")
            return {"status": "pending", "auth_url": "https://auth.openai.com/oauth/authorize?x"}

        def close(self):
            pass

        def snapshot(self):
            return {"cleanup_confirmed": True, "native_turns_started": 0}

    monkeypatch.setattr(transport, "NativeSession", Race)
    monkeypatch.setattr(setup, "_sign_in", _sign_in)
    monkeypatch.setattr(webbrowser, "open", lambda *a, **k: not attempted.append("open"))
    auth = [] if stage == "no_login" else CONNECT
    assert setup.main(["resume", *args, *auth]) != 0
    assert json.loads(capsys.readouterr().out) == {"status": "refused"}
    assert attempted == (["start_login"] if stage == "before_browser" else [])
    assert proof.read_bytes() == b"changed"
    assert not (private / "conversation-v2.json").exists()


@pytest.mark.parametrize("change", ["receipt", "marker", "output", "cleanup"])
def test_pending_resume_refuses_races_and_never_writes(lab, monkeypatch, change):
    private, args, _ = lab
    assert setup.main(["prepare", *args]) == 0
    fake_sessions(monkeypatch, ["d" * 64])
    assert setup.main(["connect", *args]) == 0
    proof = private / "codex-pairing-pending.json"
    original = proof.read_bytes()
    output = private / "conversation-v2.json"
    marker = transport._PROFILE / transport._MARKER

    def changed(_, **kwargs):
        if change != "cleanup":
            {"receipt": proof, "marker": marker, "output": output}[change].write_bytes(b"other")
        return True

    fake_sessions(monkeypatch, [None, "d" * 64], cleanup=change != "cleanup")
    monkeypatch.setattr(setup, "_sign_in", changed)
    assert setup.main(["resume", *args, *CONNECT]) != 0
    assert proof.read_bytes() == (b"other" if change == "receipt" else original)
    if change == "output":
        assert output.read_bytes() == b"other"
    else:
        assert not output.exists()


def test_interrupted_write_is_reported_without_replacing_or_removing(lab, monkeypatch, capsys):
    from pathlib import Path

    private, args, calls = lab
    original = Path.open
    marker = transport._PROFILE / transport._MARKER

    def refuse(path, *args, **options):
        if path == marker:
            raise OSError("sensitive-test-message")
        return original(path, *args, **options)

    monkeypatch.setattr(Path, "open", refuse)
    assert setup.main(["prepare", *args]) != 0
    assert json.loads(capsys.readouterr().out) == {"status": "review_required"}
    assert not calls and not marker.exists() and transport._PROFILE.is_dir()
    assert setup.main(["prepare", *args]) != 0
    assert not (private / "conversation-v2.json").exists()


def test_prepare_race_only_one_owner(lab):
    from concurrent.futures import ThreadPoolExecutor

    _, args, calls = lab
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(setup.main, [["prepare", *args]] * 2))
    assert sorted(results) == [0, 4] and not calls
    marker = transport._PROFILE / transport._MARKER
    assert json.loads(marker.read_bytes())["auth_mode"] == "chatgpt_native"


@pytest.mark.parametrize("content", [b"{}", b"x" * 513, b"null"])
def test_invalid_receipt_never_launches_the_nominal_client(lab, monkeypatch, content):
    private, args, _ = lab
    assert setup.main(["prepare", *args]) == 0
    (private / "codex-pairing-pending.json").write_bytes(content)
    sessions = fake_sessions(monkeypatch, ["a" * 64])
    assert setup.main(["enroll", *args, *ENROLL]) != 0
    assert setup.main(["resume", *args, *CONNECT]) != 0
    assert not sessions


CONNECT = ["--allow-interactive-login"]
ENROLL = ["--turns", "4", "--confirm-current-account", "--acknowledge-upstream-egress",
          "--acknowledge-native-internal-requests"]


def fake_sessions(monkeypatch, identities, *, cleanup=True):
    sessions = []

    class Fake:
        def __init__(self, *paths, authorized, expected_account_binding_sha256):
            assert authorized is True
            self.events = []
            sessions.append((expected_account_binding_sha256, self.events))

        def start(self):
            self.events.append("start")

        def account_metadata(self):
            self.events.append("account")
            binding = identities.pop(0)
            if binding is None:
                return {"status": "login_required"}
            return {"status": "authenticated", "auth_mode": "chatgpt_native",
                    "account_binding_sha256": binding}

        def close(self):
            self.events.append("close")

        def snapshot(self):
            return {"native_turns_started": 0, "cleanup_confirmed": cleanup}

    monkeypatch.setattr(transport, "NativeSession", Fake)
    def signin(session, *, before_open=None):
        if before_open is not None:
            before_open()
        session.events.append("login")
        return True
    monkeypatch.setattr(setup, "_sign_in", signin)
    return sessions


@pytest.mark.parametrize("history", [None, "recent", "lexical"])
@pytest.mark.parametrize("reports", [(), ("documentation",), ("observability", "documentation")])
def test_enroll_only_the_selected_scopes(lab, monkeypatch, capsys, history, reports):
    private, args, _ = lab
    key = "b" * 64
    sessions = fake_sessions(monkeypatch, [key, key])
    assert setup.main(["prepare", *args]) == 0
    assert setup.main(["connect", *args]) == 0
    options = ["enroll", *args, *ENROLL]
    if history:
        options += ["--history", history, "--acknowledge-history-egress"]
    expected = {}
    if reports:
        directory = private / "jarvis-reports"
        directory.mkdir()
        options.append("--acknowledge-report-egress")
        for name in reports:
            expected[name] = directory / (name + ".txt")
            expected[name].write_text("Entrada de teste.", encoding="utf8")
            options.extend(["--report", name])
    from pathlib import Path
    original = Path.open

    def metadata_only(path, *a, **kw):
        if path in expected.values():
            pytest.fail("enrollment opened report content")
        return original(path, *a, **kw)

    monkeypatch.setattr(Path, "open", metadata_only)
    assert setup.main(options) == 0
    output = private / "conversation-v2.json"
    body = output.read_bytes()
    assert b"Entrada de teste" not in body
    assert json.loads(body)["schema_version"] == (
        "jarvis-native-conversation-profile-v3" if reports
        else "jarvis-native-conversation-profile-v2"
    )
    actual = load_native_conversation_profile(output, setup.ROOT)
    assert dict(actual._reports) == expected
    assert actual._history is bool(history)
    assert actual._lexical is (history == "lexical")
    assert actual.application_turns_reserved == 0
    assert actual.interaction_scope == ("dialogue_tools" if reports else "dialogue")
    assert setup.main(["enroll", *args, *ENROLL]) != 0
    assert output.read_bytes() == body
    assert sessions == [(k, ["start", "account", "close"]) for k in (None, key)]
    lines = capsys.readouterr().out
    assert key not in lines and str(private) not in lines


@pytest.mark.parametrize("action", ["prepare", "connect", "resume"])
def test_setup_has_no_scopes_before_enrollment(lab, action):
    private, args, calls = lab
    assert setup.main([action, *args, "--history", "lexical",
                       "--acknowledge-history-egress"]) != 0
    assert not calls and not (private / "codex-native").exists()



@pytest.mark.parametrize("extra", [
    ["--history", "recent"], ["--report", "documentation"],
    ["--acknowledge-history-egress"], ["--acknowledge-report-egress"],
    ["--history", "recent", "--history", "lexical", "--acknowledge-history-egress"],
    ["--report", "other", "--acknowledge-report-egress"],
    ["--report", "documentation", "--report", "documentation", "--acknowledge-report-egress"],
    ["--report", "documentation", "--acknowledge-report-egress"],  # missing file
])
def test_invalid_scope_cannot_start_session(lab, monkeypatch, extra):
    private, args, _ = lab
    sessions = fake_sessions(monkeypatch, ["b" * 64, "b" * 64])
    assert setup.main(["prepare", *args]) == 0
    assert setup.main(["connect", *args]) == 0
    assert setup.main(["enroll", *args, *ENROLL, *extra]) != 0
    assert len(sessions) == 1
    assert not (private / "conversation-v2.json").exists()


@pytest.mark.parametrize("case", ["empty", "oversize", "directory", "changed", "other_account"])
def test_report_identity_and_account_checked_before_profile(lab, monkeypatch, case):
    private, args, _ = lab
    folder = private / "jarvis-reports"
    folder.mkdir()
    slot = folder / "documentation.txt"
    if case == "directory":
        slot.mkdir()
    else:
        slot.write_bytes({"empty": b"", "oversize": b"x" * 8193}.get(case, b"synthetic"))
    key = "f" * 64
    sessions = fake_sessions(monkeypatch, [key, "a" * 64 if case == "other_account" else key])
    assert setup.main(["prepare", *args]) == 0
    assert setup.main(["connect", *args]) == 0
    account = setup._verified_account

    def verify(*a, **kw):
        result = account(*a, **kw)
        if case == "changed":
            slot.write_bytes(b"changed while confirming")
        return result

    monkeypatch.setattr(setup, "_verified_account", verify)
    assert setup.main(["enroll", *args, *ENROLL, "--report", "documentation",
                       "--acknowledge-report-egress"]) != 0
    assert not (private / "conversation-v2.json").exists()
    assert len(sessions) == (2 if case in {"changed", "other_account"} else 1)


@pytest.mark.parametrize("existing", [True, False])
def test_first_link_confirms_current_identity_and_reopens_without_inference(
        lab, monkeypatch, capsys, existing):
    private, args, fake = lab
    assert setup.main(["prepare", *args]) == 0
    binding = "c" * 64
    sessions = fake_sessions(monkeypatch, ([] if existing else [None]) + [binding] * 3)
    assert setup.main(["connect", *args, *CONNECT]) == 0
    expected = [] if existing else ["login", "account"]
    assert sessions == [(None, ["start", "account", *expected, "close"])]
    output = private / "conversation-v2.json"
    assert not fake and not output.exists()
    assert setup.main(["enroll", *args, *ENROLL]) == 0
    profile = load_native_conversation_profile(output, setup.ROOT)
    assert profile._account == binding and profile._maximum == 4
    assert profile.interaction_scope == "dialogue" and not profile._history and not profile._reports
    assert profile.application_turns_reserved == 0
    assert sessions[1:] == [(binding, ["start", "account", "close"])]
    assert setup.main(["enroll", *args, *ENROLL]) != 0
    assert len(sessions) == 2 and binding not in capsys.readouterr().out


@pytest.mark.parametrize("failure", ["switched", "cleanup", "signedout", "marker"])
def test_account_changes_cleanup_failure_or_expiry_never_write_profile(lab, monkeypatch, failure):
    private, args, _ = lab
    assert setup.main(["prepare", *args]) == 0
    fake_sessions(monkeypatch, ["a" * 64])
    assert setup.main(["connect", *args, *CONNECT]) == 0
    if failure == "marker":
        (transport._PROFILE / transport._MARKER).write_bytes(b"changed")
    values = ["a" * 64] * 2
    if failure == "signedout":
        values[0] = None
    if failure == "switched":
        values[0] = "b" * 64
    sessions = fake_sessions(monkeypatch, values, cleanup=failure != "cleanup")
    assert setup.main(["enroll", *args, *ENROLL]) != 0
    assert not (private / "conversation-v2.json").exists()
    assert all("login" not in events for _, events in sessions)
    if failure == "marker":
        assert not sessions


@pytest.mark.parametrize("case", ["catalog", "exe", "root", "existing", "runtime", "onedrive",
                                  "auth", "confirm", "git", "before", "duplicate"])
def test_unsafe_setup_is_inert(lab, monkeypatch, case):
    private, args, calls = lab
    if case in {"catalog", "exe"}:
        (private / ("catalog.json" if case == "catalog" else "codex.exe")).write_bytes(b"bad")
    if case in {"root", "onedrive"}:
        child = private / ("OneDrive" if case == "onedrive" else "other")
        if case == "onedrive":
            child.mkdir()
        monkeypatch.setattr(transport, "_PROFILE", child / "codex-native")
    if case == "existing":
        transport._PROFILE.mkdir()
    if case == "runtime":
        (private / "codex-setup-runtime").mkdir()
    if case == "auth":
        args[-1] = str(private / "auth.json")
    if case == "confirm":
        args.remove("--confirm-private-directory")
    if case == "git":
        (private / ".git").mkdir()
    if case == "duplicate":
        args.extend(args[-2:])
    if case == "before":
        assert setup.main(["enroll", *args, *ENROLL]) != 0
    else:
        assert setup.main(["prepare", *args]) != 0
    assert not calls and not (transport._PROFILE / transport._MARKER).exists()


def test_pending_resume_across_native_pipes_no_real_login(lab, monkeypatch, capsys):
    import webbrowser

    from test_codex_native_session import OwnedProcesses, logged

    private, args, _ = lab
    peer = OwnedProcesses(private, "normal")
    opened = []
    monkeypatch.setattr(webbrowser, "open", lambda url, **kwargs: not opened.append(url))
    monkeypatch.setattr(transport, "NativeSession",
                        lambda *a, **kw: _REAL_SESSION(*a, **kw, process_factory=peer))
    assert setup.main(["prepare", *args]) == 0
    assert setup.main(["connect", *args]) == 0
    proof = private / "codex-pairing-pending.json"
    original = proof.read_bytes()
    peer.mode = "login-normal"
    assert setup.main(["resume", *args]) != 0
    assert not opened
    assert setup.main(["resume", *args, *CONNECT]) == 0
    assert len(opened) == 1
    assert proof.read_bytes() == original
    assert not (private / "conversation-v2.json").exists()
    assert [row["method"] for row in logged(peer)] == [
        "initialize", "initialized", "account/read",
    ] * 3 + ["account/login/start", "account/read"]
    assert len(peer.children) == 3 and all(child.poll() is not None for child in peer.children)
    assert list((private / "codex-setup-runtime").iterdir()) == []
    assert opened[0] not in capsys.readouterr().out


def test_pair_across_native_pipes_without_turns_or_credentials(lab, monkeypatch, capsys):
    from test_codex_native_session import OwnedProcesses, logged

    private, args, _ = lab
    peer = OwnedProcesses(private, "normal")
    sessions = []

    def native(*args, **options):
        session = _REAL_SESSION(*args, **options, process_factory=peer)
        sessions.append(session)
        return session

    monkeypatch.setattr(transport, "NativeSession", native)
    assert setup.main(["prepare", *args]) == 0 and sessions == []
    assert setup.main(["connect", *args]) == 0
    assert setup.main(["enroll", *args, *ENROLL]) == 0
    assert [row["method"] for row in logged(peer)] == [
        "initialize", "initialized", "account/read",
    ] * 2
    assert len(sessions) == len(peer.children) == 2
    assert all(s.snapshot()["cleanup_confirmed"] for s in sessions)
    assert all(child.poll() is not None for child in peer.children)
    assert not (transport._PROFILE / "auth.json").exists()
    assert list((private / "codex-setup-runtime").iterdir()) == []
    result = private / "conversation-v2.json"
    assert "@example.invalid" not in result.read_text(encoding="ascii") + capsys.readouterr().out
    assert load_native_conversation_profile(result, setup.ROOT).application_turns_reserved == 0
