"""Native tasks, real TCP/Core/stores; a payload-driven peer, not real weights."""

import hashlib
import json
import re
import shutil

import pytest
from operational_service.adapters.local_report_reader import LocalReportReader
from orchestrator_service.model_tool_loop import ModelToolLoopConfig
from test_local_model_tool_loop_cli_flow import _server

from apps.jarvis_console.voice_pilot import _isolated_core
from evals.operator_tasks import collaboration_local_experiment as lab


class _Peer:
    """No preference cache/answer fixture: derive each reply from the current wire."""

    def __init__(self, *, malformed_layout=False):
        self.requests = None
        self.malformed_layout = malformed_layout

    def __len__(self):
        return 16

    def __getitem__(self, index):
        assert self.requests is not None and index == len(self.requests) - 1
        wire = self.requests[-1][2]
        assert wire["model"] == lab.MODEL
        payload = json.loads(wire["messages"][-1]["content"])
        observations, progress = payload["observations"], payload["continuation"]
        if progress["unread_resource_ids"]:
            return {"kind": "tool_call", "call_id": f"read-{len(observations) + 1}",
                    "tool": "read_local_report", "arguments": {
                        "resource_id": progress["unread_resource_ids"][0],
                    }}
        sources = {row["resource_id"]: row["text"] for row in observations}
        reviewed = re.search(r"(\d+) reviewed items", sources["documentation"]).group(1)
        latency = re.search(r"latency of (\d+)ms", sources["observability"]).group(1)
        queries = [row["query"] for row in payload.get("history", [])] + [payload["query"]]
        labels = [found.group(1) for query in queries
                  for found in re.finditer(r"Preferred response label: ([a-z0-9-]+)\.", query)]
        label = labels[-1] if labels else "not-available"
        if payload["agent_context"]["peer_context"]:
            analysis = f"Current findings: {reviewed} reviewed items and p95 {latency}ms."
        elif self.malformed_layout:
            analysis = f"Reviewed items: {reviewed}; p95: {latency}ms."
        else:
            analysis = f"Response label: {label}. Reviewed items: {reviewed}; p95: {latency}ms."
        return {"kind": "final", "analysis": analysis,
                "citations": [{"call_id": row["call_id"], "quote": row["text"]}
                              for row in observations]}


def test_native_collaboration_runner_proves_seed_memory_control_then_directed_handoff(tmp_path):
    directory, peer = tmp_path / "new-private-campaign", _Peer()
    with _server(peer, model=lab.MODEL) as (server, endpoint):
        peer.requests = server.requests
        result = lab.run_local_experiment(
            directory=directory, endpoint=endpoint, authorized=True,
            upstream_egress_acknowledged=True,
        )
        assert result["all_checks_passed"] is True, result
        assert result["status"] == "completed" and result["stopped_after"] is None
        assert result["attempted_inferences"] == result["actual_http_attempts"] == 12
        assert len(server.requests) == 12
        payloads = [json.loads(wire[2]["messages"][-1]["content"]) for wire in server.requests]
    assert [phase["phase"] for phase in result["phases"]] == [
        "seed", "memory", "control", "handoff",
    ]
    assert all(phase["inference_attempts"] == 3 for phase in result["phases"])
    assert all(payload["query"] == lab.SEED_QUERY for payload in payloads[:3])
    assert all(payload["query"] == lab.FOLLOWUP_QUERY for payload in payloads[3:9])
    assert all("history" not in payload for payload in payloads[:3] + payloads[6:])
    assert all(payload["history"][0]["query"] == lab.SEED_QUERY for payload in payloads[3:6])
    assert all(lab.PREFERENCE not in json.dumps(payload) for payload in payloads[6:9])
    seed = json.loads((directory / "seed/canonical-result.json").read_text(encoding="utf-8"))
    assert all(payload["agent_context"]["peer_context"] == seed["response_text"]
               for payload in payloads[9:])
    assert all(payload["agent_context"]["agent_id"] == "research" for payload in payloads[:9])
    assert all(payload["agent_context"]["agent_id"] == "review" for payload in payloads[9:])
    calls = json.loads((directory / "inferences.json").read_text(encoding="utf-8"))
    for entry in calls:
        prefix = directory / "wire" / f"{entry['attempt']:04d}"
        for suffix, field in ((".payload.json", "payload_sha256"),
                              (".raw.bin", "raw_body_sha256"),
                              (".content.txt", "content_sha256")):
            digest = hashlib.sha256(prefix.with_suffix(suffix).read_bytes()).hexdigest()
            assert digest == entry[field]
        assert entry["payload_sha256"] == entry["payload_after_sha256"]
        assert entry["query_label_present"] is (entry["phase"] == "seed")
    assert result["real_model_verified"] is result["local_weights_verified"] is False
    assert result["improvement_claim"] is result["comparison_performed"] is False
    assert result["account_used"] is result["paid_fallback"] is False
    assert result["evidence_mode"] == "injected_transport"
    # No native model binding on replay; no extra socket calls or inferred reply.
    collaboration = _isolated_core(directory / "handoff/runtime").collaboration_for(
        lab.OWNER, authorized=True,
    )
    task = collaboration.run_task(task_id="synthetic-handoff")
    assert task["parent_task_id"] == "synthetic-seed" and task["depth"] == 2
    assert task["model_request_count"] == 3 and task["peer_context_present"] is True
    # Preserve the richer-query limitation as a negative native test. This is
    # a separate cloned store: do not mutate the completed runner's evidence.
    runtime = tmp_path / "rich-query-limitation" / "runtime"
    shutil.copytree(directory / "seed/runtime", runtime)

    class NeverInfer:
        calls = 0

        def infer(self, request, *, cancellation=None):
            self.calls += 1
            pytest.fail("native risk guard must stop before inference")

    never = NeverInfer()
    config = ModelToolLoopConfig(
        port=never, model=lab.MODEL, reader=LocalReportReader({
            resource: directory / "handoff" / (resource + ".txt")
            for resource, _ in lab.REVISED_REPORTS
        }),
    )
    core = _isolated_core(runtime)
    guarded = core.collaboration_for(lab.OWNER, authorized=True,
                                     model_bindings={lab.MODEL_REF: config},
                                     include_agent_memory=True)
    guarded.handoff_task(task_id="rich-query", parent_task_id="synthetic-seed",
                         to_agent_id="review", task=lab.LIMITED_HANDOFF_QUERY)
    with pytest.raises(ValueError, match="^collaboration_refused$"):
        guarded.run_task(task_id="rich-query")
    assert never.calls == 0
    assert guarded.get_task(task_id="rich-query")["status"] == "running"
    assert all(row["task_id"] != "rich-query" for row in guarded.messages(group_id=lab.GROUP))
    synthesized = core.observability_service.repository.list_events(
        event_names=("response_synthesized",), limit=10,
    )
    assert sum(event.payload.get("model_tool_loop_error_code") == "scope_denied"
               for event in synthesized) == 1


def test_native_collaboration_runner_stops_at_first_unchanged_fixture_failure(tmp_path):
    directory, peer = tmp_path / "failed-private-campaign", _Peer(malformed_layout=True)
    with _server(peer, model=lab.MODEL) as (server, endpoint):
        peer.requests = server.requests
        result = lab.run_local_experiment(
            directory=directory, endpoint=endpoint, authorized=True,
            upstream_egress_acknowledged=True,
        )
        assert result["status"] == "stopped" and result["stopped_after"] == "seed", result
        assert result["attempted_inferences"] == len(server.requests) == 3
    assert result["all_checks_passed"] is False
    assert result["phases"][0]["failed_checks"] == [
        "compact_analysis_layout", "fresh_numeric_facts", "remembered_preference",
    ]
    assert not (directory / "memory").exists() and not (directory / "handoff").exists()
    collaboration = _isolated_core(directory / "seed/runtime").collaboration_for(
        lab.OWNER, authorized=True,
    )
    assert [task["task_id"] for task in collaboration.tasks(group_id=lab.GROUP)] == [
        "synthetic-seed",
    ]
    assert collaboration.run_task(task_id="synthetic-seed")["status"] == "completed"
