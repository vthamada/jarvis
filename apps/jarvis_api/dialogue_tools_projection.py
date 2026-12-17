"""Read-side union of two unchanged sovereign renderers, never a new model loop."""

from apps.jarvis_api.contracts import MAX_RESPONSE_CHARACTERS, LocalWebRejected
from apps.jarvis_api.conversation_projection import (
    _canonical_sections,
    _invalid,
    _text,
    conversation_metadata,
    conversation_narration,
)
from apps.jarvis_api.dialogue_projection import dialogue_metadata, dialogue_narration

_BASE = {
    "query", "response_text", "intent", "governance_decision", "memory_record_ref",
    "timestamp", "evidence_mode", "generative_status", "authority",
}
_FIELDS = {
    "dialogue_tools_status", "dialogue_tools_error_code", "dialogue_tools_evidence_mode",
    "dialogue_tools_reply_kind", "dialogue_tools_observation_count",
    "dialogue_tools_reply_characters", "dialogue_tools_recall_characters",
}


def dialogue_tools_metadata(final, synthesis, *, expected_evidence, resource_ids, adaptive=False):
    """Called only after canonical response/event/store readback has succeeded.

    The host selects this union. Neither a model field nor the presence of a
    renderer heading authorizes a route; only one native outcome may be active.
    """
    try:
        _text(final, MAX_RESPONSE_CHARACTERS)
        if (type(synthesis) is not dict
                or adaptive and synthesis.get("intent") != "general_assistance"):
            _invalid()
        tool_status = synthesis.get("model_tool_loop_status")
        dialogue_status = synthesis.get("model_dialogue_status", "disabled")
        if tool_status != "disabled":
            if dialogue_status != "disabled":
                _invalid()
            if adaptive and tool_status == "partial":
                return _partial_metadata(final, synthesis, expected_evidence, resource_ids)
            projected = conversation_metadata(
                final, synthesis, expected_evidence=expected_evidence, resource_ids=resource_ids,
            )
            prefix, kind = "conversation", "report_analysis"
            observations = projected["conversation_observation_count"]
            reply_count = projected["conversation_analysis_characters"]
        else:
            projected = dialogue_metadata(final, synthesis, expected_evidence=expected_evidence)
            prefix, kind, observations = "dialogue", "dialogue", 0
            reply_count = projected["dialogue_reply_characters"]
        completed = projected[prefix + "_status"] == "completed"
        if completed and synthesis.get("intent") != (
            "analysis" if kind == "report_analysis" and not adaptive else "general_assistance"
        ):
            _invalid()
        return {
            "dialogue_tools_status": "completed" if completed else "not_completed",
            "dialogue_tools_error_code": None if completed else "dialogue_tools_not_completed",
            "dialogue_tools_evidence_mode": projected[prefix + "_evidence_mode"],
            "dialogue_tools_reply_kind": kind if completed else None,
            "dialogue_tools_observation_count": observations,
            "dialogue_tools_reply_characters": reply_count,
            "dialogue_tools_recall_characters": projected[prefix + "_recall_characters"],
        }
    except LocalWebRejected:
        raise
    except (ValueError, TypeError, KeyError, IndexError, UnicodeError,
            OverflowError, RecursionError):
        _invalid()


def _partial_metadata(final, synthesis, evidence, catalog):
    analysis, _, cited = _canonical_sections(final, partial=True)
    count = synthesis.get("model_tool_loop_observation_count")
    length = synthesis.get("model_tool_loop_analysis_characters")
    recall = synthesis.get("model_tool_loop_recall_characters")
    if (analysis != "Partial: lacuna na verificação das fontes. Apenas trechos confirmados."
            or type(count) is not int or count != len(cited) or not cited.issubset(catalog)
            or synthesis.get("model_tool_loop_error_code") != "report_gap"
            or evidence not in {"live", "injected_transport"}
            or evidence != synthesis.get("model_tool_loop_evidence_mode")
            or type(length) is not int or length != len(analysis)
            or type(recall) is not int or recall != 0):
        _invalid()
    return {
        "dialogue_tools_status": "partial", "dialogue_tools_error_code": "report_gap",
        "dialogue_tools_evidence_mode": evidence, "dialogue_tools_reply_kind": "report_analysis",
        "dialogue_tools_observation_count": count, "dialogue_tools_reply_characters": length,
        "dialogue_tools_recall_characters": 0,
    }


def dialogue_tools_narration(result, *, adaptive=False):
    """Exact reply/analysis only, from a server-owned ticket; never a client string.

    Preserve strict child framing/USER recall and deny instead of speaking the
    technical canonical prefix when the union is incomplete or malformed.
    """
    try:
        if (type(result) is not dict or set(result) != _BASE | _FIELDS
                or result["dialogue_tools_status"] != "completed"
                or result["dialogue_tools_error_code"] is not None
                or type(result["dialogue_tools_observation_count"]) is not int):
            return None
        child = {key: result[key] for key in _BASE}
        kind = result["dialogue_tools_reply_kind"]
        if kind == "dialogue":
            if result["dialogue_tools_observation_count"] != 0:
                return None
            child.update(
                dialogue_status="completed", dialogue_error_code=None,
                dialogue_evidence_mode=result["dialogue_tools_evidence_mode"],
                dialogue_reply_characters=result["dialogue_tools_reply_characters"],
                dialogue_recall_characters=result["dialogue_tools_recall_characters"],
            )
            return dialogue_narration(child)
        if kind != "report_analysis":
            return None
        child.update(
            conversation_status="completed", conversation_error_code=None,
            conversation_evidence_mode=result["dialogue_tools_evidence_mode"],
            conversation_observation_count=result["dialogue_tools_observation_count"],
            conversation_analysis_characters=result["dialogue_tools_reply_characters"],
            conversation_recall_characters=result["dialogue_tools_recall_characters"],
        )
        if conversation_narration(child, adaptive=adaptive) is None:
            return None
        reply, _recall, _resources = _canonical_sections(result["response_text"])
        return reply
    except (LocalWebRejected, ValueError, TypeError, KeyError, IndexError, UnicodeError,
            OverflowError, RecursionError):
        return None
