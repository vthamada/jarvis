"""A local Studio chat must not implicitly require Codex or a second local engine."""
from types import SimpleNamespace

import pytest
from test_durable_conversation_service import identity
from test_local_agent_startup import options
from test_studio_agent_startup import MODEL, studio

from apps.jarvis_api import __main__ as api
from apps.jarvis_api import local_server

FLAG = "--enable-lmstudio-dialogue"


@pytest.mark.parametrize("ollama", [False, True])
def test_chosen_studio_chat_profile_is_shared_not_cloned(tmp_path, monkeypatch, capsys, ollama):
    args = options(tmp_path)
    if not ollama:
        args = args[:4]
    args += [FLAG, "--enable-adaptive-dialogue", "--enable-adaptive-agents"] + studio(tmp_path)
    calls = []

    def observe(service, port, **kw):
        owner = identity("e")
        assert service.local_dialogue_enabled and service.studio_dialogue_enabled
        assert not service.native_accounts_enabled
        primary = service._conversation_profile
        assert primary is service._agent_profile("lmstudio")
        assert primary.model == MODEL and primary.agent_availability() == ("configured", 7)
        info = service.agent_profiles(owner, include_destinations=True)
        calls.append({row["model_ref"]: row["remaining"] for row in info["destinations"]})
        return SimpleNamespace(auth=SimpleNamespace(pairing_secret="demo", close=lambda: None),
                               server_port=0, serve_forever=lambda: None, server_close=lambda: None)

    monkeypatch.setattr(local_server, "create_server", observe)
    assert api.main(args) == 0
    assert calls == [{"lmstudio": 7, **({"ollama-qwen": 5} if ollama else {})}]
    text = capsys.readouterr().out
    assert "LM Studio" in text and "Native dialogue" not in text
    assert ("Qwen" in text) is ollama
    assert "unopened.txt" not in text and MODEL not in text


@pytest.mark.parametrize("problem", [
    FLAG, "--enable-native-conversation", "--enable-local-dialogue", "--enable-generative",
    "--enable-native-accounts", "no-agent-catalog", "no-adaptive", "no-consent", "no-model",
])
def test_ambiguous_or_incomplete_studio_chat_stops_before_workspace(
    tmp_path, monkeypatch, problem,
):
    args = options(tmp_path)[:4] + [FLAG, "--enable-adaptive-dialogue"] + studio(tmp_path)
    if problem == "no-model":
        index = args.index("--lmstudio-agent-model")
        del args[index:index + 2]
    elif problem.startswith("no-"):
        args.remove({
            "no-agent-catalog": "--agent-profiles", "no-adaptive": "--enable-adaptive-dialogue",
            "no-consent": "--acknowledge-lmstudio-egress",
        }[problem])
    else:
        args.append(problem)
    monkeypatch.setattr(local_server, "create_server", lambda *a, **kw: pytest.fail("listener"))
    assert api.main(args) == 2
    assert not (tmp_path / "workspace").exists()


@pytest.mark.parametrize("personal", ["qwen", "studio"])
def test_duplicate_qwen_budget_refused_before_start(tmp_path, monkeypatch, personal):
    args = options(tmp_path) + ["--local-turns", "64", "--enable-adaptive-dialogue"]
    args += [FLAG] + studio(tmp_path) if personal == "studio" else ["--enable-local-dialogue"]
    monkeypatch.setattr(local_server, "create_server", lambda *a, **kw: pytest.fail("listener"))
    assert api.main(args) == 2
    assert not (tmp_path / "workspace").exists()
