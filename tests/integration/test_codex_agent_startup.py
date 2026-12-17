"""New slot activation through the CLI, with no account or network."""
from types import SimpleNamespace

import pytest
from test_agent_codex_slot import native
from test_durable_conversation_service import identity
from test_local_agent_startup import options
from test_local_dialogue_tools_web import NativeMixedPeer

from apps.jarvis_api import __main__ as startup
from apps.jarvis_api import local_server, native_conversation_profile

SLOT, ACK = "--native-agent-profile", "--acknowledge-native-agent-egress"


def test_only_host_can_add_chatgpt_to_local_personal_chat(tmp_path, monkeypatch, capsys):
    peer = NativeMixedPeer()
    second = native(tmp_path, peer, agent=True, account="b")
    loaded, seen = [], []
    config = tmp_path / "no-secret.json"

    def load(path, root, *, native_slot):
        loaded.append((path, native_slot))
        return second

    def listen(service, port, **kwargs):
        seen.append(service.agent_profiles(identity("c"), include_destinations=True))
        return SimpleNamespace(server_port=0, serve_forever=lambda: None, server_close=lambda: None,
                               auth=SimpleNamespace(pairing_secret="test", close=lambda: None))

    monkeypatch.setattr(native_conversation_profile, "load_native_conversation_profile", load)
    monkeypatch.setattr(local_server, "create_server", listen)
    args = options(tmp_path) + ["--enable-local-dialogue", "--enable-adaptive-dialogue"]
    assert startup.main(args + [SLOT, str(config), ACK]) == 0
    assert loaded == [(config, "agent")]
    assert [row["model_ref"] for row in seen[0]["models"]] == ["ollama-qwen", "codex-agent"]
    assert not peer.payloads and second.application_turns_reserved == 0
    banner = capsys.readouterr().out
    assert "Codex agent" in banner and str(config) not in banner and second._account not in banner


@pytest.mark.parametrize("extra", [[ACK], [SLOT, "profile"], [SLOT, "p", SLOT, "other", ACK]])
def test_incomplete_agent_switch_never_opens_workspace(tmp_path, extra):
    args = options(tmp_path) + ["--enable-local-dialogue", "--enable-adaptive-dialogue"]
    assert startup.main(args + extra) == 2
    assert not (tmp_path / "workspace").exists()
