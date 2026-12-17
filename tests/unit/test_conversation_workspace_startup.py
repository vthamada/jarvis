"""Explicit workspace startup composes only trusted host-selected collaborators."""

import sys
from types import SimpleNamespace

import pytest

from apps.jarvis_api import __main__ as startup


@pytest.fixture
def workspace_startup(tmp_path, monkeypatch):
    from apps.jarvis_api import analysis_service, local_server

    state = SimpleNamespace(path=tmp_path / "private-selected-workspace", created=[], closed=[],
                            services=[], served=[], worker_live=False, workspace_error=None,
                            service_error=None)

    class Workspace:
        def __init__(self, path, *, authorized=False):
            state.created.append((self, path, authorized))
            if state.workspace_error:
                raise state.workspace_error
            self.runtime_dir = path / "core"

        def close(self):
            state.closed.append("workspace")

    class Service:
        def __init__(self, runtime, **options):
            state.services.append((self, runtime, options))
            if state.service_error:
                raise state.service_error
            self._worker = SimpleNamespace(is_alive=lambda: state.worker_live)

        def close(self):
            state.closed.append("service")

    def serve():
        state.served.append(True)
        raise KeyboardInterrupt

    server = SimpleNamespace(server_port=12345, serve_forever=serve,
                             server_close=lambda: state.closed.append("server"),
                             auth=SimpleNamespace(pairing_secret="synthetic-unused-pairing",
                                                  close=lambda: state.closed.append("auth")))
    module = SimpleNamespace(ConversationWorkspace=Workspace)
    monkeypatch.setitem(sys.modules, "apps.jarvis_api.conversation_workspace", module)
    monkeypatch.setattr(analysis_service, "AnalysisService", Service)
    monkeypatch.setattr(local_server, "create_server", lambda *_args, **_kwargs: server)
    monkeypatch.setattr(startup, "create_owned_runtime",
                        lambda: pytest.fail("fresh runtime opened"))
    return state


def test_workspace_without_authorization_does_not_open_runtime(workspace_startup, capsys):
    state = workspace_startup
    assert startup.main(["--conversation-workspace", str(state.path)]) == 2
    assert state.created == state.services == state.served == state.closed == []
    assert capsys.readouterr().err == "local_web_authorization_required\n"


def test_relative_workspace_refused_before_private_loader_or_io(workspace_startup, capsys):
    state = workspace_startup
    assert startup.main(["--authorized", "--conversation-workspace", "relative-private"]) == 2
    assert state.created == state.services == state.served == state.closed == []
    assert capsys.readouterr().err == "invalid_local_web_options\n"


def test_workspace_passes_same_runtime_and_metadata_owner_without_importing_profiles(
    workspace_startup, capsys,
):
    state = workspace_startup
    assert startup.main(["--authorized", "--conversation-workspace", str(state.path)]) == 0
    selected, path, authorized = state.created[0]
    assert path == state.path and authorized is True
    assert state.services[0][1:] == (state.path / "core", {"conversation_workspace": selected})
    assert state.served == [True]
    assert state.closed == ["auth", "service", "server", "workspace"]
    output = capsys.readouterr()
    assert not output.err and str(state.path) not in output.out
    assert "Conversation workspace:" in output.out and "fresh pairing" in output.out
    assert "Native conversation: disabled." in output.out
    assert "Generative complement: disabled." in output.out
    assert not state.path.exists()


def test_workspace_lock_is_retained_while_worker_is_live(workspace_startup):
    state = workspace_startup
    state.worker_live = True
    assert startup.main(["--authorized", "--conversation-workspace", str(state.path)]) == 0
    assert state.closed == ["auth", "service", "server"]


@pytest.mark.parametrize("failure", ["workspace_error", "service_error"])
def test_workspace_startup_failure_closes_only_acquired_owner_and_sanitizes_diagnostic(
    workspace_startup, capsys, failure,
):
    state = workspace_startup
    setattr(state, failure, RuntimeError("private-path-and-error-must-not-leak"))
    assert startup.main(["--authorized", "--conversation-workspace", str(state.path)]) == 2
    assert state.served == []
    assert state.closed == (["workspace"] if failure == "service_error" else [])
    output = capsys.readouterr()
    assert output.err == "local_web_startup_or_runtime_refused\n"
    assert "private-path" not in output.err + output.out
