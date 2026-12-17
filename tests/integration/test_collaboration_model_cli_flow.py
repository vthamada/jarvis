"""Public CLI/TCP/Core/storage proof; peers are scripted, not real model weights."""

import json
import re
import sqlite3
import subprocess
import sys

from test_local_model_tool_loop_cli_flow import _server

from apps.jarvis_console.bootstrap import ROOT

PREFERENCE = "plum-river-761"


class AgentPeer:
    def __init__(self):
        self.requests = None

    def __len__(self):
        return 16

    def __getitem__(self, index):
        assert self.requests is not None and index == len(self.requests) - 1
        wire = self.requests[-1][2]
        data = json.loads(wire["messages"][-1]["content"])
        agent = data["agent_context"]
        assert agent["authority"] == "none"
        assert "Only the native Core authorizes" not in agent["role"]
        if not data["observations"]:
            return {"kind": "tool_call", "call_id": "read-one", "tool": "read_local_report",
                    "arguments": {"resource_id": "documentation"}}
        observation = data["observations"][0]
        count = re.search(r"Reviewed items: (\d+)", observation["text"])
        assert count is not None
        prior_queries = [item["query"] for item in data.get("history", [])]
        label = re.search(r"Preferred response label: ([a-z0-9-]+)",
                          " ".join([data["query"], *prior_queries]))
        answer_label = label.group(1) if label else "unknown"
        if agent["agent_id"] == "review":
            assert "FINDING-ALPHA" in agent["peer_context"]
            assert data.get("history", []) == []
            analysis = "Reviewed FINDING-ALPHA from the other agent. "
        else:
            assert agent["peer_context"] == ""
            analysis = "FINDING-ALPHA. "
        analysis += (f"Role: {agent['role']}. Response label: {answer_label}. "
                     f"Reviewed items: {count.group(1)}.")
        return {"kind": "final", "analysis": analysis,
                "citations": [{"call_id": observation["call_id"],
                               "quote": observation["text"]}]}


def test_roles_models_directed_handoff_and_memory_survive_cli_restart(tmp_path):
    runtime = tmp_path / "private-runtime"
    report = tmp_path / "documentation.txt"
    report.write_text("Reviewed items: 12. Documentation has a trace gap.", encoding="utf-8")

    def command(*arguments, model=None, endpoint=None, memory=False):
        options = []
        if model is not None:
            options = ["--model-binding", "local=" + model, "--endpoint", endpoint,
                       "--report", "documentation=" + str(report),
                       "--acknowledge-upstream-egress", "--temperature", "0.7",
                       "--top-p", "0.8", "--max-tokens", "512"]
            if memory:
                options.append("--include-agent-memory")
        result = subprocess.run(
            [sys.executable, "-m", "apps.jarvis_console.collaboration_cli",
             "--runtime-dir", str(runtime), "--authorized-local", "--include-content",
             *options, *arguments],
            cwd=ROOT, capture_output=True, text=True, check=False, timeout=40,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert "claim_token" not in result.stdout
        value = json.loads(result.stdout)
        assert value["authority"] == "none" and value["operator_authenticated"] is False
        return value

    for identity, role in (("lead", "Coordinate"), ("writer", "Find current report facts"),
                           ("review", "Critically review the received findings")):
        command("create-agent", "--agent-id", identity, "--name", identity,
                "--role", role, "--model-ref", "local")
    command("create-group", "--group-id", "project", "--title", "Project",
            "--agents", "lead", "writer", "review")
    for source, target in (("lead", "writer"), ("writer", "review")):
        command("grant", "--from-agent-id", source, "--to-agent-id", target)

    def delegate(identity, query):
        command("delegate", "--task-id", identity, "--group-id", "project",
                "--from-agent-id", "lead", "--to-agent-id", "writer", "--task", query)

    seed_query = ("Compare documentation and observability pilot reports. "
                  f"Preferred response label: {PREFERENCE}.")
    delegate("seed", seed_query)
    writer, reviewer = AgentPeer(), AgentPeer()
    with _server(writer, model="writer-local-model") as (first, writer_endpoint), \
            _server(reviewer, model="review-local-model") as (second, reviewer_endpoint):
        writer.requests, reviewer.requests = first.requests, second.requests
        seed = command("run", "--task-id", "seed", "--allow-core-turn",
                       model="writer-local-model", endpoint=writer_endpoint, memory=True)
        assert seed["model_profile_resolved"] is True
        assert seed["data"]["profile_role_applied"] is True
        assert PREFERENCE in seed["data"]["response_text"]
        assert len(first.requests) == 2
        command("handoff", "--task-id", "review-seed", "--parent-task-id", "seed",
                "--to-agent-id", "review", "--task",
                "Compare documentation and observability pilot reports and review the finding.")
        review = command("run", "--task-id", "review-seed", "--allow-core-turn",
                         model="review-local-model", endpoint=reviewer_endpoint)
        assert "Reviewed FINDING-ALPHA" in review["data"]["response_text"]
        assert len(second.requests) == 2
        report.write_text("Reviewed items: 19. Documentation still has a trace gap.",
                          encoding="utf-8")
        follow_query = ("Compare documentation and observability pilot reports. "
                        "Recall my preferred response label, or say unknown if absent.")
        assert PREFERENCE not in follow_query and PREFERENCE not in report.read_text()
        delegate("follow", follow_query)
        follow = command("run", "--task-id", "follow", "--allow-core-turn",
                         model="writer-local-model", endpoint=writer_endpoint, memory=True)
        assert PREFERENCE in follow["data"]["response_text"]
        assert "Reviewed items" in follow["data"]["response_text"]
        follow_wire = json.loads(first.requests[-1][2]["messages"][-1]["content"])
        assert follow_wire["history"][0]["query"] == seed_query
        assert all(item["query"] != follow_query for item in follow_wire["history"])
        delegate("control", follow_query)
        control = command("run", "--task-id", "control", "--allow-core-turn",
                          model="writer-local-model", endpoint=writer_endpoint)
        assert PREFERENCE not in control["data"]["response_text"]
        assert "unknown" in control["data"]["response_text"]
        control_wire = json.loads(first.requests[-1][2]["messages"][-1]["content"])
        assert "history" not in control_wire
        assert len(first.requests) == 6
        assert {request[2]["model"] for request in first.requests} == {"writer-local-model"}
        assert {request[2]["model"] for request in second.requests} == {"review-local-model"}
        for server in (first, second):
            assert all({key: wire[key] for key in ("temperature", "top_p", "max_tokens")}
                       == {"temperature": 0.7, "top_p": 0.8, "max_tokens": 512}
                       for _, _, wire in server.requests)
        assert {json.loads(request[2]["messages"][-1]["content"])["agent_context"]["role"]
                for request in first.requests} == {"Find current report facts"}
        assert {json.loads(request[2]["messages"][-1]["content"])["agent_context"]["role"]
                for request in second.requests} == {"Critically review the received findings"}
        replay = command("run", "--task-id", "seed", "--allow-core-turn")
        assert replay["data"] == seed["data"]
        assert len(first.requests) == 6
    transcript = command("messages", "--group-id", "project")["data"]
    assert [item["speaker_agent_id"] for item in transcript] == [
        "writer", "review", "writer", "writer",
    ]
    with sqlite3.connect(runtime / "memory.db") as connection:
        turns = connection.execute(
            "SELECT request_content,response_text FROM interaction_turns",
        ).fetchall()
    assert len(turns) == 4
    assert dict(turns)[seed_query] == seed["data"]["response_text"]
