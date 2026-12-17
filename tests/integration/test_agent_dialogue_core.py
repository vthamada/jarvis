"""Role-aware conversations keep canonical memory and read-only tools in one Core."""

import json
from dataclasses import replace

import pytest
from operational_service.adapters.local_report_reader import LocalReportReader
from orchestrator_service.model_dialogue import ModelDialogueConfig
from orchestrator_service.model_tool_loop import ModelToolLoopConfig
from test_model_dialogue_core import contract

from apps.jarvis_console.voice_pilot import _isolated_core
from shared.model_inference import InferenceResult
from shared.model_tool_loop import ToolAgentContext

GREETING = "Olá, JARVIS!"
QUERY = "Compare documentation and observability pilot reports."
NOT_FOUND = {"status": "not_found", "value": None, "source_id": None, "quote": None}


class RolePeer:
    """A scripted boundary checks payload routing, not real model obedience."""

    def __init__(self, *, after=None):
        self.calls, self.after = [], after

    def infer(self, request, *, cancellation=None):
        payload = json.loads(request.messages[0].content)
        self.calls.append(payload)
        records = payload["conversation_recall"]["records"]
        sources = [record for record in records if record["speaker"] == "user"]
        recall = NOT_FOUND
        if sources:
            source = sources[0]
            recall = {"status": "found", "value": source["content"],
                      "source_id": source["source_id"], "quote": source["content"]}
        if payload.get("tools") == []:
            proposal = {"kind": "reply", "reply": "Estou aqui para ajudar.", "recall": recall}
        elif payload["continuation"]["unread_resource_ids"]:
            proposal = {"kind": "tool_call", "call_id": "read-" + str(len(self.calls)),
                        "tool": "read_local_report", "arguments": {
                            "resource_id": payload["continuation"]["unread_resource_ids"][0],
                        }}
        else:
            observed = payload["observations"]
            proposal = {"kind": "final", "analysis": " ".join(row["text"] for row in observed),
                        "citations": [{"call_id": row["call_id"], "quote": row["text"]}
                                      for row in observed], "recall": recall}
        if self.after:
            self.after()
        return InferenceResult(request.request_id, request.model, "fixture", "completed",
                               text=json.dumps(proposal), evidence_mode="fixture")


def status(response):
    return next(event.payload for event in response.events
                if event.event_name == "response_synthesized")


def profile(tmp_path, peer, *, lexical):
    paths = {name: tmp_path / (name + ".txt") for name in ("documentation", "observability")}
    paths["documentation"].write_text("Documentation has 13 reviewed items.", encoding="utf-8")
    paths["observability"].write_text("Observability p95 is 170ms.", encoding="utf-8")
    tools = ModelToolLoopConfig(
        port=peer, model="synthetic-host", reader=LocalReportReader(paths), max_tool_calls=2,
        grounded_recall=True, include_canonical_history=True, include_lexical_history=lexical,
    )
    return ModelDialogueConfig(
        port=peer, model="synthetic-host", report_tools=tools,
        include_canonical_history=True, include_lexical_history=lexical,
        agent_context=ToolAgentContext("agent-researcher", "Explain report differences clearly."),
    )


@pytest.mark.parametrize("lexical", [False, True])
def test_agent_role_reaches_tools_and_memory_then_other_conversation_is_isolated(tmp_path, lexical):
    core, peer = _isolated_core(tmp_path / "runtime"), RolePeer()
    core.model_dialogue = profile(tmp_path, peer, lexical=lexical)
    first = core.handle_input(contract("agent-greeting", GREETING, session="agent-chat-a"))
    assert status(first)["model_dialogue_status"] == "completed"
    second = core.handle_input(contract("agent-reports", QUERY, session="agent-chat-a"))
    assert status(second)["model_tool_loop_status"] == "completed"
    assert status(second)["model_tool_loop_observation_count"] == 2
    assert len(peer.calls) == 4
    for payload in peer.calls:
        assert payload["agent_context"]["agent_id"] == "agent-researcher"
        assert payload["agent_context"]["authority"] == "none"
    for payload in peer.calls[1:]:
        assert any(row["speaker"] == "user" and row["content"] == GREETING
                   for row in payload["conversation_recall"]["records"])
        assert all("Explain report differences" not in row["content"]
                   for row in payload["conversation_recall"]["records"])
    assert second.operation_result is second.operation_dispatch is None
    assert core.model_tool_loop is None
    original = core.memory_service.repository.fetch_recent_turns(first.session_id, 6)
    assert len(original) == 2
    assert [row.request_content for row in original] == [GREETING, QUERY]

    core.model_dialogue = replace(
        core.model_dialogue, agent_context=ToolAgentContext("agent-reviewer", "Review clearly."),
    )
    third = core.handle_input(contract("agent-control", GREETING, session="agent-chat-b"))
    assert status(third)["model_dialogue_status"] == "completed"
    assert peer.calls[-1]["agent_context"]["agent_id"] == "agent-reviewer"
    assert peer.calls[-1]["conversation_recall"]["records"] == []
    assert core.memory_service.repository.fetch_recent_turns(first.session_id, 6) == original


def test_role_changed_after_model_response_cannot_be_published(tmp_path):
    core, peer = _isolated_core(tmp_path / "runtime"), RolePeer()
    core.model_dialogue = profile(tmp_path, peer, lexical=True)
    peer.after = lambda: object.__setattr__(core.model_dialogue.agent_context, "role", "Different")
    response = core.handle_input(contract("agent-mutated", GREETING))
    assert status(response)["model_dialogue_status"] == "refused"
    assert "Dialogue reply:" not in response.response_text
    assert len(peer.calls) == 1


def test_role_changed_during_report_turn_does_not_fall_back_or_publish_analysis(tmp_path):
    core, peer = _isolated_core(tmp_path / "runtime"), RolePeer()
    core.model_dialogue = profile(tmp_path, peer, lexical=True)
    peer.after = lambda: object.__setattr__(core.model_dialogue.agent_context, "role", "Different")
    response = core.handle_input(contract("agent-tool-mutated", QUERY))
    assert status(response)["model_tool_loop_status"] == "refused"
    assert "Analysis:" not in response.response_text
    assert "Dialogue reply:" not in response.response_text
    assert core.model_tool_loop is None and len(peer.calls) == 1


def test_native_provider_transports_agent_context_without_account_access(tmp_path):
    from inference_service.codex_native_provider import CodexNativeInferenceProvider

    payloads = []

    def transport(payload, **_options):
        payloads.append(payload)
        return json.dumps({
            "model": payload["model"], "status": "completed", "input_tokens": None,
            "output_tokens": None, "text": json.dumps({
                "kind": "reply", "reply": "Olá. Estou aqui.", "recall": NOT_FOUND,
            }),
        }).encode()

    port = CodexNativeInferenceProvider(transport, model="gpt-6.1-sol", authorized=True)
    core = _isolated_core(tmp_path / "runtime")
    core.model_dialogue = ModelDialogueConfig(
        port=port, model="gpt-6.1-sol", expected_provider_id=port.provider_id,
        expected_evidence_mode="injected_transport",
        agent_context=ToolAgentContext("agent-a", "Explain briefly."),
    )
    response = core.handle_input(contract("agent-native", GREETING))
    assert status(response)["model_dialogue_status"] == "completed"
    assert len(payloads) == 1 and payloads[0]["output_schema"] is None
    payload = json.loads(payloads[0]["messages"][0]["content"])
    assert payload["agent_context"]["role"] == "Explain briefly."
    assert payload["tools"] == [] and payload["conversation_recall"]["records"] == []
