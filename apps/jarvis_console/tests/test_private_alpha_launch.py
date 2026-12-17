"""Alpha uses normal policy boundaries and a separate, fixed local workspace."""

import sys
from pathlib import Path

import pytest

from apps.jarvis_api import __main__ as api
from apps.jarvis_api import conversation_workspace
from apps.jarvis_console import launch_jarvis as launch
from apps.jarvis_console import studio_picker


@pytest.mark.parametrize("args", [
    ["--chat", "codex"], ["--second"], ["--second", "--web-login"],
    ["--menu"], ["--chat", "studio", "--studio", "example/1b", "--second"],
])
def test_alpha_blocks_native_before_profiles_and_menu(args, monkeypatch):
    def forbidden(*_args, **_kwargs):
        pytest.fail("unexpected account, menu, profile or workspace")

    monkeypatch.setattr(api, "main", forbidden)
    monkeypatch.setattr(launch, "_private", forbidden)
    monkeypatch.setattr("builtins.input", forbidden)
    assert launch.main(args, private_alpha=True) == 2
    assert launch.main([*args, "--run"], private_alpha=True) == 2


@pytest.mark.parametrize("chat", ["qwen", "studio"])
def test_alpha_confirms_then_checks_before_isolated_workspace(tmp_path, monkeypatch, chat):
    from apps.jarvis_console import linux_start

    monkeypatch.setattr(launch, "_private", lambda _: tmp_path)
    monkeypatch.setattr(linux_start, "private_directory", lambda *, prepare: prepare)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    answers = iter(["", "INICIAR", "INICIAR"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    checks, opened = [], []
    flags = ["--chat", chat, "--adaptive-groups", "--run"]

    def observe(path, **kwargs):
        opened.append(path)
        raise ValueError  # Never start a server or persist synthetic test bindings.

    def qwen():
        checks.append("qwen")
        if len(checks) == 1:
            raise ValueError

    def studio():
        checks.append("studio")
        return ("example/1b",) if len(checks) > 1 else ("changed/2b",)

    if chat == "studio":
        flags.extend(["--studio", "example/1b"])
    monkeypatch.setattr(conversation_workspace, "ConversationWorkspace", observe)
    monkeypatch.setattr(studio_picker, "loaded_models", studio)
    monkeypatch.setattr(launch, "_check_qwen", qwen)
    assert launch.main([f for f in flags if f != "--run"], private_alpha=True) == 0
    assert launch.main(flags, private_alpha=True) == 2
    assert not opened and not checks
    assert launch.main(flags, private_alpha=True) == 2
    assert not opened and checks == [chat]
    assert launch.main(flags, private_alpha=True) == 2
    assert checks == [chat, chat]
    selected, = opened
    assert selected.parent == Path(tmp_path) / "alpha-v1/start-workspaces"
    assert len(selected.name) == 64 and not list(tmp_path.iterdir())
