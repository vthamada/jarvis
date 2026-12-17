"""Public CLI routes two aliases to distinct scripted HTTP peers, not real weights."""

import json
import sqlite3
import subprocess
import sys

from test_local_model_tool_loop_cli_flow import _server

from apps.jarvis_console.bootstrap import ROOT

REPORT = "The current documentation report records twelve reviewed items."
QUERY = "Compare documentation and observability pilot reports."


def proposals(label):
    return [
        {"kind": "tool_call", "call_id": "read-one", "tool": "read_local_report",
         "arguments": {"resource_id": "documentation"}},
        {"kind": "final", "analysis": label + ": the report records twelve reviewed items.",
         "citations": [{"call_id": "read-one", "quote": REPORT}]},
    ]


def test_two_host_destinations_survive_restart_without_crossing_models(tmp_path):
    runtime = tmp_path / "private-runtime"
    report = tmp_path / "documentation.txt"
    report.write_text(REPORT, encoding="utf-8")

    def command(*arguments, configured=False, first=None, second=None):
        configuration = []
        if configured:
            configuration = [
                "--model-binding", "first=first-local-model",
                "--model-binding", "second=second-local-model", "--endpoint", first,
                "--binding-endpoint", "second=" + second,
                "--bound-tool-progress",
                "--report", "documentation=" + str(report), "--acknowledge-upstream-egress",
            ]
        result = subprocess.run(
            [sys.executable, "-m", "apps.jarvis_console.collaboration_cli",
             "--runtime-dir", str(runtime), "--authorized-local", "--include-content",
             *configuration, *arguments],
            cwd=ROOT, capture_output=True, text=True, check=False, timeout=40,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        value = json.loads(result.stdout)
        assert value["authority"] == "none" and value["operator_authenticated"] is False
        assert "claim_token" not in result.stdout
        if configured:
            assert value["bound_tool_progress_requested"] is True
            assert first not in result.stdout and second not in result.stdout
        return value["data"]

    for identity, alias in (("lead", "default"), ("research", "first"), ("review", "second")):
        command("create-agent", "--agent-id", identity, "--name", identity,
                "--role", "Review the selected current report.", "--model-ref", alias)
    command("create-group", "--group-id", "project", "--title", "Project",
            "--agents", "lead", "research", "review")
    for target in ("research", "review"):
        command("grant", "--from-agent-id", "lead", "--to-agent-id", target)
        command("delegate", "--task-id", target + "-work", "--group-id", "project",
                "--from-agent-id", "lead", "--to-agent-id", target, "--task", QUERY)

    with _server(proposals("FIRST-PEER"), model="first-local-model") as (a, endpoint_a), \
            _server(proposals("SECOND-PEER"), model="second-local-model") as (b, endpoint_b):
        first = command("run", "--task-id", "research-work", "--allow-core-turn",
                        configured=True, first=endpoint_a, second=endpoint_b)
        assert first["status"] == "completed" and first["model_ref_resolved"] is True
        assert "FIRST-PEER" in first["response_text"]
        assert "SECOND-PEER" not in first["response_text"]
        assert len(a.requests) == 2 and not b.requests
        second = command("run", "--task-id", "review-work", "--allow-core-turn",
                         configured=True, first=endpoint_a, second=endpoint_b)
        assert second["status"] == "completed" and second["model_ref_resolved"] is True
        assert "SECOND-PEER" in second["response_text"]
        assert "FIRST-PEER" not in second["response_text"]
        assert len(a.requests) == len(b.requests) == 2
        assert {request[2]["model"] for request in a.requests} == {"first-local-model"}
        assert {request[2]["model"] for request in b.requests} == {"second-local-model"}
        # The same durable result replays without selecting either model again.
        assert command("run", "--task-id", "research-work", "--allow-core-turn") == first
        assert len(a.requests) == len(b.requests) == 2
    messages = command("messages", "--group-id", "project")
    assert [item["speaker_agent_id"] for item in messages] == ["research", "review"]
    assert [item["content"] for item in messages] == [
        first["response_text"], second["response_text"],
    ]
    with sqlite3.connect(runtime / "memory.db") as connection:
        responses = connection.execute("SELECT response_text FROM interaction_turns").fetchall()
    assert sorted(responses) == sorted([(first["response_text"],), (second["response_text"],)])
