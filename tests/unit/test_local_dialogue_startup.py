"""The host, not the browser, chooses the local inference destination and limits."""
from types import SimpleNamespace

import pytest

from apps.jarvis_api import __main__ as server


def args(tmp_path):
    return ["--authorized", "--enable-local-dialogue", "--enable-adaptive-dialogue",
            "--acknowledge-local-egress", "--local-turns", "6",
            "--local-report", "docs", str(tmp_path / "source.txt")]


@pytest.mark.parametrize("option", [
    "--enable-local-dialogue", "--enable-adaptive-dialogue",
    "--acknowledge-local-egress", "--enable-generative", "--agent-profiles",
    "--enable-native-conversation", "duplicate", "relative",
])
def test_refuse_bad_combinations_before_runtime(tmp_path, monkeypatch, option):
    values = args(tmp_path)
    if option in values:
        values.remove(option)
    elif option == "duplicate":
        values.extend(values[-3:])
    elif option == "relative":
        values[-1] = "relative.txt"
    else:
        values.append(option)
    monkeypatch.setattr(server, "create_owned_runtime", lambda: pytest.fail("runtime IO"))
    assert server.main(values) == 2


def test_opt_in_startup_no_network_no_credential(tmp_path, monkeypatch, capsys):
    from apps.jarvis_api import local_server

    captured = []

    def stub(service, port, **options):
        captured.append((service.local_dialogue_enabled, service.adaptive_dialogue_enabled))
        return SimpleNamespace(auth=SimpleNamespace(pairing_secret="demo", close=lambda: None),
                               server_port=0, serve_forever=lambda: None, server_close=lambda: None)

    runtime = tmp_path / "runtime"
    runtime.mkdir()
    monkeypatch.setattr(server, "create_owned_runtime", lambda: runtime)
    monkeypatch.setattr(local_server, "create_server", stub)
    assert server.main(args(tmp_path)) == 0
    assert captured == [(True, True)]
    output = capsys.readouterr().out
    assert "Qwen local" in output and "Native dialogue with tools" not in output
    assert "source.txt" not in output
