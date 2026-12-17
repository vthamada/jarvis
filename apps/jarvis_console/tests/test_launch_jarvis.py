"""Host review must occur after validation and before opening any workspace."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from apps.jarvis_api import __main__ as api
from apps.jarvis_console import launch_jarvis as launch


def test_preview_is_inert(monkeypatch, capsys):
    def forbidden(*_args, **_kwargs):
        pytest.fail("unexpected account, server, terminal or local model access")
    monkeypatch.setattr(api, "main", forbidden)
    monkeypatch.setattr("builtins.input", forbidden)
    monkeypatch.setattr(launch, "_check_qwen", forbidden)
    monkeypatch.setattr(launch, "_private", forbidden)
    assert launch.main([]) == 0
    assert launch.main(["--chat", "codex", "--second", "--web-login"]) == 0
    text = capsys.readouterr().out
    assert "Codex A" in text and "Codex B" in text and "Qwen" in text
    assert "Pairing" not in text


@pytest.mark.parametrize("args", [
    ["--web-login"], ["--qwen-agents"], ["--chat", "qwen", "--chat", "codex"],
    ["--studio", "../secret"], ["--studio", "https://host"], ["--studio=--run"],
    ["--studio", "foo", "--studio", "bar"], ["--ru"], ["--run", "--run"],
    ["--model", "private-secret"],
])
def test_invalid_options_not_reflected(args, capsys):
    assert launch.main(args) == 2
    out = capsys.readouterr()
    assert "private-secret" not in out.out + out.err


def test_noninteractive_run_cannot_open_profiles(monkeypatch):
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: False))
    monkeypatch.setattr(launch, "_private", lambda _options: pytest.fail("no live profile"))
    assert launch.main(["--chat", "codex", "--run"]) == 2


@pytest.mark.parametrize("flags", [
    [], ["--chat", "studio", "--studio", "example/1b"], ["--studio", "example/1b"],
])
def test_local_launch_selects_only_current_user_before_review(
    monkeypatch, tmp_path, flags, capsys,
):
    from inference_service import codex_native_app_server_transport as native

    def forbidden(*args, **kwargs):
        pytest.fail("local-only must not resolve a native profile or load a model")

    monkeypatch.setattr(native, "native_profile_path", forbidden)
    monkeypatch.setattr(launch, "_check_qwen", forbidden)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: "")
    captured = []

    def capture(args, *, review_workspace):
        captured.append(Path(args[args.index("--conversation-workspace") + 1]))
        assert review_workspace(_profile("local"), None, None, None) is None
        return 2

    monkeypatch.setattr(api, "main", capture)
    for name in ("tester-a", "tester-b"):
        home = tmp_path / name
        local = home / "AppData" / "Local"
        monkeypatch.setattr(Path, "home", lambda h=home: h)
        monkeypatch.setattr(launch, "_local_app_data", lambda p=local: p)
        assert launch.main([*flags, "--run"]) == 2
        assert captured[-1] == local / "JarvisPrivate" / "start-workspaces"
    assert len(set(captured)) == 2
    assert not list(tmp_path.iterdir())
    assert str(tmp_path) not in capsys.readouterr().out


@pytest.mark.parametrize("name, redirect", [
    ("tester", True), ("OneDrive - team", False), ("profile/../other", False),
])
def test_local_launch_refuses_redirect_and_synced_home(monkeypatch, tmp_path, name, redirect):
    home = tmp_path / name
    local = (tmp_path / "other" if redirect else home) / "AppData" / "Local"
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setattr(launch, "_local_app_data", lambda: local)
    with pytest.raises(ValueError):
        launch._private(launch._parse([]))
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("args", [["--chat", "codex"], ["--second"], [
    "--chat", "studio", "--studio", "example/1b", "--second", "--web-login",
]])
def test_native_compositions_still_bound_to_reviewed_profile(monkeypatch, tmp_path, args):
    from inference_service import codex_native_app_server_transport as native

    home = tmp_path / "operator"
    private = home / "AppData" / "Local" / "JarvisPrivate"
    monkeypatch.setattr(native, "_PROFILE", private / "codex-native")
    monkeypatch.setattr(launch, "_local_app_data", lambda: pytest.fail("local path fallback"))
    monkeypatch.setattr(Path, "home", lambda: home)
    options = launch._parse(args)
    assert launch._private(options) == private
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "other")
    with pytest.raises(ValueError):
        launch._private(options)


def _profile(model, account=None):
    return SimpleNamespace(
        model=model, _account=account, resource_ids=("documentation",),
        group_history_enabled=True, interaction_scope="dialogue_tools",
        agent_availability=lambda: ("configured", 6),
    )


def test_review_isolates_changes_without_exposing_binding(monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda _: "INICIAR")
    first = _profile("gpt-6.1-sol", "a" * 64)
    other = _profile("gpt-6.1-sol", "b" * 64)
    local = _profile("qwen3:4b-instruct")
    studio = _profile("example/1b")
    single = launch.review(first, None, None, None)
    assert single == launch.review(first, None, None, None)
    assert len({single, launch.review(other, None, None, None),
                launch.review(first, local, None, None), launch.review(first, None, other, None),
                launch.review(first, None, None, studio),
                launch.review(first, None, None, _profile("example/2b"))}) == 6
    first._lexical = True
    assert single != launch.review(first, None, None, None)
    assert len(single) == 64
    out = capsys.readouterr().out
    assert "a" * 64 not in out and single not in out and "6" in out


@pytest.mark.parametrize("answer", ["", "n", "iniciar", "INICIAR "])
def test_declining_stops_before_opening_workspace(monkeypatch, tmp_path, answer):
    monkeypatch.setattr("builtins.input", lambda _: answer)
    args = launch.build_args(["--chat", "qwen"], private=tmp_path, examples=tmp_path)
    assert api.main(args, review_workspace=launch.review) == 2
    assert list(tmp_path.iterdir()) == []


def test_workspace_receives_only_opaque_suffix(monkeypatch, tmp_path):
    from apps.jarvis_api import conversation_workspace
    paths = []

    def observe(path, **kwargs):
        paths.append(path)
        raise ValueError

    monkeypatch.setattr(conversation_workspace, "ConversationWorkspace", observe)
    args = launch.build_args([], private=tmp_path, examples=tmp_path)
    target = Path(args[args.index("--conversation-workspace") + 1])
    for invalid in ["../outside", None, "z" * 64, "f" * 65]:
        assert api.main(args, review_workspace=lambda *_: invalid) == 2
    assert paths == []
    assert api.main(args, review_workspace=lambda *_: "a" * 64) == 2
    assert paths == [target / ("a" * 64)]


def test_menu_opt_ins_only(monkeypatch, capsys):
    keys = iter(["2", "s", "s", "s", "s", "qwen/qwen3-1.7b", "s"])
    monkeypatch.setattr("builtins.input", lambda _: next(keys))
    monkeypatch.setattr(api, "main", lambda *_: pytest.fail("preview only"))
    assert launch.main(["--menu"]) == 0
    text = capsys.readouterr().out
    for option in ("Codex A", "Codex B", "Qwen / Ollama", "qwen/qwen3-1.7b", "Login Web"):
        assert option in text


def test_mixing_menu_and_raw_flags_rejected(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("not a menu"))
    assert launch.main(["--menu", "--run", "--second"]) == 2


@pytest.mark.parametrize("mem, active, expected", [
    ((4096, 7168), False, True), ((4095, 8000), False, False),
    ((8192, 7167), False, False), ((2560, 3584), True, True),
    ((2559, 7200), True, False), ((3800, 3583), True, False),
])
def test_qwen_preflight_no_load(monkeypatch, mem, active, expected):
    from apps.jarvis_console import local_start_check as check

    called = []
    qwen = dict(name=check._MODEL, model=check._MODEL, digest=check._DIGEST,
                context_length=4096, details={"quantization_level": "Q4_K_M"})

    def models(route):
        called.append(route)
        return [qwen] if active or route == "/api/tags" else []

    monkeypatch.setattr(check, "_models", models)
    monkeypatch.setattr(check, "_memory", lambda: mem)
    monkeypatch.setattr(check.time, "sleep", lambda _: None)
    if expected:
        check.require_qwen()
    else:
        with pytest.raises(ValueError):
            check.require_qwen()
    assert called == ["/api/tags", "/api/ps"] * (3 if expected else 1)


@pytest.mark.parametrize("failure", ["drift", "foreign", "transfer", "interrupted"])
def test_unstable_local_server_refuses_before_workspace(monkeypatch, tmp_path, failure):
    from apps.jarvis_console import local_start_check as check

    calls = []

    def models(route):
        calls.append(route)
        row = dict(name=check._MODEL, model=check._MODEL, digest=check._DIGEST,
                   context_length=4096, details={"quantization_level": "Q4_K_M"})
        if route == "/api/tags":
            return [dict(row, digest="bad") if failure == "drift" else row]
        if failure == "interrupted":
            raise OSError
        if failure == "foreign":
            return [dict(row, model="other")]
        return next(states)

    states = iter([[], [dict(model=check._MODEL, digest=check._DIGEST, context_length=4096)]])
    monkeypatch.setattr(check, "_models", models)
    monkeypatch.setattr(check, "_memory", lambda: (8192, 8192))
    monkeypatch.setattr(check.time, "sleep", lambda _: None)
    monkeypatch.setattr(launch, "_private", lambda _options: tmp_path)
    monkeypatch.setattr("builtins.input", lambda _: "INICIAR")
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    assert launch.main(["--run"]) == 2
    assert calls.count("/api/tags") == (2 if failure == "transfer" else 1)
    assert list(tmp_path.iterdir()) == []
