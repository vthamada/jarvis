"""Mixed protocols through public CLI/TCP/Core/SQLite; peers are scripted, not weights."""

import json
import sqlite3
import subprocess
import sys

from test_local_memory_control_flow import _annex_values
from test_native_tool_conversation_flow import _call, _native_server, _parts
from test_structured_replay_conversation_flow import _wire

from apps.jarvis_console.bootstrap import ROOT
from apps.jarvis_console.collaboration_cli import OWNER
from apps.jarvis_console.voice_pilot import _isolated_core

QUERY = "Compare documentation and observability pilot reports."
REPORT = "Documentation records twelve reviewed items in the selected report."


class ProtocolPeer:
    def __init__(self, model, protocol):
        self.model, self.protocol = model, protocol

    def __call__(self, request):
        assert request["model"] == self.model
        if self.protocol == "native_tools":
            assert "tools" in request and "response_format" not in request
            _, _, context, observations = _parts(request)
            assert context["agent_context"]["authority"] == "none"
        elif self.protocol == "hermes_replay":
            assert "response_format" in request and "tools" not in request
            _, _, context = _wire(request)
            observations = context["observations"]
        else:
            assert self.protocol == "structured_json"
            assert "response_format" in request and "tools" not in request
            context = json.loads(request["messages"][-1]["content"])
            assert context["query"] == QUERY
            assert context["agent_context"]["authority"] == "none"
            observations = context["observations"]
        if not observations:
            proposal = {"kind": "tool_call", "call_id": "read-one",
                        "tool": "read_local_report",
                        "arguments": {"resource_id": "documentation"}}
        else:
            assert len(observations) == 1 and observations[0]["text"] == REPORT
            proposal = {
                "kind": "final", "analysis": self.protocol + ": twelve items reviewed.",
                "citations": [{"call_id": observations[0]["call_id"], "quote": REPORT}],
            }
        if self.protocol == "native_tools":
            if proposal["kind"] == "tool_call":
                call = _call("read-one", "read_local_report", proposal["arguments"])
            else:
                call = _call("submit-one", "submit_analysis", {
                    "analysis": proposal["analysis"], "citations": proposal["citations"],
                })
            message = {"role": "assistant", "content": None, "tool_calls": [call]}
            finish = "tool_calls"
        else:
            message = {"role": "assistant", "content": json.dumps(proposal)}
            finish = "stop"
        return {
            "id": "protocol-fixture", "object": "chat.completion", "model": self.model,
            "choices": [{"index": 0, "finish_reason": finish, "message": message}],
        }


def test_three_protocols_route_per_alias_and_replay_without_new_calls(tmp_path):
    runtime = tmp_path / "private-runtime"
    runtime.mkdir()
    report = tmp_path / "documentation.txt"
    report.write_text(REPORT, encoding="utf-8")
    service = _isolated_core(runtime).collaboration_for(OWNER, authorized=True)
    agents = (("lead", "default"), ("research", "structured"),
              ("review", "native"), ("writer", "replay"))
    for identity, alias in agents:
        service.create_agent(agent_id=identity, name=identity,
                             role="Review selected reports.", model_ref=alias)
    service.create_group(group_id="project", title="Project",
                         agent_ids=tuple(identity for identity, _ in agents))
    for identity, _ in agents[1:]:
        service.set_delegation_grant(from_agent_id="lead", to_agent_id=identity, allowed=True)
        service.delegate(task_id=identity + "-work", group_id="project",
                         from_agent_id="lead", to_agent_id=identity, task=QUERY)

    def run(identity, configuration):
        result = subprocess.run(
            [sys.executable, "-m", "apps.jarvis_console.collaboration_cli",
             "--runtime-dir", str(runtime), "--authorized-local", "--include-content",
             *configuration, "run", "--task-id", identity + "-work", "--allow-core-turn"],
            cwd=ROOT, capture_output=True, text=True, check=False, timeout=40,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert "claim_token" not in result.stdout
        value = json.loads(result.stdout)
        assert value["authority"] == "none" and value["operator_authenticated"] is False
        assert value["data"]["status"] == "completed"
        if configuration:
            assert value["binding_protocols_requested"] is True
            assert value["binding_protocol_override_count"] == 2
            assert value["model_profile_resolved"] is True
        return value["data"]

    with _native_server(ProtocolPeer("structured-model", "structured_json")) as (a, url_a), \
            _native_server(ProtocolPeer("native-model", "native_tools")) as (b, url_b), \
            _native_server(ProtocolPeer("replay-model", "hermes_replay")) as (c, url_c):
        config = [
            "--model-binding", "structured=structured-model",
            "--model-binding", "native=native-model", "--model-binding", "replay=replay-model",
            "--endpoint", url_a, "--binding-endpoint", "native=" + url_b,
            "--binding-endpoint", "replay=" + url_c,
            "--binding-protocol", "native=native_tools",
            "--binding-protocol", "replay=hermes_replay",
            "--report", "documentation=" + str(report), "--acknowledge-upstream-egress",
        ]
        first = run("research", config)
        assert _annex_values(first, "Analysis: ") == ["structured_json: twelve items reviewed."]
        assert len(a.requests) == 2 and not b.requests and not c.requests
        second = run("review", config)
        assert _annex_values(second, "Analysis: ") == ["native_tools: twelve items reviewed."]
        assert len(a.requests) == len(b.requests) == 2 and not c.requests
        third = run("writer", config)
        assert _annex_values(third, "Analysis: ") == ["hermes_replay: twelve items reviewed."]
        for result in (first, second, third):
            assert _annex_values(result, "Observed quote: ") == [REPORT]
        assert len(a.requests) == len(b.requests) == len(c.requests) == 2
        assert run("review", []) == second
        assert len(a.requests) == len(b.requests) == len(c.requests) == 2
    messages = _isolated_core(runtime).collaboration_for(OWNER, authorized=True).messages(
        group_id="project",
    )
    assert [item["speaker_agent_id"] for item in messages] == ["research", "review", "writer"]
    assert [item["content"] for item in messages] == [
        first["response_text"], second["response_text"], third["response_text"],
    ]
    with sqlite3.connect(runtime / "memory.db") as connection:
        rows = connection.execute("SELECT response_text FROM interaction_turns").fetchall()
    assert sorted(rows) == sorted([(item["response_text"],) for item in (first, second, third)])
