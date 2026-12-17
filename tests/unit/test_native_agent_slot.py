"""Two fixed native slots. Only synthetic files, Python pipe peer and no model turns."""

import json
from pathlib import Path
from types import SimpleNamespace

import inference_service.codex_native_app_server_transport as native
import pytest
from test_codex_native_session import OwnedProcesses, logged, payload
from test_native_setup import _REAL_SESSION, ENROLL
from test_native_setup import lab as lab

from apps.jarvis_api.native_conversation_profile import load_native_conversation_profile
from apps.jarvis_console import native_setup as setup


@pytest.fixture
def slots(lab):
    root, primary, calls = lab
    agent = root / "agent"
    agent.mkdir()
    catalog = agent / "catalog.json"
    catalog.write_bytes((root / "catalog.json").read_bytes())
    secondary = [*primary[:-1], str(catalog), "--agent-slot"]
    return root, primary, secondary, calls


def test_setup_two_independent_slots_through_account_only_pipes(slots, monkeypatch, capsys):
    root, primary, secondary, _ = slots
    agent = root / "agent"
    peer = OwnedProcesses(root, "normal")
    monkeypatch.setattr(native, "NativeSession",
                        lambda *a, **kw: _REAL_SESSION(*a, **kw, process_factory=peer))
    assert setup.main(["prepare", *primary]) == setup.main(["prepare", *secondary]) == 0
    assert not peer.children
    for args in (primary, secondary):
        assert setup.main(["connect", *args]) == 0
    pending = "codex-pairing-pending.json"
    primary_receipt = (root / pending).read_bytes()
    assert setup.main(["resume", *secondary]) == 0
    report = agent / "jarvis-reports" / "documentation.txt"
    report.parent.mkdir()
    report.write_bytes(b"private-synthetic-only")
    assert setup.main(["enroll", *secondary, *ENROLL, "--report", "documentation",
                       "--acknowledge-report-egress"]) == 0
    assert (root / pending).read_bytes() == primary_receipt
    output = "conversation-v2.json"
    assert not (root / output).exists()
    assert setup.main(["enroll", *primary, *ENROLL]) == 0
    assert setup.main(["enroll", *secondary, *ENROLL]) == 4
    a, b = [json.loads((folder / output).read_bytes()) for folder in (root, agent)]
    assert "native_slot" not in a and not a["reports"]
    assert b["native_slot"] == "agent" and b["reports"] == {"documentation": str(report)}
    assert b["account_binding_sha256"] != a["account_binding_sha256"]
    personal = load_native_conversation_profile(root / output, setup.ROOT)
    second = load_native_conversation_profile(agent / output, setup.ROOT, native_slot="agent")
    assert second.model_ref != personal.model_ref
    assert dict(second._reports) == {"documentation": report}
    assert second.application_turns_reserved == personal.application_turns_reserved == 0
    with pytest.raises(ValueError):
        load_native_conversation_profile(agent / output, setup.ROOT)
    with pytest.raises(ValueError):
        load_native_conversation_profile(root / output, setup.ROOT, native_slot="agent")
    assert [item["method"] for item in logged(peer)] == [
        "initialize", "initialized", "account/read",
    ] * 5
    for (_, options), folder in zip(peer.options, (root, agent, agent, agent, root), strict=True):
        profile = folder / "codex-native"
        assert Path(options["env"]["CODEX_HOME"]) == profile
        assert Path(options["env"]["USERPROFILE"]) == profile
        assert Path(options["env"]["LOCALAPPDATA"]).is_relative_to(profile)
        assert Path(options["cwd"]).parent.parent == folder / "codex-setup-runtime"
    assert all(child.poll() is not None for child in peer.children)
    assert not list((agent / "codex-setup-runtime").iterdir())
    out = capsys.readouterr().out
    private = (a["account_binding_sha256"], b["account_binding_sha256"], str(root),
               "private-synthetic-only")
    assert all(item not in out for item in private)


def test_wrong_catalog_or_repeated_switch_is_refused_before_setup(slots):
    root, primary, secondary, calls = slots
    for args in ([*primary, "--agent-slot"], secondary[:-1], [*secondary, "--agent-slot"]):
        assert setup.main(["prepare", *args]) == 4
    assert not calls
    assert not (root / "codex-native").exists()
    assert not (root / "agent" / "codex-native").exists()


def test_copied_primary_receipt_cannot_resume_or_enroll_agent(slots, monkeypatch):
    root, primary, secondary, _ = slots
    peer = OwnedProcesses(root, "normal")
    monkeypatch.setattr(native, "NativeSession",
                        lambda *a, **kw: _REAL_SESSION(*a, **kw, process_factory=peer))
    for args in (primary, secondary):
        assert setup.main(["prepare", *args]) == 0
    assert setup.main(["connect", *primary]) == 0
    receipt = "codex-pairing-pending.json"
    (root / "agent" / receipt).write_bytes((root / receipt).read_bytes())
    assert setup.main(["resume", *secondary]) == 4
    assert setup.main(["enroll", *secondary, *ENROLL]) == 4
    assert len(peer.children) == 1 and not (root / "agent" / "conversation-v2.json").exists()


@pytest.mark.parametrize("slot", ["primary", "agent"])
@pytest.mark.parametrize("wrong", ["profile", "runtime", "catalog", "marker", "mutated", None])
def test_transport_validates_slot_before_launch(slots, slot, wrong):
    root, primary, secondary, _ = slots
    for args in (primary, secondary):
        assert setup.main(["prepare", *args]) == 0
    folder, other = (root, root / "agent") if slot == "primary" else (root / "agent", root)
    profile = (other if wrong == "profile" else folder) / "codex-native"
    runtime = (other if wrong == "runtime" else folder) / "codex-setup-runtime"
    catalog = (other if wrong == "catalog" else folder) / "catalog.json"
    if wrong == "marker":
        other_marker = other / "codex-native" / native._MARKER
        (profile / native._MARKER).write_bytes(other_marker.read_bytes())
    session = _REAL_SESSION(root / "codex.exe", profile, runtime, catalog, authorized=True,
                            native_slot=slot)
    if wrong == "mutated":
        session._native_slot = "primary" if slot == "agent" else "agent"
    if wrong:
        with pytest.raises(native.CodexAppServerTransportError, match="codex_unsafe_config"):
            session._fence()
            session._validate_profile()
    else:
        assert session._validate_profile() == (runtime.resolve(), catalog.read_bytes())
    assert session.snapshot()["native_turns_started"] == 0
    assert not list(runtime.iterdir())


@pytest.mark.parametrize("slot", [None, True, 1, "secondary", "../agent", "agent "])
def test_slot_is_a_closed_host_option(slots, slot):
    root, _, _, _ = slots
    with pytest.raises(ValueError, match="invalid_codex_native_options"):
        _REAL_SESSION(root, root, root, root, native_slot=slot)


@pytest.mark.parametrize("issue", ["shared", "directory", "symlink", "reparse", "denied", "late"])
def test_slot_checks_auth_metadata_only_before_start_and_on_recheck(slots, monkeypatch, issue):
    root, _, secondary, _ = slots
    assert setup.main(["prepare", *secondary]) == 0
    folder = root / "agent"
    profile = folder / "codex-native"
    auth = profile / "auth.json"
    auth.write_bytes(b"synthetic-never-open")
    session = _REAL_SESSION(root / "codex.exe", profile, folder / "codex-setup-runtime",
                            folder / "catalog.json", authorized=True, native_slot="agent")
    original_stat, original_open = Path.lstat, Path.open

    def forbidden_read(path, *args, **kwargs):
        assert path != auth
        return original_open(path, *args, **kwargs)

    def metadata(path, *args, **kwargs):
        if path != auth:
            return original_stat(path, *args, **kwargs)
        if issue == "denied":
            raise PermissionError
        return SimpleNamespace(
            st_mode={"directory": 0o040000, "symlink": 0o120000}.get(issue, 0o100000),
            st_file_attributes=0x400 if issue == "reparse" else 0,
            st_nlink=2 if issue in ("shared", "late") else 1,
        )

    monkeypatch.setattr(Path, "open", forbidden_read)
    if issue == "late":
        session._validate_profile()
    monkeypatch.setattr(Path, "lstat", metadata)
    with pytest.raises(native.CodexAppServerTransportError, match="codex_unsafe_config"):
        if issue == "late":
            session._fence()
        else:
            session._validate_profile()
    assert not session.snapshot()["native_turns_started"]


def test_agent_slot_without_enrollment_cannot_propose(slots):
    root, _, secondary, _ = slots
    assert setup.main(["prepare", *secondary]) == 0
    agent = root / "agent"
    peer = OwnedProcesses(root, "normal")
    session = _REAL_SESSION(root / "codex.exe", agent / "codex-native",
                            agent / "codex-setup-runtime", agent / "catalog.json",
                            authorized=True, native_slot="agent", process_factory=peer)
    try:
        session.start()
        with pytest.raises(native.CodexAppServerTransportError, match="codex_not_authorized"):
            session.propose(payload(), timeout_seconds=3)
        assert not session.snapshot()["native_turns_started"]
    finally:
        session.close()
