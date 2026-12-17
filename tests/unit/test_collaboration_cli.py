"""Public local collaboration CLI boundaries; no accounts or model calls."""

from pathlib import Path

import pytest

from apps.jarvis_console.collaboration_cli import main


@pytest.mark.parametrize("options", [
    ["--grounded-recall"],
    ["--grounded-recall", "--native-tool-calls"],
])
def test_grounded_recall_without_binding_refuses_before_runtime(tmp_path, capsys, options):
    runtime = tmp_path / "private"
    assert main(["--runtime-dir", str(runtime), "--authorized-local", *options,
                 "list-agents"]) == 2
    assert not runtime.exists()
    assert "collaboration_refused" in capsys.readouterr().out


def test_cli_requires_local_authorization_before_runtime(tmp_path, capsys):
    runtime = tmp_path / "private"
    assert main(["--runtime-dir", str(runtime), "list-agents"]) == 2
    assert not runtime.exists()
    assert "collaboration_refused" in capsys.readouterr().out


def test_cli_refuses_repository_runtime_before_writes(capsys):
    from apps.jarvis_console.bootstrap import ROOT

    assert main(["--runtime-dir", str(ROOT), "--authorized-local", "list-agents"]) == 2
    assert "collaboration_refused" in capsys.readouterr().out


def test_cli_unknown_arguments_do_not_echo_secrets(capsys, tmp_path):
    assert main(["--runtime-dir", str(tmp_path), "--secret-token=private-value"]) == 2
    output = capsys.readouterr()
    assert "private-value" not in output.out + output.err


def test_cli_requires_explicit_turn_consent_before_runtime(tmp_path, capsys):
    runtime = tmp_path / "private"
    assert main(["--runtime-dir", str(runtime), "--authorized-local",
                 "run", "--task-id", "work"]) == 2
    assert not runtime.exists()
    assert "collaboration_refused" in capsys.readouterr().out


def test_cli_creates_profiles_groups_and_restarts(tmp_path, capsys):
    runtime = tmp_path / "private"
    base = ["--runtime-dir", str(runtime), "--authorized-local"]
    for identity in ("research", "review"):
        assert main([*base, "create-agent", "--agent-id", identity,
                     "--name", identity, "--role", "Review selected source reports."]) == 0
        assert "Review selected source reports." not in capsys.readouterr().out
    assert main([*base, "create-group", "--group-id", "project", "--title", "Project",
                 "--agents", "research", "review"]) == 0
    capsys.readouterr()
    assert main([*base, "post", "--group-id", "project", "--message-id", "message-1",
                 "--content", "Private conversation text."]) == 0
    assert "Private conversation text." not in capsys.readouterr().out
    assert main([*base, "--include-content", "messages", "--group-id", "project"]) == 0
    assert "Private conversation text." in capsys.readouterr().out
    assert Path(runtime / "memory.db").is_file()
