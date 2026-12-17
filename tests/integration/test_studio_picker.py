"""Exercise interactive Studio selection through real local profiles and durable workspaces."""

import http.client
import socket
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from inference_service import codex_native_app_server_transport as native
from test_agent_provider_routes import create
from test_durable_conversation_service import identity

from apps.jarvis_api import __main__ as api
from apps.jarvis_api import local_server
from apps.jarvis_api.local_conversation_profile import LocalConversationProfile
from apps.jarvis_api.native_conversation_profile import NativeConversationProfile
from apps.jarvis_console import launch_jarvis, native_account, studio_picker

ALPHA, BETA = "example/alpha", "example/beta"


def test_loopback_catalog_is_a_single_unauthenticated_read(monkeypatch, capsys):
    requests = []

    class Catalog(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            requests.append((self.path, self.headers.get("Authorization"),
                             self.headers.get("Cookie"), self.headers.get("Content-Length")))
            response = (b'{"models":[{"key":"example/alpha","type":"llm",'
                        b'"loaded_instances":[{"id":"example/alpha"}],"description":"private"},'
                        b'{"key":"example/beta","type":"llm","loaded_instances":[]}]}')
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

    connect = http.client.HTTPConnection
    with HTTPServer(("127.0.0.1", 0), Catalog) as test_server:
        def isolated(host, port, *, timeout):
            assert host == "127.0.0.1" and port == 1234
            return connect(host, test_server.server_port, timeout=timeout)

        monkeypatch.setattr(http.client, "HTTPConnection", isolated)
        worker = Thread(target=test_server.serve_forever, args=(0.05,), daemon=True)
        worker.start()
        try:
            answers = iter(["s", "1"])
            monkeypatch.setattr("builtins.input", lambda _: next(answers))
            assert studio_picker.select_model() == ALPHA
        finally:
            test_server.shutdown()
            worker.join(2)
        assert not worker.is_alive()
    assert requests == [("/api/v1/models", None, None, None)]
    streams = capsys.readouterr()
    assert ALPHA in streams.out and BETA not in streams.out
    assert "private" not in streams.out + streams.err


@pytest.fixture
def menu(tmp_path, monkeypatch):
    private = tmp_path / "private"
    private.mkdir()

    def forbidden(*args, **kwargs):
        pytest.fail("no real sockets, accounts, browser, provider or ephemeral runtime")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "bind", forbidden)
    monkeypatch.setattr(native, "_PROFILE", private / "codex-native")
    monkeypatch.setattr(native.NativeSession, "start", forbidden)
    monkeypatch.setattr(native_account, "check_profile", forbidden)
    monkeypatch.setattr(native_account.webbrowser, "open", forbidden)
    monkeypatch.setattr(NativeConversationProfile, "_provider", forbidden)
    monkeypatch.setattr(LocalConversationProfile, "_provider", forbidden)
    monkeypatch.setattr(api, "create_owned_runtime", forbidden)
    monkeypatch.setattr(local_server, "create_server", forbidden)
    monkeypatch.setattr(launch_jarvis, "_private", lambda _options: private)
    preflight = Mock(return_value=None)
    monkeypatch.setattr(launch_jarvis, "_check_qwen", preflight)
    answers, lookups = [], []

    def catalog():
        lookups.append(tuple(answers))
        return ALPHA, BETA

    monkeypatch.setattr(studio_picker, "loaded_models", catalog)

    def choose(*responses):
        # pytest installs a fresh capture stream between fixture setup and call.
        monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
        monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
        assert sys.stdin.isatty() and sys.stdout.isatty()
        keys = iter(("1", "n", "s", "?", *responses))
        answers.clear()

        def answer(prompt):
            item = next(keys, None)
            if item is None:
                pytest.fail("unexpected extra prompt")
            answers.append(item)
            return item

        monkeypatch.setattr("builtins.input", answer)
        result = launch_jarvis.main(["--menu", "--run"])
        assert next(keys, None) is None
        return result

    return SimpleNamespace(choose=choose, lookups=lookups, preflight=preflight,
                           root=private / "start-workspaces")


def test_declining_catalog_or_final_review_never_opens_workspace(menu):
    assert menu.choose("n") == 2
    assert not menu.lookups
    assert menu.choose("s", "2", "") == 2
    assert menu.lookups == [("1", "n", "s", "?", "s")]
    assert not menu.root.exists()
    menu.preflight.assert_not_called()


def test_disappearing_model_does_not_fall_back_to_a_survivor(menu, monkeypatch):
    catalog = Mock(side_effect=[(ALPHA, BETA), (ALPHA,)])
    monkeypatch.setattr(studio_picker, "loaded_models", catalog)
    assert menu.choose("s", "2", "INICIAR") == 2
    assert catalog.call_count == 2
    assert not menu.root.exists()


def test_number_selects_actual_agent_model_and_keeps_its_workspace_isolated(
    menu, monkeypatch, capsys,
):
    snapshots = []

    def capture(service, port, **options):
        owner = identity("abc"[len(snapshots)])
        qwen = service._agent_profile("ollama-qwen")
        studio = service._agent_profile("lmstudio")
        assert service._conversation_profile is qwen and qwen is not studio
        assert qwen.model == "qwen3:4b-instruct" and not service.native_accounts_enabled
        assert service._native_agent_route is None and not options
        assert studio.model == (BETA, ALPHA, BETA)[len(snapshots)]
        assert service.runtime_dir.parent.parent == menu.root
        assert len(service.runtime_dir.parent.name) == 64
        if not snapshots:
            create(service, owner, "lmstudio")
        data = service.agent_profiles(owner, include_destinations=True)
        assert {d["model_ref"]: d["remaining"] for d in data["destinations"]} == {
            "ollama-qwen": 6, "lmstudio": 6,
        }
        assert qwen.application_turns_reserved == studio.application_turns_reserved == 0
        context = service.agent_context(owner)
        if studio.model == BETA:
            agent, = data["agents"]
            assert context["agent"] == agent and context["conversation_id"]
            assert agent["model_ref"] == "lmstudio"
            assert service._workspace.agent_destination_matches(
                agent["agent_id"], "lmstudio:" + BETA,
            )
            assert not service._workspace.agent_destination_matches(
                agent["agent_id"], "lmstudio:" + ALPHA,
            )
        else:
            assert not data["agents"] and not service.conversation_list(owner)["conversations"]
            assert context["agent"] is None and context["conversation_id"] is None
        snapshots.append((service.runtime_dir, context))
        return SimpleNamespace(server_port=0, serve_forever=lambda: None, server_close=lambda: None,
                               auth=SimpleNamespace(pairing_secret="synthetic", close=lambda: None))

    monkeypatch.setattr(local_server, "create_server", capture)
    for index, number in enumerate(("2", "1", "2"), start=1):
        assert menu.choose("s", number, "INICIAR") == 0
        permitted = ("1", "n", "s", "?", "s")
        assert menu.lookups[-2:] == [permitted, (*permitted, number, "INICIAR")]
        assert len(menu.lookups) == index * 2 and len(snapshots) == index
        assert menu.preflight.call_count == index
    initial, changed, restored = snapshots
    assert initial == restored and changed[0] != initial[0]
    output = capsys.readouterr()
    assert str(menu.root) not in output.out + output.err
