"""Explicit group opt-in from the operator terminal to service construction."""

from types import SimpleNamespace

import pytest

from apps.jarvis_api import __main__ as api
from apps.jarvis_api import analysis_service, conversation_workspace, local_server
from apps.jarvis_api import native_conversation_profile as native
from apps.jarvis_console import launch_jarvis as launch

GROUPS = "--adaptive-groups"
WIRE = "--enable-adaptive-groups"


@pytest.mark.parametrize("flags", [
    [], ["--chat", "studio", "--studio", "test/one"], ["--chat", "codex", "--adaptive"],
    ["--second", "--web-login"],
])
def test_only_group_switch_changes_in_existing_compositions(tmp_path, flags):
    paths = {"private": tmp_path, "examples": tmp_path}
    baseline = launch.build_args(flags, **paths)
    assert WIRE not in baseline
    enabled = launch.build_args([*flags, GROUPS], **paths)
    assert enabled.count(WIRE) == 1
    enabled.remove(WIRE)
    assert enabled == baseline


@pytest.mark.parametrize("flags", [
    [GROUPS, GROUPS], ["--chat", "codex", GROUPS], ["--menu", GROUPS, GROUPS],
])
def test_no_implicit_native_upgrade_or_repeated_options(monkeypatch, flags):
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("unexpected menu"))
    monkeypatch.setattr(launch, "_private", lambda _: pytest.fail("no private configuration"))
    assert launch.main(flags) == 2


def test_menu_preview_keeps_prompts_and_explains_scope(monkeypatch, capsys):
    choices = iter(["1", "n", "n"] * 2)
    monkeypatch.setattr("builtins.input", lambda _: next(choices))
    monkeypatch.setattr(launch, "_private", lambda _: pytest.fail("no private configuration"))
    assert launch.main(["--menu"]) == 0
    assert "Grupos adaptativos" not in capsys.readouterr().out
    assert launch.main(["--menu", GROUPS]) == 0
    preview = capsys.readouterr().out
    assert "Grupos adaptativos" in preview and "um único agente" in preview
    assert "relatórios" in preview and "Prévia" in preview


def test_menu_run_preserves_existing_native_choice(monkeypatch, tmp_path):
    choices = iter(["2", "s", "n", "n", "n", "n"])
    monkeypatch.setattr("builtins.input", lambda _: next(choices))
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("sys.stdout.isatty", lambda: True)
    monkeypatch.setattr(launch, "_private", lambda _options: tmp_path)
    seen = []

    def capture(args, *, review_workspace):
        seen.append(args)
        assert callable(review_workspace)
        return 0

    monkeypatch.setattr(api, "main", capture)
    assert launch.main(["--menu", GROUPS, "--run"]) == 0
    args, = seen
    assert WIRE in args and "--enable-adaptive-agents" in args
    assert "--enable-native-conversation" in args and "--enable-native-accounts" not in args


@pytest.mark.parametrize("missing", [
    "--agent-profiles", "--enable-adaptive-dialogue", "--enable-adaptive-agents", None,
])
def test_api_refuses_missing_prerequisite_or_duplicate_before_review(tmp_path, missing):
    args = launch.build_args([GROUPS], private=tmp_path, examples=tmp_path)
    if missing is None:
        args.append(WIRE)
    else:
        args.remove(missing)
    assert api.main(args, review_workspace=lambda *_: pytest.fail("unexpected review")) == 2
    assert not list(tmp_path.iterdir())


def test_native_dialogue_without_report_scope_is_not_upgraded(tmp_path, monkeypatch):
    args = launch.build_args(["--chat", "codex", "--adaptive", GROUPS],
                             private=tmp_path, examples=tmp_path)
    monkeypatch.setattr(native, "load_native_conversation_profile",
                        lambda *_: SimpleNamespace(interaction_scope="dialogue"))
    assert api.main(args, review_workspace=lambda *_: pytest.fail("unexpected review")) == 2
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("enabled", [False, True])
def test_service_receives_only_explicit_group_opt_in(tmp_path, monkeypatch, enabled):
    seen = []

    def service(runtime, **options):
        seen.append(options)
        return SimpleNamespace(close=lambda: None)

    workspace = SimpleNamespace(runtime_dir=tmp_path, close=lambda: None)
    server = SimpleNamespace(server_port=0, serve_forever=lambda: None, server_close=lambda: None,
                             auth=SimpleNamespace(pairing_secret="test", close=lambda: None))
    monkeypatch.setattr(conversation_workspace, "ConversationWorkspace", lambda *a, **k: workspace)
    monkeypatch.setattr(local_server, "create_server", lambda *a, **k: server)
    monkeypatch.setattr(analysis_service, "AnalysisService", service)
    args = launch.build_args([GROUPS] if enabled else [], private=tmp_path, examples=tmp_path)
    assert api.main(args) == 0
    options, = seen
    assert options["adaptive_dialogue"] and options["adaptive_agents"]
    if enabled:
        assert options["adaptive_groups"] is True
    else:
        assert "adaptive_groups" not in options
