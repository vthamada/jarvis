"""HTTP -> composed account check -> stdio peer. No real browser or account."""
from pathlib import Path

import inference_service.codex_native_app_server_transport as native
import pytest
from test_local_web_http import pair
from test_local_web_http import running as running
from test_native_account_http import STATUS, challenge, post

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.native_conversation_profile import load_native_conversation_profile
from apps.jarvis_console import native_account, native_setup
from tests.unit.test_codex_native_session import OwnedProcesses, logged
from tests.unit.test_native_setup import _REAL_SESSION, ENROLL
from tests.unit.test_native_setup import lab as lab


@pytest.fixture
def paired_profiles(lab, monkeypatch):
    root, primary, _ = lab
    agent = root / "agent"
    agent.mkdir()
    catalog = agent / "catalog.json"
    catalog.write_bytes((root / "catalog.json").read_bytes())
    secondary = [*primary[:-1], str(catalog), "--agent-slot"]
    peer = OwnedProcesses(root, "normal")
    opened = []
    monkeypatch.setattr(native, "NativeSession",
                        lambda *a, **kw: _REAL_SESSION(*a, **kw, process_factory=peer))
    monkeypatch.setattr(native_account.webbrowser, "open", lambda url, **kw: not opened.append(url))
    for args in (primary, secondary):
        assert native_setup.main(["prepare", *args]) == 0
        assert native_setup.main(["connect", *args]) == 0
        assert native_setup.main(["enroll", *args, *ENROLL]) == 0
    assert not opened
    profile, extra = [
        load_native_conversation_profile(folder / "conversation-v2.json", native_setup.ROOT,
                                         native_slot=slot)
        for folder, slot in ((root, "primary"), (agent, "agent"))
    ]
    workspace = ConversationWorkspace(root / "workspace", authorized=True)
    service = AnalysisService(
        workspace.runtime_dir, conversation_workspace=workspace, enable_agent_profiles=True,
        conversation_profile=profile, native_agent_profile=extra, enable_native_accounts=True,
    )
    try:
        yield service, peer, opened
    finally:
        service.close()
    assert all(p.application_turns_reserved == 0 for p in (profile, extra))
    assert all(child.poll() is not None for child in peer.children)
    records = logged(peer)
    assert {row["method"] for row in records} <= {
        "initialize", "initialized", "account/read", "account/login/start",
    }
    assert all(row["params"] == {"refreshToken": False} for row in records
               if row["method"] == "account/read")


def test_web_reuses_first_session_and_signs_in_only_on_confirmed_secondary(
    running, paired_profiles,
):
    service, peer, opened = paired_profiles
    running["server"].analysis_service = service
    initial = len(peer.children)
    pair(running)
    expected = (200, {"status": "authenticated"})
    assert post(running, dict(STATUS, model_ref="default")) == expected
    assert len(peer.children) == initial + 1 and not opened
    peer.mode = "login-normal"
    confirm = challenge(running)
    assert len(peer.children) == initial + 2 and not opened
    assert post(running, confirm) == expected
    assert len(opened) == 1
    assert post(running, confirm)[0] == 403
    assert len(peer.children) == initial + 3 and len(opened) == 1
    assert [Path(opts["env"]["CODEX_HOME"]).parent for _, opts in peer.options[initial:]] == [
        peer.root, peer.root / "agent", peer.root / "agent",
    ]
    assert [row["method"] for row in logged(peer)].count("account/login/start") == 1
