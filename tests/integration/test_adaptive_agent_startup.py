"""Host-only adaptive agent opt-in; no provider calls, accounts or real listener at CLI."""

from types import SimpleNamespace

import pytest
from test_local_agent_startup import options
from test_local_web_http import request
from test_local_web_http import running as running
from test_studio_agent_startup import native

from apps.jarvis_api import __main__ as startup
from apps.jarvis_api import analysis_service, local_server

SWITCH = "--enable-adaptive-agents"
OFF = b'data-adaptive-agents="false"'
ON = b'data-adaptive-agents="true"'


@pytest.mark.parametrize("enabled", [False, True])
def test_agent_option_is_forwarded_only_by_explicit_host_selection(
    tmp_path, monkeypatch, enabled,
):
    args = options(tmp_path) + ["--enable-local-dialogue", "--enable-adaptive-dialogue"]
    if enabled:
        args.append(SWITCH)
    received = []
    constructor = analysis_service.AnalysisService

    def capture(runtime, **kwargs):
        received.append(kwargs)
        return constructor(runtime, **kwargs)

    def listener(service, port, **kwargs):
        assert service.adaptive_dialogue_enabled is True
        assert service.adaptive_agents_enabled is enabled
        assert service.agent_profiles_enabled is True
        assert service._conversation_profile.application_turns_reserved == 0
        return SimpleNamespace(auth=SimpleNamespace(pairing_secret="demo", close=lambda: None),
                               server_port=0, serve_forever=lambda: None, server_close=lambda: None)

    monkeypatch.setattr(analysis_service, "AnalysisService", capture)
    monkeypatch.setattr(local_server, "create_server", listener)
    assert startup.main(args) == 0
    passed, = received
    if enabled:
        assert passed["adaptive_agents"] is True
    else:
        assert "adaptive_agents" not in passed


@pytest.mark.parametrize("missing", ["--agent-profiles", "--enable-adaptive-dialogue"])
def test_adaptive_agents_require_both_switches_before_workspace_or_listener(
    tmp_path, monkeypatch, missing, capsys,
):
    args = ["--authorized", "--conversation-workspace", str(tmp_path / "workspace"),
            "--agent-profiles", "--enable-adaptive-dialogue", SWITCH]
    args += native(tmp_path, monkeypatch, "dialogue_tools")
    args.remove(missing)
    monkeypatch.setattr(local_server, "create_server", lambda *a, **kw: pytest.fail("listener"))
    assert startup.main(args) == 2
    assert capsys.readouterr().err == "invalid_local_web_options\n"
    assert not (tmp_path / "workspace").exists()


@pytest.mark.parametrize(("dialogue", "agents", "enabled"), [
    (True, True, True), (True, False, False), (False, True, False), (False, False, False),
    (True, 1, False), ("true", True, False),
])
def test_index_announces_adaptive_agents_only_with_both_host_booleans(
    running, dialogue, agents, enabled,
):
    service = running["service"]
    service.adaptive_dialogue_enabled = dialogue
    service.adaptive_agents_enabled = agents
    code, headers, page = request(running, path="/", headers={"X-Jarvis-Adaptive-Agents": "1"})
    assert code == 200 and headers["Cache-Control"] == "no-store"
    assert page.count(ON) == int(enabled) and page.count(OFF) == int(not enabled)
    assert (b'data-adaptive-dialogue="true"' in page) is (dialogue is True)
    assert not service.calls


@pytest.mark.parametrize("markers", [b"", OFF + b" " + OFF])
def test_enabled_host_refuses_missing_or_ambiguous_index_marker(
    running, tmp_path, monkeypatch, markers,
):
    service = running["service"]
    service.adaptive_dialogue_enabled = service.adaptive_agents_enabled = True
    (tmp_path / "live-index.html").write_bytes(b'data-adaptive-dialogue="false" ' + markers)
    monkeypatch.setattr(local_server, "ASSET_ROOT", tmp_path)
    assert request(running, path="/")[0] == 503
    assert not service.calls
