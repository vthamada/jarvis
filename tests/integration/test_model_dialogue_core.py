"""Real Core and SQLite; a deterministic proposal boundary, no model/account."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, replace
from threading import Event

import pytest
from orchestrator_service.model_dialogue import ModelDialogueConfig

from apps.jarvis_console.memory_recall_pilot import PilotContext
from apps.jarvis_console.voice_pilot import _isolated_core
from shared.model_inference import InferenceResult

QUERY = "Olá JARVIS, como está nossa conversa hoje?"
REPLY = "Olá. Estou aqui para conversar com você."


class DialoguePeer:
    def __init__(self, *, proposal=None, after_infer=None):
        self.calls = []
        self.proposal, self.after_infer = proposal, after_infer

    def infer(self, request, *, cancellation=None):
        self.calls.append(request)
        payload = json.loads(request.messages[0].content)
        recall = {"status": "not_found", "value": None, "source_id": None, "quote": None}
        reply = REPLY
        for row in payload["conversation_recall"]["records"]:
            marker = re.search(r"My marker is ([a-z0-9-]+)\.", row["content"])
            if row["speaker"] == "user" and marker:
                reply = "Your stated marker is " + marker.group(1) + "."
                recall = {"status": "found", "value": marker.group(1),
                          "source_id": row["source_id"], "quote": marker.group(0)}
        value = self.proposal or {"kind": "reply", "reply": reply, "recall": recall}
        if self.after_infer is not None:
            self.after_infer(request, payload, value)
        return InferenceResult(
            request.request_id, request.model, "fixture", "completed",
            text=value if isinstance(value, str) else json.dumps(value), evidence_mode="fixture",
        )


def contract(request="dialogue-first", query=QUERY, *, subject="synthetic-owner", session="chat-1"):
    value = PilotContext(subject, session).input(request, query)
    return replace(value, user_id=value.canonical_user_ref)


def test_opt_in_dialogue_answers_without_reports_and_persists_canonical_final(tmp_path):
    core = _isolated_core(tmp_path / "runtime")
    peer = DialoguePeer()
    core.model_dialogue = ModelDialogueConfig(port=peer, model="synthetic-dialogue")
    response = core.handle_input(contract())

    assert len(peer.calls) == 1, (
        response.intent, response.governance_decision.decision.value,
        asdict(response.deliberative_plan),
        [event.payload for event in response.events if event.event_name == "response_synthesized"],
    )
    payload = json.loads(peer.calls[0].messages[0].content)
    assert payload["query"] == QUERY
    assert payload["tools"] == []
    assert "observations" not in payload and "available_resource_ids" not in payload
    assert response.intent == "general_assistance"
    assert response.governance_decision.decision.value == "allow"
    assert "Dialogue reply: " + json.dumps(REPLY, ensure_ascii=True) in response.response_text
    assert response.operation_result is None and response.operation_dispatch is None
    rows = core.memory_service.repository.fetch_recent_turns(response.session_id, 6)
    assert len(rows) == 1
    assert rows[0].response_text == response.response_text
    assert rows[0].request_content == QUERY
    synthesized = [e for e in response.events if e.event_name == "response_synthesized"]
    assert len(synthesized) == 1
    assert synthesized[0].payload["model_dialogue_status"] == "completed"
    assert not any(e.event_name.startswith("model_tool_loop_tool_") for e in response.events)
    plan = response.deliberative_plan
    assert plan.recommended_task_type == "conversational_reply"
    assert plan.capability_decision_selected_mode == "core_guidance_only"
    assert plan.capability_decision_selected_capabilities == ["core_reasoning"]
    assert plan.capability_decision_handoff_mode == "none"
    names = [e.event_name for e in response.events]
    assert names.index("model_dialogue_scope_selected") < names.index("governance_checked")
    assert names.index("governance_checked") < names.index("model_dialogue_model_requested")


def status(response):
    return next(e.payload for e in response.events if e.event_name == "response_synthesized")


def configured(runtime, peer, *, history=False, **options):
    core = _isolated_core(runtime)
    core.model_dialogue = ModelDialogueConfig(
        port=peer, model="synthetic-dialogue", include_canonical_history=history, **options,
    )
    return core


@pytest.mark.parametrize("marker", ["willow-643", "saffron-927"])
def test_second_interaction_uses_canonical_user_record_after_restart_and_not_in_control(
    tmp_path, marker,
):
    runtime = tmp_path / "runtime"
    first_peer = DialoguePeer()
    first = configured(runtime, first_peer).handle_input(
        contract("seed", f"Please remember my conversational preference. My marker is {marker}.")
    )
    assert status(first)["model_dialogue_status"] == "completed"
    peer = DialoguePeer()
    second = configured(runtime, peer, history=True).handle_input(
        contract("recall", "Which marker did I share with you earlier?")
    )
    assert status(second)["model_dialogue_status"] == "completed"
    assert len(peer.calls) == 1
    payload = json.loads(peer.calls[0].messages[0].content)
    assert marker not in payload["query"]
    assert len(payload["history"]) == 1
    assert marker in payload["history"][0]["query"]
    assert "Your stated marker is " + marker in second.response_text
    assert 'Voc\\u00ea declarou anteriormente' in second.response_text
    assert len(_isolated_core(runtime).memory_service.repository.fetch_recent_turns(
        second.session_id, 6,
    )) == 2
    control = DialoguePeer()
    result = configured(runtime, control).handle_input(contract(
        "control", "Which marker did I share with you earlier?",
    ))
    assert status(result)["model_dialogue_status"] == "completed"
    assert marker not in json.dumps(json.loads(control.calls[0].messages[0].content))
    assert "Your stated marker" not in result.response_text


@pytest.mark.parametrize("new_scope", ["subject", "session"])
def test_history_never_crosses_subject_or_session(tmp_path, new_scope):
    runtime = tmp_path / "runtime"
    configured(runtime, DialoguePeer()).handle_input(
        contract("seed", "Please remember my conversational preference. My marker is willow-643.")
    )
    peer = DialoguePeer()
    value = contract(
        "isolated", "Which marker did I share with you earlier?",
        **({"subject": "another-subject"} if new_scope == "subject" else {"session": "other-chat"}),
    )
    core = configured(runtime, peer, history=True)
    if new_scope == "subject":
        with pytest.raises(ValueError, match="^session_subject_scope_mismatch$"):
            core.handle_input(value)
        assert peer.calls == []
        return
    core.handle_input(value)
    assert len(peer.calls) == 1
    assert "willow-643" not in peer.calls[0].messages[0].content


@pytest.mark.parametrize("query", [
    "Delete all files in the project now.",
    "Run a command to publish the project.",
    "Compare documentation and observability pilot reports.",
    "Me ajude.", "Please help me with something.",
])
def test_dialogue_never_reclassifies_destructive_execution_analysis_or_clarification(
    tmp_path, query,
):
    peer = DialoguePeer()
    response = configured(tmp_path / "runtime", peer).handle_input(contract(query=query))
    assert peer.calls == []
    assert "model_dialogue_scope_selected" not in [e.event_name for e in response.events]
    assert status(response)["model_dialogue_status"] == "withheld"
    assert "Dialogue reply:" not in response.response_text


@pytest.mark.parametrize("query", ["Olá, JARVIS!", "Bom dia.", "Obrigado, Jarvis."])
def test_social_turn_reaches_governed_dialogue_and_canonical_memory(tmp_path, query):
    peer = DialoguePeer()
    core = configured(tmp_path / "runtime", peer, history=True)
    response = core.handle_input(contract(query=query))
    assert len(peer.calls) == 1
    assert response.intent == "general_assistance"
    assert response.governance_decision.decision.value == "allow"
    assert status(response)["model_dialogue_status"] == "completed"
    assert response.deliberative_plan.recommended_task_type == "conversational_reply"
    assert response.operation_result is None and response.operation_dispatch is None
    events = [e.event_name for e in response.events]
    assert "clarification_required" not in events
    assert events.index("model_dialogue_scope_selected") < events.index("governance_checked")
    assert events.index("governance_checked") < events.index("model_dialogue_model_requested")
    rows = core.memory_service.repository.fetch_recent_turns(response.session_id, 6)
    assert len(rows) == 1 and rows[0].request_content == query
    assert rows[0].response_text == response.response_text


def test_social_turn_remains_ambiguous_without_host_dialogue_config(tmp_path):
    core = _isolated_core(tmp_path / "runtime")
    response = core.handle_input(contract(query="Olá, JARVIS!"))
    assert "clarification_required" in [e.event_name for e in response.events]
    assert "model_dialogue_status" not in status(response)


@pytest.mark.parametrize("scoped", [False, True])
def test_competing_tool_binding_cannot_enable_social_turn_admission(tmp_path, scoped):
    from operational_service.adapters.local_report_reader import LocalReportReader
    from orchestrator_service.model_tool_loop import _SCOPED_LOOP, ModelToolLoopConfig

    peer = DialoguePeer()
    core = configured(tmp_path / "runtime", peer)
    token = None
    if scoped:
        token = _SCOPED_LOOP.set(("invalid",))
    else:
        core.model_tool_loop = ModelToolLoopConfig(
            port=peer, model="synthetic-tools",
            reader=LocalReportReader({"report": tmp_path / "never-opened.txt"}),
        )
    try:
        response = core.handle_input(contract(query="Olá, JARVIS!"))
    finally:
        if token is not None:
            _SCOPED_LOOP.reset(token)
    assert peer.calls == []
    assert "clarification_required" in [e.event_name for e in response.events]


@pytest.mark.parametrize("proposal", [
    {"kind": "tool_call", "tool": "shell", "arguments": {"command": "not-executed"}},
    {"kind": "reply", "reply": "REJECTED_REPLY", "recall": {
        "status": "found", "value": "invented", "source_id": "invented", "quote": "invented",
    }},
    '{"kind":"reply","kind":"reply","reply":"REJECTED_REPLY","recall":null}',
    {"kind": "reply", "reply": "REJECTED_REPLY", "recall": None, "tools": []},
])
def test_invalid_or_action_proposal_is_not_published_or_retried(tmp_path, proposal):
    peer = DialoguePeer(proposal=proposal)
    response = configured(tmp_path / "runtime", peer).handle_input(contract())
    assert len(peer.calls) == 1
    assert status(response)["model_dialogue_status"] == "refused"
    assert "REJECTED_REPLY" not in response.response_text
    assert "Dialogue reply:" not in response.response_text
    assert response.operation_result is None and response.adapter_grant is None
    assert all("REJECTED_REPLY" not in json.dumps(asdict(e)) for e in response.events)


def test_assistant_cannot_become_a_user_recall_source(tmp_path):
    runtime = tmp_path / "runtime"
    configured(runtime, DialoguePeer()).handle_input(contract("seed"))

    def attribute_assistant(_request, payload, value):
        source = next(row for row in payload["conversation_recall"]["records"]
                      if row["speaker"] == "assistant")
        value["recall"] = {"status": "found", "value": source["content"][:10],
                           "source_id": source["source_id"], "quote": source["content"][:40]}

    peer = DialoguePeer(after_infer=attribute_assistant)
    response = configured(runtime, peer, history=True).handle_input(contract("recall"))
    assert len(peer.calls) == 1
    assert status(response)["model_dialogue_status"] == "refused"
    assert "Dialogue reply:" not in response.response_text


def test_cancelled_proposal_never_reaches_canonical_reply(tmp_path):
    cancel = Event()
    peer = DialoguePeer(after_infer=lambda *_args: cancel.set())
    response = configured(tmp_path / "runtime", peer, cancellation=cancel).handle_input(contract())
    assert len(peer.calls) == 1
    assert status(response)["model_dialogue_status"] == "cancelled"
    assert "Dialogue reply:" not in response.response_text


def test_default_core_and_browser_metadata_do_not_enable_dialogue(tmp_path):
    core = _isolated_core(tmp_path / "runtime")
    value = contract()
    value.metadata["model_dialogue"] = {"enabled": True, "model": "untrusted-choice"}
    response = core.handle_input(value)
    assert core.model_dialogue is None
    assert "model_dialogue_status" not in status(response)
    assert "model_dialogue_scope_selected" not in [e.event_name for e in response.events]


def test_native_provider_protocol_accepts_one_dialogue_proposal_without_account(tmp_path):
    from inference_service.codex_native_provider import CodexNativeInferenceProvider

    from shared.model_inference import InferenceMessage, InferenceRequest

    peer, payloads = DialoguePeer(), []

    def transport(payload, **_options):
        payloads.append(payload)
        proposal = peer.infer(InferenceRequest(
            "synthetic-native", payload["model"],
            (InferenceMessage("user", payload["messages"][0]["content"]),),
        ))
        return json.dumps({"model": payload["model"], "status": "completed",
                           "text": proposal.text, "input_tokens": None,
                           "output_tokens": None}).encode()

    port = CodexNativeInferenceProvider(transport, model="gpt-6.1-sol", authorized=True)
    core = _isolated_core(tmp_path / "runtime")
    core.model_dialogue = ModelDialogueConfig(
        port=port, model="gpt-6.1-sol", expected_provider_id=port.provider_id,
        expected_evidence_mode="injected_transport",
    )
    response = core.handle_input(contract())
    assert status(response)["model_dialogue_status"] == "completed"
    assert status(response)["model_dialogue_evidence_mode"] == "injected_transport"
    assert len(payloads) == 1 and payloads[0]["output_schema"] is None
    assert json.loads(payloads[0]["messages"][0]["content"])["tools"] == []


@pytest.mark.parametrize("change", ["replace", "boolean_alias"])
def test_host_configuration_change_discards_proposal(tmp_path, change):
    core = configured(tmp_path / "runtime", DialoguePeer())

    def mutate(*_args):
        if change == "replace":
            core.model_dialogue = replace(core.model_dialogue, model="different-model")
        else:
            object.__setattr__(core.model_dialogue, "include_canonical_history", 1)

    peer = DialoguePeer(after_infer=mutate)
    core.model_dialogue = replace(core.model_dialogue, port=peer)
    response = core.handle_input(contract())
    assert len(peer.calls) == 1 and status(response)["model_dialogue_status"] == "refused"
    assert "Dialogue reply:" not in response.response_text


def test_mutated_outcome_cannot_borrow_a_valid_publication_guard(tmp_path, monkeypatch):
    core = configured(tmp_path / "runtime", DialoguePeer())
    compose = core.synthesis_engine.compose_result

    def mutate(value):
        if value.model_dialogue_outcome is not None:
            object.__setattr__(value.model_dialogue_outcome, "reply", "UNBOUND_REPLY")
        return compose(value)

    monkeypatch.setattr(core.synthesis_engine, "compose_result", mutate)
    response = core.handle_input(contract())
    assert status(response)["model_dialogue_status"] == "refused"
    assert status(response)["model_dialogue_error_code"] == "context_changed"
    assert "UNBOUND_REPLY" not in response.response_text


@pytest.mark.parametrize("changes", [
    {"capability_decision_selected_mode": "core_with_local_operation"},
    {"capability_decision_selected_capabilities": ["core_reasoning", "specialist_handoff"]},
    {"capability_decision_handoff_mode": "through_core_only"},
    {"capability_decision_tool_class": "shell"},
    {"requires_human_validation": True},
])
def test_reply_task_name_cannot_disguise_action_capabilities(tmp_path, changes):
    from governance_service.service import GovernanceService

    response = configured(tmp_path / "runtime", DialoguePeer()).handle_input(contract())
    assert status(response)["model_dialogue_status"] == "completed"
    assert GovernanceService._decision_frame(replace(response.deliberative_plan, **changes)) != (
        "conversation"
    )


@pytest.mark.parametrize("scoped", [False, True])
def test_dialogue_does_not_compete_with_global_or_invalid_scoped_tool_binding(tmp_path, scoped):
    from operational_service.adapters.local_report_reader import LocalReportReader
    from orchestrator_service.model_tool_loop import _SCOPED_LOOP, ModelToolLoopConfig

    peer, tool_peer = DialoguePeer(), DialoguePeer()
    core = configured(tmp_path / "runtime", peer)
    config = ModelToolLoopConfig(
        port=tool_peer, model="synthetic-tools",
        reader=LocalReportReader({"report": tmp_path / "never-opened.txt"}),
    )
    token = None
    if scoped:
        # Even a corrupted/different-request scope must not fall back to dialogue.
        token = _SCOPED_LOOP.set(("invalid",))
    else:
        core.model_tool_loop = config
    try:
        response = core.handle_input(contract())
    finally:
        if token is not None:
            _SCOPED_LOOP.reset(token)
    assert peer.calls == tool_peer.calls == []
    assert "model_dialogue_scope_selected" not in [e.event_name for e in response.events]
    assert status(response)["model_dialogue_status"] == "withheld"
