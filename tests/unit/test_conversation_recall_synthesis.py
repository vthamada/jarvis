"""Sovereign recall publication and legacy projection, without a model or network."""

import json
from dataclasses import replace

import pytest
from synthesis_engine.engine import SynthesisEngine
from test_generative_synthesis_scope import capture_input

from apps.jarvis_console.memory_recall_pilot import PilotContext
from apps.jarvis_console.voice_pilot import _isolated_core
from shared.conversation_recall import records_from_history, render_recall, validate_recall
from shared.model_tool_loop import ToolCitation, ToolHistoryTurn, ToolLoopOutcome, ToolObservation
from shared.reviewed_knowledge import GENERATIVE_ANALYSIS_MARKER, response_for_planning

ANALYSIS = "The current selected report records thirteen items."
REPORT = "Fresh selected report: thirteen reviewed items."


@pytest.fixture(scope="module")
def native_input(tmp_path_factory):
    core = _isolated_core(tmp_path_factory.mktemp("recall-synthesis"))
    contract = PilotContext("recall-subject", "recall-session").input(
        "recall-input", "Compare documentation and observability pilot reports.",
    )
    return capture_input(core, replace(contract, user_id=contract.canonical_user_ref))


def _pair(*, found=True):
    quote = 'My note is café <b>literal</b> [note](https://example.invalid).'
    context = records_from_history(
        (ToolHistoryTurn(quote, "Assistant conjecture only."),), "a" * 64,
        "Compare the current reports and recall what I said.",
    )
    proposal = ({"status": "found", "value": "café", "source_id": context.records[0].source_id,
                 "quote": quote} if found else {
                     "status": "not_found", "value": None, "source_id": None, "quote": None,
                 })
    return context, validate_recall(json.dumps(proposal), context)


def _outcome(**recall):
    return ToolLoopOutcome(
        status="completed", evidence_mode="fixture", analysis=ANALYSIS,
        observations=(ToolObservation(
            "current", "read_local_report", "documentation", "fp", REPORT,
        ),),
        citations=(ToolCitation("current", REPORT),), **recall,
    )


def _compose(value, outcome, guard=lambda: None):
    return SynthesisEngine().compose_result(replace(
        value, model_tool_loop_outcome=outcome, model_tool_loop_guard=guard,
    ))


@pytest.mark.parametrize("found", [True, False])
def test_recall_is_separate_core_owned_literal_tail_and_not_report_prose(native_input, found):
    context, recalled = _pair(found=found)
    outcome = _outcome(recall_context=context, recall_result=recalled)
    result = _compose(native_input, outcome)
    expected = render_recall(recalled, context)
    assert result.model_tool_loop_status == "completed"
    assert result.model_tool_loop_analysis_characters == len(ANALYSIS)
    assert result.model_tool_loop_recall_characters == len(expected)
    lines = result.response_text.partition(GENERATIVE_ANALYSIS_MARKER)[2].splitlines()
    assert len(lines) == 4
    assert json.loads(lines[0].removeprefix("Analysis: ")) == ANALYSIS
    assert json.loads(lines[-1].removeprefix("Conversation recall: ")) == expected
    assert "<b>" not in lines[-1] and "https://" not in lines[-1]
    planned = response_for_planning(result.response_text)
    assert ANALYSIS not in planned and "Conversation recall:" not in planned
    assert expected not in planned
    if not found:
        assert expected == (
            "Não identifiquei uma declaração sua para responder a essa parte; não sei."
        )


def test_legacy_synthesis_output_remains_byte_exact_without_recall(native_input):
    from synthesis_engine.generative_analysis import _literal

    native = SynthesisEngine().compose_result(native_input)
    result = _compose(native_input, _outcome())
    assert result.response_text == (
        native.response_text + "\n\n" + GENERATIVE_ANALYSIS_MARKER
        + "Analysis: " + _literal(ANALYSIS)
        + '\nSelected report: "documentation"\nObserved quote: ' + _literal(REPORT)
    )
    assert result.model_tool_loop_recall_characters == 0


@pytest.mark.parametrize("bad", ["context-only", "result-only", "foreign-context", "forged-proof"])
def test_invalid_or_partial_recall_refuses_entire_annex(native_input, bad):
    context, recalled = _pair()
    if bad == "context-only":
        recalled = None
    elif bad == "result-only":
        context = None
    elif bad == "foreign-context":
        context = records_from_history(
            (ToolHistoryTurn("Different user record.", "Different assistant record."),),
            "b" * 64, "Different query.",
        )
    else:
        recalled = replace(recalled, proof_sha256="0" * 64)
    result = _compose(native_input, _outcome(recall_context=context, recall_result=recalled))
    assert result.model_tool_loop_status == "refused"
    assert result.model_tool_loop_error_code == "invalid_conversation_recall"
    assert result.model_tool_loop_recall_characters == 0
    assert result.response_text == SynthesisEngine().compose_result(native_input).response_text


@pytest.mark.parametrize("code", ["cancelled", "timed_out", "context_changed"])
def test_existing_publication_guard_withholds_both_report_and_recall(native_input, code):
    context, recalled = _pair()
    calls = []

    def guard():
        calls.append(None)
        return code if len(calls) == 2 else None

    result = _compose(native_input, _outcome(recall_context=context, recall_result=recalled), guard)
    assert len(calls) == 2 and result.model_tool_loop_error_code == code
    assert result.model_tool_loop_recall_characters == 0
    assert GENERATIVE_ANALYSIS_MARKER not in result.response_text


def test_late_forged_recall_cannot_survive_final_publication_guard(native_input):
    context, recalled = _pair()
    calls = []

    def guard():
        calls.append(None)
        if len(calls) == 2:
            object.__setattr__(recalled, "quote", "Forged user quote.")
        return None

    result = _compose(native_input, _outcome(recall_context=context, recall_result=recalled), guard)
    assert result.model_tool_loop_error_code == "invalid_conversation_recall"
    assert result.model_tool_loop_recall_characters == 0
    assert GENERATIVE_ANALYSIS_MARKER not in result.response_text
