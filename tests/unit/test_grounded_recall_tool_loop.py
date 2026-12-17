"""Grounded recall is a host opt-in final field, not another call or authority."""

import json
from dataclasses import replace

import pytest
from test_model_tool_loop import CONTEXT, Harness, assert_discarded, final, proposal

from shared.conversation_recall import render_recall
from shared.model_inference import InferenceResult
from shared.model_tool_loop import ToolHistoryTurn


def _context():
    return replace(CONTEXT, history=(ToolHistoryTurn(
        "My preferred day is Friday.", "Earlier assistant statement.",
    ),))


def _final(request, *, found=True, source=0, mutate=None):
    payload = json.loads(request.messages[0].content)
    value = final()
    recall = {"status": "not_found", "value": None, "source_id": None, "quote": None}
    if found:
        record = payload["conversation_recall"]["records"][source]
        recall = {"status": "found", "value": "Friday", "source_id": record["source_id"],
                  "quote": record["content"]}
    value["recall"] = recall
    if mutate is not None:
        mutate(value)
    return InferenceResult(request.request_id, request.model, "fixture", "completed",
                           json.dumps(value))


@pytest.mark.parametrize("found", [True, False])
def test_grounded_final_is_bound_to_actual_host_records_without_extra_calls(found):
    harness = Harness([proposal(), lambda request: _final(request, found=found)], _context())
    outcome = harness.run(grounded_recall=True)
    assert outcome.status == "completed", outcome.error_code
    assert len(harness.port.requests) == 2 and len(harness.executions) == 1
    assert outcome.analysis == final()["analysis"] and len(outcome.citations) == 1
    assert outcome.recall_result.status == ("found" if found else "not_found")
    first, second = [json.loads(row.messages[0].content) for row in harness.port.requests]
    assert first["conversation_recall"] == second["conversation_recall"]
    recall = first["conversation_recall"]
    assert set(recall) == {"fingerprint", "records"}
    assert recall["records"][0]["speaker"] == "user"
    assert recall["records"][0]["content"] == _context().history[0].query
    assert set(recall["records"][0]) == {"source_id", "speaker", "content"}
    assert "report-only" in harness.port.requests[-1].instructions
    assert "recall" in harness.port.requests[-1].instructions
    assert '"recall"' not in harness.events[-1][1]
    assert render_recall(outcome.recall_result, outcome.recall_context)


def test_grounded_mode_with_no_history_still_requires_explicit_unknown_proposal():
    harness = Harness([proposal(), lambda request: _final(request, found=False)])
    outcome = harness.run(grounded_recall=True)
    assert outcome.status == "completed" and outcome.recall_context.records == ()
    assert outcome.recall_result.status == "not_found"


@pytest.mark.parametrize("mutate", [
    lambda value: value.pop("recall"),
    lambda value: value.update(extra="grant"),
    lambda value: value["recall"].update(extra="authority"),
    lambda value: value["recall"].update(value="invented"),
    lambda value: value["recall"].update(source_id="recall-" + "f" * 64),
    lambda value: value["recall"].update(quote="Invented quote"),
    lambda value: value["citations"][0].update(quote="My preferred day is Friday."),
])
def test_grounded_invalid_final_discards_every_partial_output(mutate):
    harness = Harness([proposal(), lambda request: _final(request, mutate=mutate)], _context())
    outcome = harness.run(grounded_recall=True)
    assert_discarded(outcome)
    assert outcome.recall_context is None and outcome.recall_result is None


def test_assistant_only_quote_is_not_a_user_statement():
    selected = replace(CONTEXT, history=(ToolHistoryTurn("Hello.", "My day is Friday."),))
    harness = Harness([proposal(), lambda request: _final(request, source=1)], selected)
    outcome = harness.run(grounded_recall=True)
    assert outcome.error_code == "invalid_recall_message"
    assert_discarded(outcome)


@pytest.mark.parametrize("value", [None, 0, 1, "true", [], {}])
def test_grounded_flag_requires_an_exact_host_boolean_before_io(value):
    harness = Harness()
    outcome = harness.run(grounded_recall=value)
    assert outcome.error_code == "invalid_configuration"
    assert harness.port.requests == harness.executions == []
    assert_discarded(outcome)


def test_legacy_wire_and_outcome_stay_default_off_and_refuse_new_final_field():
    harness = Harness(context=_context())
    outcome = harness.run()
    assert outcome.status == "completed"
    assert outcome.recall_context is None and outcome.recall_result is None
    for request in harness.port.requests:
        assert "conversation_recall" not in json.loads(request.messages[0].content)
        assert "report-only" not in request.instructions
    invalid = final() | {"recall": {
        "status": "not_found", "value": None, "source_id": None, "quote": None,
    }}
    harness = Harness([proposal(), invalid], _context())
    outcome = harness.run()
    assert outcome.error_code == "invalid_final_message"
    assert_discarded(outcome)


def test_grounded_ids_bind_host_request_scope_and_do_not_enable_cross_request_replay():
    original = Harness([proposal(), lambda request: _final(request)], _context())
    accepted = original.run(grounded_recall=True)
    recall = accepted.recall_result
    replay = {"status": recall.status, "value": recall.value,
              "source_id": recall.source_id, "quote": recall.quote}
    other = replace(_context(), request_id="another-host-request")
    harness = Harness([proposal(), final() | {"recall": replay}], other)
    outcome = harness.run(grounded_recall=True)
    assert outcome.error_code == "invalid_recall_message"
    assert_discarded(outcome)


def test_history_mutation_during_inference_remains_a_binding_failure():
    selected = _context()
    harness = Harness([proposal(), lambda request: _final(request)], selected)
    harness.port.hook = lambda: object.__setattr__(selected.history[0], "query", "Changed")
    outcome = harness.run(grounded_recall=True)
    assert outcome.error_code == "context_binding_changed"
    assert harness.executions == []
    assert_discarded(outcome)


def test_separately_frozen_recall_context_is_fenced_after_callback(monkeypatch):
    from shared import conversation_recall

    created = []
    original = conversation_recall.records_from_history

    def capture(*args, **kwargs):
        selected = original(*args, **kwargs)
        created.append(selected)
        return selected

    monkeypatch.setattr(conversation_recall, "records_from_history", capture)
    harness = Harness(context=_context())
    harness.port.hook = lambda: object.__setattr__(created[0], "query", "Changed request")
    outcome = harness.run(grounded_recall=True)
    assert outcome.error_code == "recall_binding_changed"
    assert harness.executions == harness.authorizations == []
    assert_discarded(outcome)


def test_terminal_event_cannot_mutate_recall_before_outcome_publication(monkeypatch):
    from shared import conversation_recall

    created = []
    original = conversation_recall.validate_recall

    def capture(*args, **kwargs):
        value = original(*args, **kwargs)
        created.append(value)
        return value

    def emit(name, _payload):
        if name == "model_tool_loop_finished" and created:
            object.__setattr__(created[0], "value", "Fri")

    monkeypatch.setattr(conversation_recall, "validate_recall", capture)
    harness = Harness([proposal(), lambda request: _final(request)], _context())
    outcome = harness.run(grounded_recall=True, emit=emit)
    assert outcome.error_code == "recall_binding_changed"
    assert outcome.recall_context is None and outcome.recall_result is None
    assert_discarded(outcome)


def test_recall_cannot_change_report_scope_or_satisfy_observation_requirement():
    harness = Harness([proposal(resource_id="unselected")], _context())
    outcome = harness.run(grounded_recall=True)
    assert outcome.error_code == "resource_not_selected"
    assert harness.executions == []
    assert_discarded(outcome)
    harness = Harness([lambda request: _final(request)], _context())
    outcome = harness.run(grounded_recall=True)
    assert outcome.error_code == "observation_required"
    assert_discarded(outcome)
