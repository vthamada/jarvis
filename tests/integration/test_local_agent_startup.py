"""Exercise CLI composition up to the loopback listener, without accounts or inference."""

from types import SimpleNamespace

import pytest
from test_durable_conversation_service import identity
from test_local_dialogue_tools_web import configured

from apps.jarvis_api import __main__ as startup
from apps.jarvis_api import local_server, native_conversation_profile


def options(tmp_path):
    return ["--authorized", "--conversation-workspace", str(tmp_path / "workspace"),
            "--agent-profiles", "--enable-local-agents", "--acknowledge-local-egress",
            "--local-turns", "5", "--local-report", "documents", str(tmp_path / "local.txt")]


@pytest.mark.parametrize("mixed", [True, False])
def test_explicit_host_catalog_no_account_or_network(tmp_path, monkeypatch, capsys, mixed):
    args = options(tmp_path)
    unused, native, peer, factories = configured(tmp_path / "native")
    unused.close()
    if mixed:
        args.extend(["--enable-native-conversation", "--native-conversation-profile",
                     str(tmp_path / "fixture.json")])
        monkeypatch.setattr(native_conversation_profile, "load_native_conversation_profile",
                            lambda *_: native)
    else:
        args.extend(["--enable-local-dialogue", "--enable-adaptive-dialogue"])
    captured = []

    def before_listen(service, port, **kwargs):
        owner = identity("e")
        snapshot = service.agent_profiles(owner)
        captured.append([m["model_ref"] for m in snapshot["models"]])
        assert service.local_dialogue_enabled is not mixed
        if not mixed:
            assert service._agent_profile("ollama-qwen") is service._conversation_profile
        return SimpleNamespace(auth=SimpleNamespace(pairing_secret="demo", close=lambda: None),
                               server_port=0, serve_forever=lambda: None, server_close=lambda: None)

    monkeypatch.setattr(local_server, "create_server", before_listen)
    assert startup.main(args) == 0
    assert captured == [["default", "ollama-qwen"] if mixed else ["ollama-qwen"]]
    assert not peer.payloads and not factories
    assert "local.txt" not in capsys.readouterr().out


@pytest.mark.parametrize("missing", [
    "--enable-local-agents", "--agent-profiles", "--acknowledge-local-egress",
    "--enable-local-dialogue", "--enable-adaptive-dialogue",
])
def test_no_implicit_local_agents(tmp_path, missing):
    args = options(tmp_path) + ["--enable-local-dialogue", "--enable-adaptive-dialogue"]
    args.remove(missing)
    assert startup.main(args) == 2
    assert not (tmp_path / "workspace").exists()
