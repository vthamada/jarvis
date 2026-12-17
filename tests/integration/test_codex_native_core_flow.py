"""Provider/Core/read-only files/SQLite integration; no real model or account."""

from __future__ import annotations

import json
import shutil

import pytest
from inference_service.codex_native_provider import CodexNativeInferenceProvider
from operational_service.adapters.local_report_reader import LocalReportReader
from orchestrator_service.model_tool_loop import ModelToolLoopConfig
from test_grounded_recall_synthesis_flow import _RecordPeer, _reports
from test_local_memory_control_flow import _annex_values
from test_structured_replay_conversation_flow import QUERY, _prepare, _readback

from apps.jarvis_console.collaboration_cli import OWNER
from apps.jarvis_console.voice_pilot import _isolated_core
from shared.model_inference import InferenceMessage, InferenceRequest

MODEL = "gpt-6.1-sol"


def _turn(runtime, identity, query, port, paths, *, history=False, refused=False):
    config = ModelToolLoopConfig(
        port=port,
        model=MODEL,
        reader=LocalReportReader(paths),
        grounded_recall=True,
        max_tool_calls=2,
        expected_provider_id="codex_native_app_server_experiment",
        expected_evidence_mode="injected_transport",
    )
    service = _isolated_core(runtime).collaboration_for(
        OWNER,
        authorized=True,
        model_bindings={"local": config},
        include_agent_memory=history,
    )
    service.delegate(
        task_id=identity, group_id="project", from_agent_id="lead", to_agent_id="writer", task=query
    )
    if refused:
        with pytest.raises(ValueError, match="^collaboration_refused$"):
            service.run_task(task_id=identity)
        assert service.get_task(task_id=identity)["status"] == "running"
        assert not any(row["task_id"] == identity for row in service.messages(group_id="project"))
        return None
    task = service.run_task(task_id=identity)
    status, _ = _readback(runtime, task)
    assert status["model_tool_loop_status"] == "completed"
    assert status["model_tool_loop_evidence_mode"] == "injected_transport"
    return task, status


class ProposalTransport:
    """A deterministic peer at the process boundary, not a model implementation."""

    def __init__(self, *, forbidden_tool=False, assistant_source=False):
        self.requests = []
        self.forbidden_tool = forbidden_tool
        self.assistant_source = assistant_source

    def __call__(self, payload, **_options):
        self.requests.append(payload)
        (message,) = payload["messages"]
        peer_request = InferenceRequest(
            "fixture", MODEL, (InferenceMessage(message["role"], message["content"]),)
        )
        proposal = _RecordPeer(assistant_source=self.assistant_source).infer(peer_request).text
        if self.forbidden_tool:
            proposal = json.dumps(
                {
                    "kind": "tool_call",
                    "call_id": "forbidden",
                    "tool": "shell",
                    "arguments": {"resource_id": "documentation"},
                }
            )
        return json.dumps(
            {
                "model": payload["model"],
                "status": "completed",
                "text": proposal,
                "input_tokens": None,
                "output_tokens": None,
            }
        ).encode()


def port(peer):
    return CodexNativeInferenceProvider(
        peer, model=MODEL, authorized=True, bound_tool_progress=True
    )


def test_codex_proposals_keep_core_memory_two_turns_restart_and_control(tmp_path):
    runtime, control = tmp_path / "seed/runtime", tmp_path / "control/runtime"
    _prepare(runtime)
    paths = _reports(
        tmp_path,
        ("Documentation reports 12 reviewed items.", "Observability reports p95 latency of 180ms."),
    )
    peer = ProposalTransport()
    first, first_status = _turn(
        runtime, "seed", QUERY + " My marker is willow-643.", port(peer), paths
    )
    shutil.copytree(runtime, control)
    paths = _reports(
        tmp_path,
        ("Documentation reports 13 reviewed items.", "Observability reports p95 latency of 170ms."),
    )
    second, status = _turn(runtime, "memory", QUERY, port(peer), paths, history=True)
    unknown, control_status = _turn(control, "control", QUERY, port(peer), paths)
    not_found = "Não identifiquei uma declaração sua para responder a essa parte; não sei."
    assert _annex_values(first, "Conversation recall: ") == [not_found]
    assert _annex_values(second, "Conversation recall: ") == [
        'Você declarou anteriormente: "My marker is willow-643."',
    ]
    assert _annex_values(second, "Analysis: ") == ["Reviewed items: 13; p95: 170ms."]
    assert _annex_values(unknown, "Conversation recall: ") == [not_found]
    for current in (first_status, status, control_status):
        assert current["model_tool_loop_status"] == "completed"
        assert current["model_tool_loop_observation_count"] == 2
    assert len(peer.requests) == 9
    assert all("willow-643" not in json.dumps(row) for row in peer.requests[6:])
    # A JSON proposal is ordinary text. Only the unchanged Core may execute it.
    assert all(
        set(row) == {"model", "messages", "instructions", "output_schema", "max_output_chars"}
        for row in peer.requests
    )


def test_codex_output_cannot_add_a_native_or_unknown_tool(tmp_path):
    runtime = tmp_path / "runtime"
    _prepare(runtime)
    paths = _reports(
        tmp_path,
        ("Documentation reports 12 reviewed items.", "Observability reports p95 latency of 180ms."),
    )
    peer = ProposalTransport(forbidden_tool=True)
    _turn(runtime, "forbidden", QUERY, port(peer), paths, refused=True)
    assert len(peer.requests) == 1
    core = _isolated_core(runtime)
    events = core.observability_service.repository.list_events(limit=200)
    assert not any(
        row.event_name in {"model_tool_loop_tool_authorized", "model_tool_loop_tool_observed"}
        for row in events
    )
    failures = [
        row
        for row in events
        if row.event_name == "response_synthesized"
        and row.payload.get("model_tool_loop_error_code") == "tool_not_allowed"
    ]
    assert len(failures) == 1
    assert failures[0].payload["model_tool_loop_observation_count"] == 0


def test_codex_recall_cannot_promote_assistant_to_user_evidence(tmp_path):
    runtime = tmp_path / "runtime"
    _prepare(runtime)
    paths = _reports(
        tmp_path,
        ("Documentation reports 12 reviewed items.", "Observability reports p95 latency of 180ms."),
    )
    peer = ProposalTransport()
    _turn(runtime, "seed", QUERY, port(peer), paths)
    peer.assistant_source = True
    _turn(runtime, "invalid", QUERY, port(peer), paths, history=True, refused=True)
    assert len(peer.requests) == 6
    events = _isolated_core(runtime).observability_service.repository.list_events(limit=400)
    failures = [
        row
        for row in events
        if row.event_name == "response_synthesized"
        and row.payload.get("model_tool_loop_error_code") == "invalid_recall_message"
    ]
    assert len(failures) == 1
    assert failures[0].payload["model_tool_loop_recall_characters"] == 0
