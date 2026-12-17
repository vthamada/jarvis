"""Fresh CLI processes share canonical collaboration state, never a model account."""

import json
import sqlite3
import subprocess
import sys

from apps.jarvis_console.bootstrap import ROOT


def test_cli_delegation_public_flow_survives_process_restart_without_duplicate_turn(tmp_path):
    runtime = tmp_path / "private-runtime"

    def command(*arguments, include=False):
        result = subprocess.run(
            [sys.executable, "-m", "apps.jarvis_console.collaboration_cli",
             "--runtime-dir", str(runtime), "--authorized-local",
             *(["--include-content"] if include else []), *arguments],
            cwd=ROOT, capture_output=True, text=True, check=False, timeout=40,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        value = json.loads(result.stdout)
        assert value["authority"] == "none" and value["operator_authenticated"] is False
        assert "claim_token" not in result.stdout
        return value["data"]

    for identity in ("research", "review"):
        command("create-agent", "--agent-id", identity, "--name", identity,
                "--role", "Review selected source reports.")
    command("create-group", "--group-id", "project", "--title", "Project",
            "--agents", "research", "review")
    command("post", "--group-id", "project", "--message-id", "hello",
            "--content", "Please review the pilot reports.")
    command("grant", "--from-agent-id", "research", "--to-agent-id", "review")
    query = "Compare documentation and observability pilot reports."
    command("delegate", "--task-id", "work", "--group-id", "project",
            "--from-agent-id", "research", "--to-agent-id", "review", "--task", query)
    completed = command("run", "--task-id", "work", "--allow-core-turn", include=True)
    assert completed["status"] == "completed"
    assert completed["model_invoked"] is False
    assert completed["profile_role_applied"] is False
    assert completed["model_ref_resolved"] is False
    assert command("run", "--task-id", "work", "--allow-core-turn",
                   include=True) == completed
    transcript = command("messages", "--group-id", "project", include=True)
    assert len(transcript) == 2
    assert transcript[0]["speaker_agent_id"] is None
    assert transcript[1]["speaker_agent_id"] == "review"
    assert transcript[1]["content"] == completed["response_text"]
    with sqlite3.connect(runtime / "memory.db") as connection:
        rows = connection.execute(
            "SELECT response_text FROM interaction_turns WHERE user_id=? AND request_content=?",
            ("user://local_operator", query),
        ).fetchall()
    assert rows == [(completed["response_text"],)]
    assert len(command("tasks", "--group-id", "project")) == 1
