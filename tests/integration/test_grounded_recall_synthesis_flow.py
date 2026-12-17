"""Scripted inference/Core/SQLite proof of typed recall, not model recall quality."""

import json
import re
import shutil

import pytest
from operational_service.adapters.local_report_reader import LocalReportReader
from orchestrator_service.model_tool_loop import ModelToolLoopConfig
from test_conversation_history_guidance_flow import _prepare, _reports
from test_local_memory_control_flow import _annex_values
from test_local_model_tool_loop_cli_flow import MODEL
from test_structured_replay_conversation_flow import QUERY, _readback

from apps.jarvis_console.collaboration_cli import OWNER
from apps.jarvis_console.voice_pilot import _isolated_core
from shared.model_inference import InferenceResult


class _RecordPeer:
    """Every proposal derives solely from this request's records/observations."""

    def __init__(self, *, assistant_source=False):
        self.requests = []
        self.assistant_source = assistant_source

    def infer(self, request, *, cancellation=None):
        data = json.loads(request.messages[0].content)
        self.requests.append(data)
        observations = data["observations"]
        unread = data["continuation"]["unread_resource_ids"]
        if unread:
            proposal = {"kind": "tool_call", "call_id": f"current-{len(observations) + 1}",
                        "tool": "read_local_report", "arguments": {"resource_id": unread[0]}}
        else:
            records = data["conversation_recall"]["records"]
            matches = [(row, match) for row in records if row["speaker"] == "user"
                       for match in re.finditer(r"My marker is ([a-z0-9-]+)\.", row["content"])]
            recall = {"status": "not_found", "value": None, "source_id": None, "quote": None}
            if matches:
                row, match = matches[-1]
                recall = {"status": "found", "value": match.group(1),
                          "source_id": row["source_id"], "quote": match.group(0)}
            if self.assistant_source and records:
                row = next(row for row in records if row["speaker"] == "assistant")
                recall = {"status": "found", "value": row["content"][:16],
                          "source_id": row["source_id"], "quote": row["content"]}
            text = " ".join(row["text"] for row in observations)
            reviewed = re.search(r"(\d+) reviewed items", text).group(1)
            latency = re.search(r"latency of (\d+)ms", text).group(1)
            proposal = {
                "kind": "final", "analysis": f"Reviewed items: {reviewed}; p95: {latency}ms.",
                "citations": [{"call_id": row["call_id"], "quote": row["text"]}
                              for row in observations], "recall": recall,
            }
        return InferenceResult(request.request_id, request.model, "fixture", "completed",
                               json.dumps(proposal))


def _turn(runtime, identity, query, peer, paths, *, history=False, refused=False):
    config = ModelToolLoopConfig(
        port=peer, model=MODEL, reader=LocalReportReader(paths), grounded_recall=True,
    )
    service = _isolated_core(runtime).collaboration_for(
        OWNER, authorized=True, model_bindings={"local": config}, include_agent_memory=history,
    )
    service.delegate(task_id=identity, group_id="project", from_agent_id="lead",
                     to_agent_id="writer", task=query)
    if refused:
        with pytest.raises(ValueError, match="^collaboration_refused$"):
            service.run_task(task_id=identity)
        assert service.get_task(task_id=identity)["status"] == "running"
        assert not any(row["task_id"] == identity for row in service.messages(group_id="project"))
        return None
    task = service.run_task(task_id=identity)
    status, events = _readback(runtime, task)
    assert status["model_tool_loop_status"] == "completed"
    assert sum(row.event_name == "model_tool_loop_model_requested" for row in events) == 3
    return task, status


def test_grounded_user_recall_is_canonical_separate_and_not_replayed_as_assistant_data(tmp_path):
    marker = "copper-larch-815"
    seed_query = QUERY + f" My marker is {marker}."
    runtime, control = tmp_path / "seed/runtime", tmp_path / "control/runtime"
    _prepare(runtime)
    paths = _reports(tmp_path, (
        "Documentation reports 12 reviewed items.",
        "Observability reports p95 latency of 180ms.",
    ))
    peer = _RecordPeer()
    first, first_status = _turn(runtime, "seed", seed_query, peer, paths)
    shutil.copytree(runtime, control)
    paths = _reports(tmp_path, (
        "Documentation reports 13 reviewed items.",
        "Observability reports p95 latency of 170ms.",
    ))
    second, status = _turn(runtime, "memory", QUERY, peer, paths, history=True)
    unknown, control_status = _turn(control, "control", QUERY, peer, paths)
    expected = 'Você declarou anteriormente: "My marker is ' + marker + '."'
    not_found = "Não identifiquei uma declaração sua para responder a essa parte; não sei."
    assert _annex_values(second, "Conversation recall: ") == [expected]
    assert status["model_tool_loop_recall_characters"] == len(expected)
    assert _annex_values(first, "Conversation recall: ") == [not_found]
    assert first_status["model_tool_loop_recall_characters"] == len(not_found)
    assert _annex_values(unknown, "Conversation recall: ") == [not_found]
    assert control_status["model_tool_loop_recall_characters"] == len(not_found)
    assert _annex_values(second, "Analysis: ") == ["Reviewed items: 13; p95: 170ms."]
    assert marker not in _annex_values(second, "Analysis: ")[0]
    assert len(peer.requests) == 9
    for data in peer.requests[3:6]:
        records = data["conversation_recall"]["records"]
        assert [row["speaker"] for row in records] == ["user", "assistant"]
        assert records[0]["content"].encode("utf-8") == seed_query.encode("utf-8")
        assert "Conversation recall:" not in records[1]["content"]
        assert not_found not in records[1]["content"]
        assert marker not in records[1]["content"]
    for data in peer.requests[6:]:
        assert data["conversation_recall"]["records"] == []
        assert marker not in json.dumps(data)


def test_grounded_assistant_source_refuses_entire_final_without_publishing_recall(tmp_path):
    runtime = tmp_path / "runtime"
    _prepare(runtime)
    paths = _reports(tmp_path, (
        "Documentation reports 12 reviewed items.",
        "Observability reports p95 latency of 180ms.",
    ))
    peer = _RecordPeer(assistant_source=True)
    _turn(runtime, "seed", QUERY, peer, paths)
    _turn(runtime, "invalid", QUERY, peer, paths, history=True, refused=True)
    core = _isolated_core(runtime)
    refused = [row for row in core.observability_service.repository.list_events(limit=400)
               if row.event_name == "response_synthesized"
               and row.payload.get("model_tool_loop_error_code") == "invalid_recall_message"]
    assert len(refused) == 1 and len(peer.requests) == 6
    assert refused[0].payload["model_tool_loop_recall_characters"] == 0
    rows = core.memory_service.repository.fetch_recent_turns(refused[0].session_id, 2)
    assert len(rows) == 1 and "Conversation recall:" not in rows[0].response_text
