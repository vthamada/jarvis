"""Exact read-side projection of a persisted Core dialogue, never model parsing."""

import json

from apps.jarvis_api.contracts import MAX_RESPONSE_CHARACTERS, LocalWebRejected
from apps.jarvis_api.conversation_projection import _HEADER, _decode, _invalid, _text
from shared.reviewed_knowledge import GENERATIVE_ANALYSIS_MARKER

_FIELDS = (
    "model_dialogue_status",
    "model_dialogue_error_code",
    "model_dialogue_evidence_mode",
    "model_dialogue_reply_characters",
    "model_dialogue_recall_characters",
)
_SCOPE = "Scope: conversation_only; no tools or external actions."
_NOT_COMPLETED = {"disabled", "withheld", "refused", "failed", "cancelled", "timed_out"}


def canonical_dialogue_sections(final):
    _text(final, MAX_RESPONSE_CHARACTERS)
    if final.count(_HEADER) != 1:
        _invalid()
    prefix, separator, section = final.partition("\n\n" + GENERATIVE_ANALYSIS_MARKER)
    if not separator or not prefix.strip():
        _invalid()
    lines = section.split("\n")
    if len(lines) != 3 or lines[-1] != _SCOPE:
        _invalid()
    return (
        _decode(lines[0], "Dialogue reply: ", 4000),
        _decode(lines[1], "Conversation recall: ", 8192),
    )


def dialogue_metadata(final, synthesis, *, expected_evidence):
    """Caller must already bind this final and event to one canonical Core turn."""
    try:
        _text(final, MAX_RESPONSE_CHARACTERS)
        if (
            type(expected_evidence) is not str
            or expected_evidence not in {"live", "injected_transport"}
            or type(synthesis) is not dict
            or any(key not in synthesis for key in _FIELDS)
            or synthesis.get("model_tool_loop_status") != "disabled"
        ):
            _invalid()
        status, code, evidence, reply_count, recall_count = (synthesis[key] for key in _FIELDS)
        if (
            type(status) is not str
            or status not in _NOT_COMPLETED | {"completed"}
            or (code is not None and type(code) is not str)
            or type(reply_count) is not int
            or type(recall_count) is not int
        ):
            _invalid()
        if status != "completed":
            if _HEADER in final or evidence is not None or reply_count != 0 or recall_count != 0:
                _invalid()
            return {
                "dialogue_status": "not_completed",
                "dialogue_error_code": "dialogue_not_completed",
                "dialogue_evidence_mode": None,
                "dialogue_reply_characters": 0,
                "dialogue_recall_characters": 0,
            }
        if (
            code is not None
            or evidence != expected_evidence
            or not 1 <= reply_count <= 4000
            or not 1 <= recall_count <= 8192
        ):
            _invalid()
        reply, recall = canonical_dialogue_sections(final)
        if len(reply) != reply_count or len(recall) != recall_count:
            _invalid()
        return {
            "dialogue_status": "completed",
            "dialogue_error_code": None,
            "dialogue_evidence_mode": evidence,
            "dialogue_reply_characters": reply_count,
            "dialogue_recall_characters": recall_count,
        }
    except LocalWebRejected:
        raise
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        UnicodeError,
        OverflowError,
        RecursionError,
    ):
        _invalid()


def dialogue_narration(result):
    """Exact reply only; caller must bind the server-owned ticket and schema first."""
    fields = {
        "query",
        "response_text",
        "intent",
        "governance_decision",
        "memory_record_ref",
        "timestamp",
        "evidence_mode",
        "generative_status",
        "authority",
        "dialogue_status",
        "dialogue_error_code",
        "dialogue_evidence_mode",
        "dialogue_reply_characters",
        "dialogue_recall_characters",
    }
    try:
        if (
            type(result) is not dict
            or set(result) != fields
            or result["intent"] != "general_assistance"
            or result["governance_decision"] != "allow"
            or result["evidence_mode"] != "core_local"
            or result["generative_status"] != "disabled"
            or result["authority"] != "none"
            or result["dialogue_status"] != "completed"
        ):
            return None
        synthesis = {"model_" + key: result[key] for key in fields if key.startswith("dialogue_")}
        synthesis["model_tool_loop_status"] = "disabled"
        dialogue_metadata(
            result["response_text"], synthesis, expected_evidence=result["dialogue_evidence_mode"]
        )
        reply, recall = canonical_dialogue_sections(result["response_text"])
        if recall != "Não identifiquei uma declaração sua para responder a essa parte; não sei.":
            prefix = "Você declarou anteriormente: "
            if not recall.startswith(prefix):
                return None
            encoded = recall[len(prefix) :]
            quote, end = json.JSONDecoder().raw_decode(encoded)
            _text(quote, 1024)
            if end != len(encoded) or json.dumps(quote, ensure_ascii=True) != encoded:
                return None
        return reply
    except (
        LocalWebRejected,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        UnicodeError,
        RecursionError,
        OverflowError,
    ):
        return None
