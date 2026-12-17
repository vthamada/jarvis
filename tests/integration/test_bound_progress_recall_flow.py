"""New grammar through provider/Core/files/SQLite, scripted model not real weights."""

import json
import shutil

import pytest
from inference_service.chat_completions_provider import ChatCompletionsInferenceProvider
from operational_service.adapters.local_report_reader import LocalReportReader
from orchestrator_service.model_tool_loop import ModelToolLoopConfig
from test_grounded_recall_synthesis_flow import _RecordPeer, _reports
from test_local_memory_control_flow import _annex_values
from test_local_model_tool_loop_cli_flow import MODEL
from test_structured_replay_conversation_flow import QUERY, _prepare, _readback

from apps.jarvis_console.collaboration_cli import OWNER
from apps.jarvis_console.voice_pilot import _isolated_core
from shared.model_inference import InferenceMessage, InferenceRequest


class SchemaPeer:
    def __init__(self, *, ignore=False):
        self.requests = []
        self.ignore = ignore

    def __call__(self, payload, **_options):
        self.requests.append(payload)
        data = json.loads(payload["messages"][-1]["content"])
        final = not data["continuation"]["unread_resource_ids"]
        if not final:
            branch, = payload["response_format"]["json_schema"]["schema"]["anyOf"]
            proposal = {
                "kind": "tool_call", "tool": "read_local_report",
                "call_id": "read-report-1" if self.ignore else
                branch["properties"]["call_id"]["enum"][0],
                "arguments": {"resource_id": data["continuation"]["unread_resource_ids"][0]},
            }
        else:
            # Independent scripted memory peer extracts literal USER statements
            # and updated facts; no production output is repaired or rewritten.
            request = InferenceRequest("fixture", MODEL, (
                InferenceMessage("user", json.dumps(data)),), "Fixture peer", 30, 8000)
            proposal = json.loads(_RecordPeer().infer(request).text)
        return json.dumps({"object": "chat.completion", "id": "fixture", "model": MODEL,
                           "choices": [{"index": 0, "finish_reason": "stop", "message": {
                               "role": "assistant", "content": json.dumps(proposal),
                           }}]}).encode()


def provider(peer):
    return ChatCompletionsInferenceProvider(model=MODEL, transport=peer,
                                           structured_tool_output=True, bound_tool_progress=True)


def _turn(runtime, identity, query, port, paths, *, history=False, refused=False):
    config = ModelToolLoopConfig(
        port=port, model=MODEL, reader=LocalReportReader(paths), grounded_recall=True,
        expected_provider_id=port.provider_id, expected_evidence_mode="injected_transport",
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
    status, _ = _readback(runtime, task)
    assert status["model_tool_loop_status"] == "completed"
    return task, status


def test_progress_recall_two_turns_restart_and_no_history_control(tmp_path):
    runtime, control = tmp_path / "seed/runtime", tmp_path / "control/runtime"
    _prepare(runtime)
    paths = _reports(tmp_path, ("Documentation reports 12 reviewed items.",
                                "Observability reports p95 latency of 180ms."))
    peer = SchemaPeer()
    port = provider(peer)
    first, _ = _turn(runtime, "seed", QUERY + " My marker is cedar-752.", port, paths)
    shutil.copytree(runtime, control)
    paths = _reports(tmp_path, ("Documentation reports 13 reviewed items.",
                                "Observability reports p95 latency of 170ms."))
    second, _ = _turn(runtime, "memory", QUERY, port, paths, history=True)
    unknown, _ = _turn(control, "control", QUERY, port, paths)
    assert _annex_values(first, "Conversation recall: ") == [
        "Não identifiquei uma declaração sua para responder a essa parte; não sei."]
    assert _annex_values(second, "Conversation recall: ") == [
        'Você declarou anteriormente: "My marker is cedar-752."']
    assert _annex_values(second, "Analysis: ") == ["Reviewed items: 13; p95: 170ms."]
    assert _annex_values(unknown, "Conversation recall: ") == _annex_values(
        first, "Conversation recall: ")
    assert len(peer.requests) == 9
    assert all("cedar-752" not in json.dumps(row) for row in peer.requests[6:])


def test_ignored_generation_schema_still_hits_core_reused_id_guard(tmp_path):
    runtime = tmp_path / "runtime"
    _prepare(runtime)
    paths = _reports(tmp_path, ("Documentation reports 12 reviewed items.",
                                "Observability reports p95 latency of 180ms."))
    peer = SchemaPeer(ignore=True)
    _turn(runtime, "ignored", QUERY, provider(peer), paths, refused=True)
    assert len(peer.requests) == 2
    events = _isolated_core(runtime).observability_service.repository.list_events(limit=200)
    failures = [row for row in events if row.event_name == "response_synthesized"
                and row.payload.get("model_tool_loop_error_code") == "reused_call_id"]
    assert len(failures) == 1
