"""Bounded dialogue proposal invariants, independent of any account or model."""

import json
from dataclasses import replace
from threading import Event

import pytest
from orchestrator_service.model_dialogue import ModelDialogueConfig
from planning_engine.engine import PlanningContext, PlanningEngine

from shared.model_dialogue import run_dialogue
from shared.model_inference import InferenceResult
from shared.model_tool_loop import ToolLoopContext

QUERY = "Tell me a short fictional story about a paper boat."
REPLY = "The paper boat crossed a tiny imaginary sea."
NOT_FOUND = {"status": "not_found", "value": None, "source_id": None, "quote": None}


class Peer:
    def __init__(self, value=None, *, callback=None):
        self.value = value if value is not None else {
            "kind": "reply", "reply": REPLY, "recall": dict(NOT_FOUND),
        }
        self.callback, self.calls = callback, []

    def infer(self, request, *, cancellation=None):
        self.calls.append(request)
        result = InferenceResult(request.request_id, request.model, "fixture", "completed",
                                 text=(self.value if isinstance(self.value, str)
                                       else json.dumps(self.value)), evidence_mode="fixture")
        return self.callback(request, result) if self.callback else result


def run(peer, *, context=None, **options):
    return run_dialogue(peer, model="synthetic-dialogue",
                       context=context or ToolLoopContext("request-1", QUERY, "binding-1"),
                       eligible=options.pop("eligible", lambda: True),
                       emit=options.pop("emit", lambda *_args: None), **options)


def test_single_proposal_has_no_tools_and_does_not_require_report_evidence():
    peer, events = Peer(), []
    outcome = run(peer, emit=lambda name, payload: events.append((name, payload)))
    assert outcome.status == "completed" and outcome.reply == REPLY
    assert len(peer.calls) == 1
    payload = json.loads(peer.calls[0].messages[0].content)
    assert payload == {"query": QUERY, "tools": [], "conversation_recall": {
        "fingerprint": outcome.recall_context.fingerprint, "records": [],
    }}
    assert REPLY not in repr(outcome)
    assert all(REPLY not in json.dumps(event) for event in events)


@pytest.mark.parametrize("proposal", [
    "{}", "[]", "null", "not JSON", "```json\n{}\n```",
    '{"kind":"reply","kind":"reply","reply":"x","recall":null}',
    '{"kind":"reply","reply":"x","recall":NaN}',
    {"kind": "tool_call", "tool": "read_local_report", "resource_id": "unselected"},
    {"kind": "reply", "reply": "", "recall": NOT_FOUND},
    {"kind": "reply", "reply": "x" * 4001, "recall": NOT_FOUND},
    {"kind": "reply", "reply": "x\x00", "recall": NOT_FOUND},
    {"kind": "reply", "reply": "\ud800", "recall": NOT_FOUND},
    {"kind": "reply", "reply": "x", "recall": NOT_FOUND, "tools": []},
    {"kind": "reply", "reply": "x", "recall": {**NOT_FOUND, "value": "invented"}},
])
def test_malformed_proposals_have_no_partial_reply_or_retry(proposal):
    peer = Peer(proposal)
    outcome = run(peer)
    assert outcome.status == "refused"
    assert outcome.reply == "" and outcome.recall_result is None
    assert len(peer.calls) == 1


@pytest.mark.parametrize("field,value", [
    ("request_id", "other-request"), ("model", "other-model"),
    ("provider_id", "other-provider"), ("evidence_mode", "injected_transport"),
])
def test_provider_result_must_match_the_exact_request(field, value):
    peer = Peer(callback=lambda _request, result: replace(result, **{field: value}))
    outcome = run(peer)
    assert outcome.status == "refused" and outcome.error_code == "inference_binding_mismatch"
    assert outcome.reply == "" and len(peer.calls) == 1


def test_request_and_context_mutation_are_refused():
    for target in ("request", "context"):
        context = ToolLoopContext("request-1", QUERY, "binding-1")

        def mutate(request, result):
            object.__setattr__(request if target == "request" else context,
                               "instructions" if target == "request" else "query", "changed")
            return result

        peer = Peer(callback=mutate)
        outcome = run(peer, context=context)
        assert outcome.status == "refused" and outcome.reply == ""
        assert len(peer.calls) == 1


def test_cancellation_before_inference_burns_no_attempt():
    cancellation = Event()
    cancellation.set()
    peer = Peer()
    outcome = run(peer, cancellation=cancellation)
    assert outcome.status == "cancelled" and peer.calls == []


def test_late_output_is_discarded_and_never_retried():
    tick = [0.0]

    def late(_request, result):
        tick[0] = 11.0
        return result

    peer = Peer(callback=late)
    outcome = run(peer, timeout_seconds=10.0, clock=lambda: tick[0])
    assert outcome.status == "timed_out" and outcome.reply == "" and len(peer.calls) == 1


def test_event_failure_and_revoked_admission_fail_closed():
    def broken_sink(*_args):
        raise OSError("synthetic sink failure")

    peer = Peer()
    outcome = run(peer, emit=broken_sink)
    assert outcome.status == "failed" and outcome.error_code == "event_sink_failed"
    assert peer.calls == []
    allowed = [True]
    peer = Peer(callback=lambda _request, result: (allowed.__setitem__(0, False) or result))
    outcome = run(peer, eligible=lambda: allowed[0])
    assert outcome.status == "refused" and outcome.reply == "" and len(peer.calls) == 1


def test_report_resources_cannot_be_smuggled_into_conversation():
    peer = Peer()
    result = run(peer, context=ToolLoopContext("request-1", QUERY, "binding", ("report",)))
    assert result.status == "refused" and peer.calls == []


@pytest.mark.parametrize("options", [
    {"model": ""}, {"model": True}, {"port": None},
    {"timeout_seconds": 0}, {"timeout_seconds": True}, {"timeout_seconds": float("nan")},
    {"timeout_seconds": float("inf")}, {"timeout_seconds": 121},
    {"include_canonical_history": 1}, {"expected_evidence_mode": "unverified"},
    {"expected_evidence_mode": []}, {"expected_provider_id": "has spaces"},
    {"cancellation": object()}, {"clock": None},
])
def test_invalid_host_configuration_is_not_admitted(options):
    with pytest.raises(ValueError, match="^invalid_dialogue_configuration$"):
        ModelDialogueConfig(**({"port": Peer(), "model": "synthetic-dialogue"} | options))


def planning_context(**options):
    return PlanningContext(**({
        "intent": "general_assistance", "query": QUERY, "recovered_context": [],
        "active_domains": [], "active_minds": [], "knowledge_snippets": [], "risk_markers": [],
        "requires_clarification": False, "preferred_response_mode": "direct_guidance",
        "conversation_only": True,
    } | options))


@pytest.mark.parametrize("options", [
    {"conversation_only": 1}, {"intent": "execution"}, {"intent": "analysis"},
    {"requires_clarification": True}, {"risk_markers": ["high"]},
    {"mission_id": "mission"}, {"preferred_response_mode": "plan_and_operate"},
])
def test_planner_conversation_constraint_never_downgrades_an_action_or_ambiguity(options):
    with pytest.raises(ValueError, match="^invalid_conversation_planning_scope$"):
        PlanningEngine().build_task_plan(planning_context(**options))
