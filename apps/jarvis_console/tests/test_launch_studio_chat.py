"""Personal LM Studio launch contracts; no browser, accounts, models or sockets."""

import hashlib
import json
from types import SimpleNamespace

import pytest

from apps.jarvis_api import __main__ as api
from apps.jarvis_console import launch_jarvis as launch
from apps.jarvis_console import studio_picker as picker

MODEL = "qwen/qwen3-1.7b"
PERSONAL = ["--chat", "studio", "--studio", MODEL]


def profile(model):
    return SimpleNamespace(
        model=model, resource_ids=("documentation",), interaction_scope="dialogue_tools",
        group_history_enabled=True, agent_availability=lambda: ("configured", 6),
    )


@pytest.mark.parametrize("extras", [[], ["--qwen-agents"], ["--second", "--web-login"]])
def test_shared_studio_budget_without_implicit_providers(tmp_path, extras):
    args = launch.build_args(PERSONAL + extras, private=tmp_path, examples=tmp_path)
    for flag in ("--enable-lmstudio-dialogue", "--lmstudio-agent-model",
                 "--acknowledge-lmstudio-egress", "--lmstudio-turns", "--agent-profiles",
                 "--enable-adaptive-dialogue", "--enable-adaptive-agents"):
        assert args.count(flag) == 1
    assert args[args.index("--lmstudio-agent-model") + 1] == MODEL
    assert args[args.index("--lmstudio-turns") + 1] == "6"
    assert args.count("--lmstudio-report") == 2
    assert "--enable-native-conversation" not in args and "--enable-local-dialogue" not in args
    assert ("--enable-local-agents" in args) == ("--qwen-agents" in extras)
    assert ("--local-turns" in args) == ("--qwen-agents" in extras)
    assert ("--native-agent-profile" in args) == ("--second" in extras)
    assert ("--enable-native-accounts" in args) == ("--web-login" in extras)


@pytest.mark.parametrize("flags", [
    ["--chat", "studio"], PERSONAL + ["--web-login"], PERSONAL + ["--studio", MODEL],
    ["--chat", "studio", "--studio", "?"], ["--chat", "studio", "--studio", "../other"],
])
def test_bad_studio_selection_is_inert(monkeypatch, flags):
    monkeypatch.setattr(picker, "loaded_models", lambda: pytest.fail("no catalog"))
    monkeypatch.setattr(launch, "_private", lambda _options: pytest.fail("no profile"))
    assert launch.main(flags) == 2


def test_studio_review_is_once_and_preserves_prior_team_hashes(monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda _: "INICIAR")
    studio, ollama = profile(MODEL), profile("qwen3:4b-instruct")

    def digest(*pairs):
        keys = [(slot, p.model, None, "dialogue_tools", "recent", ("documentation",))
                for slot, p in pairs]
        return hashlib.sha256(json.dumps(keys).encode("ascii")).hexdigest()

    assert launch.review(studio, None, None, studio) == digest(("chat-studio", studio))
    assert capsys.readouterr().out.count(MODEL) == 1
    assert launch.review(studio, ollama, None, studio) == digest(
        ("chat-studio", studio), ("ollama", ollama))
    assert launch.review(ollama, ollama, None, studio) == digest(
        ("chat", ollama), ("studio", studio))
    assert launch.review(ollama, ollama, None, None) == digest(("chat", ollama))


def test_studio_menu_preview_does_not_probe_even_on_question_mark(monkeypatch, capsys):
    responses = iter(["3", MODEL, "n", "n", "3", "?", "n", "n"])
    monkeypatch.setattr("builtins.input", lambda _: next(responses))
    monkeypatch.setattr(picker, "loaded_models", lambda: pytest.fail("no catalog"))
    monkeypatch.setattr(launch, "_private", lambda _options: pytest.fail("preview only"))
    assert launch.main(["--menu"]) == 0
    out = capsys.readouterr().out
    assert "Conversa: LM Studio" in out and MODEL in out and "Qwen / Ollama" not in out
    assert launch.main(["--menu"]) == 2


def test_personal_studio_with_optional_native_login(monkeypatch, capsys):
    responses = iter(["3", MODEL, "s", "s", "s"])
    monkeypatch.setattr("builtins.input", lambda _: next(responses))
    monkeypatch.setattr(launch, "_private", lambda _options: pytest.fail("preview only"))
    assert launch.main(["--menu"]) == 0
    out = capsys.readouterr().out
    assert "Conversa: LM Studio" in out and out.count(MODEL) == 1
    assert "Qwen / Ollama" in out and "Codex B" in out and "Login Web" in out


@pytest.mark.parametrize("qwen, retained", [(False, True), (True, True), (False, False)])
def test_studio_menu_run_rechecks_selected_model_and_only_requested_qwen(
    monkeypatch, tmp_path, qwen, retained,
):
    answers = iter(["3", "?", "s", "1", "s" if qwen else "n", "n", "INICIAR"])
    calls = []

    def catalog():
        calls.append("studio")
        return (MODEL,) if retained or calls.count("studio") == 1 else ()

    def capture(args, *, review_workspace):
        assert "--enable-lmstudio-dialogue" in args
        assert args[args.index("--lmstudio-agent-model") + 1] == MODEL
        assert ("--enable-local-agents" in args) is qwen
        studio = profile(MODEL)
        local = profile("qwen3:4b-instruct") if qwen else None
        assert review_workspace(studio, local, None, studio)
        calls.append("confirmed")
        return 0

    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("sys.stdout.isatty", lambda: True)
    monkeypatch.setattr(launch, "_private", lambda _options: tmp_path)
    monkeypatch.setattr(launch, "_check_qwen", lambda: calls.append("qwen"))
    monkeypatch.setattr(picker, "loaded_models", catalog)
    monkeypatch.setattr(api, "main", capture)
    assert launch.main(["--menu", "--run"]) == (0 if retained else 2)
    assert calls.count("studio") == 2
    assert calls.count("qwen") == int(qwen)
    assert ("confirmed" in calls) is retained
