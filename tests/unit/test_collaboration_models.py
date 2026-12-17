"""Host-selected local model bindings stay inert until a native Core turn."""

import pytest


def build(tmp_path, **changes):
    from apps.jarvis_console.collaboration_models import build_local_bindings

    options = dict(
        bindings=["research=qwen3:4b-instruct", "review=another-local-model"],
        reports=["documentation=" + str(tmp_path / "not-read.txt")],
        endpoint="http://127.0.0.1:11434/v1/chat/completions",
        upstream_egress_acknowledged=True,
    )
    return build_local_bindings(**(options | changes))


def test_two_aliases_resolve_exact_models_without_reading_reports_or_connecting(tmp_path):
    result = build(tmp_path)
    assert list(result) == ["research", "review"]
    assert result["research"].model == "qwen3:4b-instruct"
    assert result["review"].model == "another-local-model"
    assert result["research"].reader.resource_ids == ("documentation",)
    assert result["research"].port is not result["review"].port
    assert not list(tmp_path.iterdir())


def test_grounded_recall_is_explicit_host_optin_without_io(tmp_path):
    assert build(tmp_path)["research"].grounded_recall is False
    assert build(tmp_path, grounded_recall=True)["research"].grounded_recall is True
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("options", [
    {"grounded_recall": 1}, {"grounded_recall": None},
    {"grounded_recall": True, "native_tool_calls": True},
])
def test_grounded_recall_invalid_profiles_refuse_before_io(tmp_path, options):
    with pytest.raises(ValueError, match="^collaboration_refused$"):
        build(tmp_path, **options)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("changes", [
    {"upstream_egress_acknowledged": False},
    {"upstream_egress_acknowledged": 1},
    {"bindings": ["research=model", "research=other"]},
    {"bindings": ["research="]},
    {"bindings": ["research=https://upstream.example/model"]},
    {"bindings": ["a=model"] * 9},
    {"reports": []},
    {"reports": ["doc=relative.txt"]},
    {"reports": ["doc=relative.txt", "doc=relative.txt"]},
    {"endpoint": "https://remote.example/v1/chat/completions"},
    {"endpoint": "http://localhost:11434/v1/chat/completions"},
    {"timeout_seconds": 121},
])
def test_invalid_bindings_refuse_without_io(tmp_path, changes):
    with pytest.raises(ValueError, match="^collaboration_refused$"):
        build(tmp_path, **changes)
    assert not list(tmp_path.iterdir())


def test_model_cli_without_egress_acknowledgement_refuses_before_runtime(tmp_path, capsys):
    from apps.jarvis_console.collaboration_cli import main

    runtime = tmp_path / "private"
    assert main([
        "--runtime-dir", str(runtime), "--authorized-local",
        "--model-binding", "default=qwen3:4b-instruct",
        "--endpoint", "http://127.0.0.1:11434/v1/chat/completions",
        "--report", "doc=" + str(tmp_path / "doc.txt"),
        "run", "--task-id", "work", "--allow-core-turn",
    ]) == 2
    assert not runtime.exists()
    assert "collaboration_refused" in capsys.readouterr().out


@pytest.mark.parametrize("options", [
    {"temperature": True}, {"top_p": float("nan")}, {"max_tokens": 4097},
])
def test_invalid_generation_settings_refuse_without_io(tmp_path, options):
    with pytest.raises(ValueError, match="^collaboration_refused$"):
        build(tmp_path, **options)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("flag,value", [("--temperature", "0.7"), ("--top-p", "0.8"),
                                        ("--max-tokens", "512")])
def test_generation_flags_without_explicit_model_refuse_before_runtime(tmp_path, flag, value):
    from apps.jarvis_console.collaboration_cli import main

    runtime = tmp_path / "private"
    assert main(["--runtime-dir", str(runtime), "--authorized-local", flag, value,
                 "list-agents"]) == 2
    assert not runtime.exists()
