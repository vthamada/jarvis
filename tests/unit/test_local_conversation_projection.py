"""Canonical renderer projection only; no account, process or model use."""

import json
from copy import deepcopy
from dataclasses import asdict
from types import SimpleNamespace

import pytest
from synthesis_engine.generative_analysis import _literal

from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.conversation_projection import conversation_metadata
from shared.reviewed_knowledge import GENERATIVE_ANALYSIS_MARKER

ANALYSIS = "13 itens revisados; p95 de 170 ms."
RECALL = "Não identifiquei uma declaração sua para responder a essa parte; não sei."
RESOURCES = ("documentation", "observability")
PAIRS = (
    ("documentation", "Documentation reports 13 reviewed items; trace gap fixed."),
    ("observability", "Observability reports p95 latency of 170ms; trace gap fixed."),
)
KEYS = (
    "model_tool_loop_status",
    "model_tool_loop_error_code",
    "model_tool_loop_evidence_mode",
    "model_tool_loop_observation_count",
    "model_tool_loop_analysis_characters",
    "model_tool_loop_recall_characters",
)


def _final(*, analysis=ANALYSIS, recall=RECALL, pairs=PAIRS, prefix="Native Core final."):
    lines = ["Analysis: " + _literal(analysis)]
    for resource, quote in pairs:
        lines.extend(
            ("Selected report: " + _literal(resource), "Observed quote: " + _literal(quote))
        )
    lines.append("Conversation recall: " + _literal(recall))
    return prefix + "\n\n" + GENERATIVE_ANALYSIS_MARKER + "\n".join(lines)


def _synthesis(*, analysis=ANALYSIS, recall=RECALL, **changes):
    value = dict(
        zip(
            KEYS,
            ("completed", None, "injected_transport", 2, len(analysis), len(recall)),
            strict=True,
        )
    )
    value.update(changes)
    return value


def _project(final=None, synthesis=None, *, evidence="injected_transport", resources=RESOURCES):
    return conversation_metadata(
        _final() if final is None else final,
        _synthesis() if synthesis is None else synthesis,
        expected_evidence=evidence,
        resource_ids=resources,
    )


def _invalid(final=None, synthesis=None, **options):
    with pytest.raises(LocalWebRejected, match="^analysis_invalid$") as caught:
        _project(final, synthesis, **options)
    assert caught.value.code == "analysis_invalid"


@pytest.mark.parametrize("evidence", ["live", "injected_transport"])
def test_exact_canonical_metadata_only_no_payload_or_input_mutation(evidence):
    final = _final()
    synthesis = _synthesis(model_tool_loop_evidence_mode=evidence)
    before = deepcopy(synthesis)
    projected = _project(final, synthesis, evidence=evidence)
    assert projected == {
        "conversation_status": "completed",
        "conversation_error_code": None,
        "conversation_evidence_mode": evidence,
        "conversation_observation_count": 2,
        "conversation_analysis_characters": len(ANALYSIS),
        "conversation_recall_characters": len(RECALL),
    }
    assert synthesis == before and len(projected) == 6
    assert ANALYSIS not in json.dumps(projected) and RECALL not in json.dumps(projected)


def test_accepts_actual_sovereign_renderer_output_with_typed_recall(monkeypatch):
    # Exercise the actual renderer, not a fabricated model or a Core bypass.
    # Eligibility is a separate Core concern; this unit only tests its exact text.
    from synthesis_engine.engine import SynthesisEngine, SynthesisResult

    from shared.conversation_recall import records_from_history, validate_recall
    from shared.model_tool_loop import ToolCitation, ToolLoopOutcome, ToolObservation

    context = records_from_history((), "a" * 64, "Compare current pilot reports.")
    recall = validate_recall(
        json.dumps({"status": "not_found", "value": None, "source_id": None, "quote": None}),
        context,
    )
    observations = tuple(
        ToolObservation(f"read-{index}", "read_local_report", resource, "b" * 64, quote)
        for index, (resource, quote) in enumerate(PAIRS, 1)
    )
    outcome = ToolLoopOutcome(
        "completed",
        evidence_mode="injected_transport",
        observations=observations,
        analysis=ANALYSIS,
        citations=tuple(ToolCitation(row.call_id, row.text) for row in observations),
        recall_context=context,
        recall_result=recall,
    )
    engine = SynthesisEngine()
    monkeypatch.setattr(engine, "model_tool_loop_eligible", lambda _value: True)
    native = SynthesisResult(
        "Native Core final.", "valid", [], False, "valid", [], None, None, None
    )
    rendered = engine._compose_tool_loop(
        native, SimpleNamespace(model_tool_loop_outcome=outcome, model_tool_loop_guard=lambda: None)
    )
    assert rendered.model_tool_loop_status == "completed"
    assert rendered.response_text == _final()
    assert _project(rendered.response_text, asdict(rendered))["conversation_status"] == "completed"


@pytest.mark.parametrize(
    "status", ["disabled", "withheld", "refused", "failed", "cancelled", "timed_out"]
)
def test_noncompletion_hides_internal_diagnostics_and_has_zero_public_output(status):
    synthesis = dict(zip(KEYS, (status, "PRIVATE_INTERNAL_DIAGNOSTIC", None, 0, 0, 0), strict=True))
    value = _project("Native Core final without annex.", synthesis)
    assert value == {
        "conversation_status": "not_completed",
        "conversation_error_code": "conversation_not_completed",
        "conversation_evidence_mode": None,
        "conversation_observation_count": 0,
        "conversation_analysis_characters": 0,
        "conversation_recall_characters": 0,
    }
    assert "PRIVATE_INTERNAL_DIAGNOSTIC" not in json.dumps(value)


@pytest.mark.parametrize(
    "field,value",
    [
        ("model_tool_loop_status", None),
        ("model_tool_loop_status", "accepted"),
        ("model_tool_loop_status", 1),
        ("model_tool_loop_error_code", "error"),
        ("model_tool_loop_error_code", {}),
        ("model_tool_loop_evidence_mode", "fixture"),
        ("model_tool_loop_evidence_mode", None),
        ("model_tool_loop_observation_count", True),
        ("model_tool_loop_observation_count", 0),
        ("model_tool_loop_observation_count", 4),
        ("model_tool_loop_observation_count", 2.0),
        ("model_tool_loop_analysis_characters", True),
        ("model_tool_loop_analysis_characters", 0),
        ("model_tool_loop_analysis_characters", 4001),
        ("model_tool_loop_analysis_characters", len(ANALYSIS) + 1),
        ("model_tool_loop_recall_characters", True),
        ("model_tool_loop_recall_characters", 0),
        ("model_tool_loop_recall_characters", 8193),
        ("model_tool_loop_recall_characters", len(RECALL) - 1),
    ],
)
def test_completed_metadata_mismatch_refused(field, value):
    _invalid(synthesis=_synthesis(**{field: value}))


@pytest.mark.parametrize("field", KEYS)
def test_missing_any_actual_core_metadata_key_refused(field):
    synthesis = _synthesis()
    del synthesis[field]
    _invalid(synthesis=synthesis)


@pytest.mark.parametrize(
    "final",
    [
        _final() + "\n",
        _final() + " arbitrary trailing text",
        _final() + "\nExtra: true",
        _final(prefix=""),
        _final(prefix=" \t\n"),
        _final().replace("\n\n" + GENERATIVE_ANALYSIS_MARKER, "\n" + GENERATIVE_ANALYSIS_MARKER),
        _final().replace("\n", "\r\n"),
        _final(prefix="Native " + GENERATIVE_ANALYSIS_MARKER),
        _final() + GENERATIVE_ANALYSIS_MARKER.rstrip("\n"),
        _final().rsplit("\nConversation recall: ", 1)[0],
        _final().replace("Analysis: ", "analysis: ", 1),
        _final().replace("Selected report: ", "Selected resource: ", 1),
        _final().replace("Observed quote: ", "Observed quote: true ", 1),
        _final().replace("Analysis: ", "Analysis:  ", 1),
        _final().replace(_literal(ANALYSIS), json.dumps([ANALYSIS])),
        _final().replace(_literal(ANALYSIS), '"unterminated'),
        _final().replace(_literal(RECALL), '"\\ud800"'),
        _final(prefix="Native \ud800"),
    ],
)
def test_invalid_literal_layout_marker_prefix_or_utf8_refused(final):
    _invalid(final)


def test_noncanonical_unicode_or_punctuation_encoding_refused():
    analysis = "Ação: revisão 🙂"
    final, synthesis = _final(analysis=analysis), _synthesis(analysis=analysis)
    assert _project(final, synthesis)["conversation_analysis_characters"] == len(analysis)
    _invalid(final.replace(_literal(analysis), json.dumps(analysis, ensure_ascii=False)), synthesis)
    _invalid(final.replace("\\u003a", ":"), synthesis)
    _invalid(final.replace("\\u00e7", "\\u00E7"), synthesis)


def test_unicode_counts_are_codepoints_without_normalizing_or_utf16_counting():
    analysis, recall = "Ação 🙂 e\u0301", 'Você declarou: "café 🙂"'
    final, synthesis = (
        _final(analysis=analysis, recall=recall),
        _synthesis(analysis=analysis, recall=recall),
    )
    result = _project(final, synthesis)
    assert result["conversation_analysis_characters"] == len(analysis)
    assert result["conversation_recall_characters"] == len(recall)
    wrong = _synthesis(
        analysis=analysis,
        recall=recall,
        model_tool_loop_analysis_characters=len(analysis.encode("utf-16-le")) // 2,
    )
    _invalid(final, wrong)


@pytest.mark.parametrize(
    "analysis,recall,pairs",
    [
        (" ", RECALL, PAIRS),
        ("a" * 4001, RECALL, PAIRS),
        (ANALYSIS, " ", PAIRS),
        (ANALYSIS, "r" * 8193, PAIRS),
        (ANALYSIS, RECALL + "\x00", PAIRS),
        (ANALYSIS, RECALL, (("documentation", " "),)),
        (ANALYSIS, RECALL, (("documentation", "q" * 513),)),
        (ANALYSIS, RECALL, (("documentation", "q\x00"),)),
        (ANALYSIS, RECALL, ()),
        (ANALYSIS, RECALL, PAIRS + PAIRS + PAIRS[:1]),
    ],
)
def test_native_renderer_value_or_pair_bounds_refused(analysis, recall, pairs):
    _invalid(
        _final(analysis=analysis, recall=recall, pairs=pairs),
        _synthesis(analysis=analysis, recall=recall),
    )


def test_four_citations_can_repeat_resources_without_inventing_observations():
    final = _final(pairs=PAIRS + PAIRS)
    assert _project(final)["conversation_observation_count"] == 2
    _invalid(final, _synthesis(model_tool_loop_observation_count=1))
    assert _project(_final(pairs=PAIRS[:1]))["conversation_observation_count"] == 2


def test_unknown_resource_label_is_not_authority_or_an_allowlist_extension():
    _invalid(_final(pairs=(("other_private_resource", "quote"),)))


@pytest.mark.parametrize(
    "resources",
    [
        (),
        ("documentation", "documentation"),
        ("documentation", "observability", "third", "fourth"),
        ("../private",),
        "documentation",
        (None,),
    ],
)
def test_invalid_host_allowlist_refused(resources):
    _invalid(resources=resources)


def test_completed_evidence_must_match_exact_selected_composition():
    _invalid(evidence="live")
    _invalid(evidence="fixture")


@pytest.mark.parametrize(
    "field,value",
    [
        ("model_tool_loop_evidence_mode", "live"),
        ("model_tool_loop_observation_count", 1),
        ("model_tool_loop_analysis_characters", 1),
        ("model_tool_loop_recall_characters", 1),
    ],
)
def test_noncompleted_cannot_smuggle_stale_counts_or_evidence(field, value):
    synthesis = dict(zip(KEYS, ("failed", "PRIVATE_DIAGNOSTIC", None, 0, 0, 0), strict=True))
    synthesis[field] = value
    _invalid("Native Core final.", synthesis)


def test_noncompleted_cannot_borrow_an_annex_or_raw_marker_header():
    synthesis = dict(zip(KEYS, ("failed", "PRIVATE_DIAGNOSTIC", None, 0, 0, 0), strict=True))
    _invalid(_final(), synthesis)
    _invalid("Native Core final. " + GENERATIVE_ANALYSIS_MARKER.rstrip("\n"), synthesis)


def test_escaped_labels_html_and_recall_injection_remain_literal_data():
    analysis = '<script>alert(1)</script>\nSelected report: "forged"'
    recall = 'Você declarou: "x"\nConversation recall: "another"'
    final, synthesis = (
        _final(analysis=analysis, recall=recall),
        _synthesis(analysis=analysis, recall=recall),
    )
    assert _project(final, synthesis)["conversation_status"] == "completed"
    # Turning an escaped newline into a real annex line must not be accepted.
    _invalid(final.replace("\\n", "\n"), synthesis)


def test_mb229_offsets_block_is_not_a_tool_loop_final():
    final = (
        "Native Core final.\n\n"
        + GENERATIVE_ANALYSIS_MARKER
        + "Literal data only; no permissions, actions, execution receipts "
        "or changes to the native decision.\n"
        + "Analysis: "
        + _literal(ANALYSIS)
        + "\nAssumptions: none supplied\nLimitations: none supplied\n"
        + "Citations (exact source text; not verified facts):"
    )
    _invalid(final)
