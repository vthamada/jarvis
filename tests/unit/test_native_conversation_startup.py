"""CLI selection before private loader/runtime; no files, sockets, accounts or model.

ART-only preparation for tests/unit/test_native_conversation_startup.py.
Author did not execute tests. Every startup collaborator below is a local fake.
"""

from pathlib import Path
from types import SimpleNamespace

import pytest

from apps.jarvis_api import __main__ as startup
from apps.jarvis_api import native_conversation_profile as native


@pytest.fixture
def seams(tmp_path, monkeypatch):
    from apps.jarvis_api import analysis_service, generative_profile, local_server
    from apps.jarvis_console import bootstrap

    state = SimpleNamespace(
        profile_path=tmp_path / "synthetic-private-never-read-native-profile.json",
        runtime=tmp_path / "synthetic-never-created-runtime",
        loaded=[],
        runtime_calls=[],
        services=[],
        servers=[],
        closed=[],
        served=[],
        bootstrap_calls=[],
        profile=SimpleNamespace(interaction_scope="reports"),
        interrupt=False,
        loader_error=None,
    )

    def load(path, root):
        state.loaded.append((path, root))
        if state.loader_error is not None:
            raise state.loader_error
        return state.profile

    def runtime():
        state.runtime_calls.append(True)
        return state.runtime

    class FakeAnalysisService:
        def __init__(self, selected_runtime, **options):
            state.services.append((self, selected_runtime, options))

        def close(self):
            state.closed.append("service")

    def serve():
        state.served.append(True)
        if state.interrupt:
            raise KeyboardInterrupt

    server = SimpleNamespace(
        server_port=12345,
        auth=SimpleNamespace(
            pairing_secret="synthetic-unused-pairing-code",
            close=lambda: state.closed.append("auth"),
        ),
        serve_forever=serve,
        server_close=lambda: state.closed.append("server"),
    )

    def create(service, port, **options):
        state.servers.append((service, port, options))
        return server

    def legacy_forbidden(**_options):
        pytest.fail("native/default selection tried to construct the MB229 complement")

    monkeypatch.setattr(native, "load_native_conversation_profile", load)
    monkeypatch.setattr(startup, "create_owned_runtime", runtime)
    monkeypatch.setattr(analysis_service, "AnalysisService", FakeAnalysisService)
    monkeypatch.setattr(local_server, "create_server", create)
    monkeypatch.setattr(generative_profile, "GenerativeProfile", legacy_forbidden)
    monkeypatch.setattr(bootstrap, "ensure_src_paths", lambda: state.bootstrap_calls.append(True))
    return state


def selected(state):
    return [
        "--enable-native-conversation",
        "--native-conversation-profile",
        str(state.profile_path),
    ]


def test_dialogue_startup_describes_its_scope_without_reading_account(seams, capsys):
    seams.profile.interaction_scope = "dialogue"
    assert startup.main(["--authorized", *selected(seams)]) == 0
    output = capsys.readouterr()
    assert output.err == ""
    assert "Native dialogue: Core history, no reports or tools;" in output.out
    assert "selected readonly reports" not in output.out
    assert seams.served == [True] and seams.closed == ["auth", "service", "server"]


def assert_before_loader_or_runtime(state):
    assert not state.loaded and not state.runtime_calls
    assert not state.services and not state.servers and not state.served and not state.closed


@pytest.mark.parametrize("choice", ["enable-without-file", "file-without-enable"])
def test_native_flag_and_profile_require_exact_explicit_pair(seams, capsys, choice):
    args = (
        ["--enable-native-conversation"]
        if choice == "enable-without-file"
        else ["--native-conversation-profile", str(seams.profile_path)]
    )
    assert startup.main(["--authorized", *args]) == 2
    assert_before_loader_or_runtime(seams)
    assert capsys.readouterr().err == "invalid_local_web_options\n"


def test_native_selection_without_authorization_never_loads_private_config(seams, capsys):
    assert startup.main(selected(seams)) == 2
    assert_before_loader_or_runtime(seams)
    output = capsys.readouterr()
    assert output.err == "local_web_authorization_required\n"
    assert str(seams.profile_path) not in output.out + output.err


@pytest.mark.parametrize("port", ["-1", "65536"])
def test_invalid_port_refused_before_private_native_loader(seams, capsys, port):
    assert startup.main(["--authorized", *selected(seams), "--port", port]) == 2
    assert_before_loader_or_runtime(seams)
    assert capsys.readouterr().err == "invalid_local_web_options\n"


@pytest.mark.parametrize(
    "legacy",
    [
        ["--enable-generative"],
        ["--model", "synthetic-private-legacy-model"],
        ["--credential-dir", "synthetic-private-legacy-directory"],
        ["--profile-ref", "profile-" + "b" * 64],
        ["--generative-timeout-seconds", "10"],
        ["--inference-diagnostics"],
        [
            "--enable-generative",
            "--model",
            "synthetic-private-legacy-model",
            "--credential-dir",
            "synthetic-private-legacy-directory",
            "--profile-ref",
            "profile-" + "b" * 64,
            "--generative-timeout-seconds",
            "10",
            "--inference-diagnostics",
        ],
    ],
)
def test_native_mixed_with_mb229_or_legacy_flags_refused_before_loader(seams, capsys, legacy):
    assert startup.main(["--authorized", *selected(seams), *legacy]) == 2
    assert_before_loader_or_runtime(seams)
    output = capsys.readouterr()
    assert output.err == "invalid_local_web_options\n"
    assert "synthetic-private" not in output.err and "profile-" not in output.err


def test_profile_without_native_enable_cannot_be_smuggled_into_mb229(seams, capsys):
    args = [
        "--authorized",
        "--enable-generative",
        "--native-conversation-profile",
        str(seams.profile_path),
        "--model",
        "synthetic-private-legacy-model",
    ]
    assert startup.main(args) == 2
    assert_before_loader_or_runtime(seams)
    assert capsys.readouterr().err == "invalid_local_web_options\n"


def test_models_remain_default_off_and_no_profile_loader_called(seams, capsys):
    assert startup.main(["--authorized"]) == 0
    assert not seams.loaded
    assert seams.runtime_calls == [True]
    assert len(seams.services) == len(seams.servers) == 1
    assert seams.services[0][1:] == (seams.runtime, {})
    assert seams.servers[0][1:] == (0, {})
    assert seams.served == [True] and seams.closed == ["auth", "service", "server"]
    output = capsys.readouterr()
    assert output.err == ""
    assert "Native conversation: disabled." in output.out
    assert "Generative complement: disabled." in output.out


@pytest.mark.parametrize("interrupt", [False, True])
def test_valid_native_startup_composes_only_conversation_profile_and_remains_inert(
    seams, capsys, interrupt
):
    seams.interrupt = interrupt
    assert startup.main(["--authorized", *selected(seams)]) == 0
    assert seams.loaded == [(seams.profile_path, startup.ROOT)]
    assert seams.runtime_calls == [True]
    assert len(seams.services) == len(seams.servers) == 1
    assert seams.services[0][1] == seams.runtime
    assert seams.services[0][2] == {"conversation_profile": seams.profile}
    assert seams.servers[0] == (seams.services[0][0], 0, {})
    assert seams.served == [True] and seams.closed == ["auth", "service", "server"]
    output = capsys.readouterr()
    assert output.err == ""
    assert "Native conversation: selected readonly reports" in output.out
    assert "Generative complement: disabled." in output.out
    assert str(seams.profile_path) not in output.out
    assert "synthetic-private" not in output.out


def test_valid_selection_with_loader_failure_stops_before_runtime_and_sanitizes_error(
    seams, capsys
):
    seams.loader_error = RuntimeError("synthetic-private-config-error-no-credential")
    assert startup.main(["--authorized", *selected(seams)]) == 2
    assert seams.loaded == [(seams.profile_path, startup.ROOT)]
    assert not seams.runtime_calls and not seams.services and not seams.servers
    output = capsys.readouterr()
    assert output.err == "invalid_local_web_options\n"
    assert "synthetic-private" not in output.out + output.err


def test_native_profile_four_reports_rejected_in_constructor_without_io_or_factory(
    tmp_path, monkeypatch
):
    calls = []

    def forbidden(*_args, **_kwargs):
        pytest.fail("oversized report allowlist performed IO")

    for name in ("open", "stat", "read_bytes", "read_text", "exists", "mkdir"):
        monkeypatch.setattr(Path, name, forbidden)
    with pytest.raises(ValueError, match="^invalid_native_conversation_profile$"):
        native.NativeConversationProfile(
            authorized=True,
            model="gpt-6.1-sol",
            executable=tmp_path / "not-real-codex.exe",
            profile_dir=tmp_path / "synthetic-private-profile",
            runtime_parent=tmp_path / "synthetic-runtime",
            model_catalog=tmp_path / "synthetic-catalog.json",
            account_binding_sha256="a" * 64,
            reports={f"report-{index}": tmp_path / f"report-{index}.txt" for index in range(4)},
            timeout_seconds=5,
            max_application_turns=4,
            include_canonical_history=True,
            acknowledge_upstream_egress=True,
            acknowledge_native_internal_requests=True,
            port_factory=lambda: calls.append(True),
        )
    assert calls == []
