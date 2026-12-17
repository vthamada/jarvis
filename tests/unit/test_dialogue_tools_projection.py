"""The union reuses exact renderers, not lenient parsing of model output."""

from copy import deepcopy

import pytest
from synthesis_engine.generative_analysis import _literal
from test_local_conversation_projection import ANALYSIS, RECALL, RESOURCES, _final, _synthesis

from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.dialogue_tools_projection import (
    dialogue_tools_metadata,
    dialogue_tools_narration,
)
from shared.reviewed_knowledge import GENERATIVE_ANALYSIS_MARKER

REPLY = "Olá. Estou aqui para ajudar."


def case(kind="report_analysis", evidence="injected_transport"):
    if kind == "report_analysis":
        final, synthesis, intent = _final(), _synthesis(), "analysis"
        synthesis["model_tool_loop_evidence_mode"] = evidence
    else:
        final = ("Native Core final.\n\n" + GENERATIVE_ANALYSIS_MARKER
                 + "Dialogue reply: " + _literal(REPLY)
                 + "\nConversation recall: " + _literal(RECALL)
                 + "\nScope: conversation_only; no tools or external actions.")
        synthesis = {
            "model_tool_loop_status": "disabled", "model_dialogue_status": "completed",
            "model_dialogue_error_code": None, "model_dialogue_evidence_mode": evidence,
            "model_dialogue_reply_characters": len(REPLY),
            "model_dialogue_recall_characters": len(RECALL),
        }
        intent = "general_assistance"
    synthesis["intent"] = intent
    result = {"query": "Synthetic question.", "response_text": final, "intent": intent,
              "governance_decision": "allow", "memory_record_ref": "mem-record-01234567",
              "timestamp": "2026-11-04T12:00:00+00:00", "evidence_mode": "core_local",
              "generative_status": "disabled", "authority": "none"}
    metadata = dialogue_tools_metadata(final, synthesis, expected_evidence=evidence,
                                       resource_ids=RESOURCES)
    return result | metadata, synthesis


@pytest.mark.parametrize("kind", ["dialogue", "report_analysis"])
@pytest.mark.parametrize("evidence", ["injected_transport", "live"])
def test_union_keeps_canonical_text_and_returns_only_seven_metadata_fields(kind, evidence):
    result, synthesis = case(kind, evidence)
    before = deepcopy(synthesis)
    metadata = dialogue_tools_metadata(result["response_text"], synthesis,
                                       expected_evidence=evidence, resource_ids=RESOURCES)
    assert len(metadata) == 7 and metadata["dialogue_tools_reply_kind"] == kind
    assert metadata["dialogue_tools_status"] == "completed" and synthesis == before
    assert metadata["dialogue_tools_observation_count"] == (0 if kind == "dialogue" else 2)
    assert len(result) == 16
    assert dialogue_tools_narration(result) == (REPLY if kind == "dialogue" else ANALYSIS)


def test_two_active_native_branches_cannot_be_projected():
    result, synthesis = case()
    synthesis["model_dialogue_status"] = "completed"
    with pytest.raises(LocalWebRejected, match="analysis_invalid"):
        dialogue_tools_metadata(result["response_text"], synthesis,
                                expected_evidence="injected_transport", resource_ids=RESOURCES)


@pytest.mark.parametrize("kind", ["dialogue", "report_analysis"])
def test_branch_intent_cannot_be_reclassified_in_presentation(kind):
    result, synthesis = case(kind)
    synthesis["intent"] = "analysis" if kind == "dialogue" else "general_assistance"
    with pytest.raises(LocalWebRejected, match="analysis_invalid"):
        dialogue_tools_metadata(result["response_text"], synthesis,
                                expected_evidence="injected_transport", resource_ids=RESOURCES)


def test_report_failure_hides_diagnostic_without_fallback_or_citations():
    synthesis = _synthesis(model_tool_loop_status="failed",
                           model_tool_loop_error_code="private provider detail",
                           model_tool_loop_evidence_mode=None,
                           model_tool_loop_observation_count=0,
                           model_tool_loop_analysis_characters=0,
                           model_tool_loop_recall_characters=0)
    metadata = dialogue_tools_metadata(
        "Native failure without annex.", synthesis,
        expected_evidence="injected_transport", resource_ids=RESOURCES,
    )
    assert metadata == {
        "dialogue_tools_status": "not_completed",
        "dialogue_tools_error_code": "dialogue_tools_not_completed",
        "dialogue_tools_evidence_mode": None, "dialogue_tools_reply_kind": None,
        "dialogue_tools_observation_count": 0, "dialogue_tools_reply_characters": 0,
        "dialogue_tools_recall_characters": 0,
    }


@pytest.mark.parametrize("change", [
    {"dialogue_tools_status": "not_completed"}, {"dialogue_tools_error_code": "private"},
    {"dialogue_tools_reply_kind": "dialogue"}, {"dialogue_tools_reply_kind": "unknown"},
    {"dialogue_tools_observation_count": True}, {"dialogue_tools_observation_count": 0},
    {"dialogue_tools_reply_characters": 1}, {"dialogue_tools_evidence_mode": "fixture"},
    {"extra": True}, {"governance_decision": "allow_with_conditions"},
    {"response_text": "Unframed arbitrary response."},
])
def test_malformed_union_cannot_become_spoken_canonical_prefix(change):
    result, _ = case()
    result.update(change)
    assert dialogue_tools_narration(result) is None
