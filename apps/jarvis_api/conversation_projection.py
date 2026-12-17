"""Read-only metadata projection of the exact canonical tool-loop renderer.

Not a model-output parser, source verifier, memory store or authority grant.
The caller must first bind the final and synthesis metadata to the same
persisted Core response/events. MB229 generative annexes are not accepted here.
"""

from __future__ import annotations

import json
import re

from synthesis_engine.generative_analysis import _literal

from apps.jarvis_api.contracts import MAX_RESPONSE_CHARACTERS, LocalWebRejected
from shared.reviewed_knowledge import GENERATIVE_ANALYSIS_MARKER

_FIELDS = (
    "model_tool_loop_status",
    "model_tool_loop_error_code",
    "model_tool_loop_evidence_mode",
    "model_tool_loop_observation_count",
    "model_tool_loop_analysis_characters",
    "model_tool_loop_recall_characters",
)
_NOT_COMPLETED = {"disabled", "withheld", "refused", "failed", "cancelled", "timed_out"}
_RESOURCE = re.compile(r"[A-Za-z0-9_-]{1,64}\Z", re.ASCII)
_HEADER = GENERATIVE_ANALYSIS_MARKER.rstrip("\n")


def _invalid():
    raise LocalWebRejected("analysis_invalid") from None


def _text(value, maximum):
    if (
        type(value) is not str
        or not 1 <= len(value) <= maximum
        or not value.strip()
        or "\x00" in value
    ):
        _invalid()
    value.encode("utf-8", errors="strict")
    return value


def _decode(line, label, maximum):
    if not line.startswith(label):
        _invalid()
    encoded = line[len(label) :]
    value, end = json.JSONDecoder().raw_decode(encoded)
    _text(value, maximum)
    if end != len(encoded) or encoded != _literal(value):
        _invalid()
    return value


def _canonical_sections(final, *, partial=False):
    """Decode the single exact renderer, shared by metadata and narration."""
    analysis, recall, citations = _canonical_details(final, partial=partial)
    return analysis, recall, {resource for resource, _ in citations}


def _canonical_details(final, *, partial=False):
    """Keep each exact resource/quote pair, including multiple quotes per report."""
    if final.count(_HEADER) != 1:
        _invalid()
    prefix, separator, section = final.partition("\n\n" + GENERATIVE_ANALYSIS_MARKER)
    if not separator or not prefix.strip():
        _invalid()
    lines = section.split("\n")
    if len(lines) not in ({3, 5, 7} if partial else {4, 6, 8, 10}):
        _invalid()
    analysis = _decode(lines[0], "Analysis: ", 4000)
    rendered = "Analysis: " + _literal(analysis)
    citations = []
    for index in range(1, len(lines) if partial else len(lines) - 1, 2):
        resource = _decode(lines[index], "Selected report: ", 80)
        quote = _decode(lines[index + 1], "Observed quote: ", 512)
        if _RESOURCE.fullmatch(resource) is None or (
            partial and any(resource == previous for previous, _ in citations)
        ):
            _invalid()
        citations.append((resource, quote))
        rendered += "\nSelected report: " + _literal(resource)
        rendered += "\nObserved quote: " + _literal(quote)
    recall = ""
    if not partial:
        recall = _decode(lines[-1], "Conversation recall: ", 8192)
        rendered += "\nConversation recall: " + _literal(recall)
    if section != rendered:
        _invalid()
    return analysis, recall, citations


def conversation_metadata(final, synthesis, *, expected_evidence, resource_ids):
    """Validate canonical tool-loop text and return only six bounded fields.

    Completed grounded turns have one analysis, one to four report/quote pairs
    and one final recall literal. Several citations may refer to one observed
    resource; distinct referenced resources cannot exceed the observation count.
    Non-completed statuses expose only a fixed generic diagnostic, never Core or
    provider errors. Counts are Unicode code points, with no normalization.
    """
    try:
        _text(final, MAX_RESPONSE_CHARACTERS)
        if (
            expected_evidence not in {"live", "injected_transport"}
            or type(expected_evidence) is not str
            or type(resource_ids) not in {tuple, list, set, frozenset}
            or not 1 <= len(resource_ids) <= 3
            or any(
                type(item) is not str or _RESOURCE.fullmatch(item) is None for item in resource_ids
            )
            or len(set(resource_ids)) != len(resource_ids)
            or type(synthesis) is not dict
            or any(key not in synthesis for key in _FIELDS)
        ):
            _invalid()
        status, code, evidence, observations, analysis_count, recall_count = (
            synthesis[key] for key in _FIELDS
        )
        if (
            type(status) is not str
            or status not in _NOT_COMPLETED | {"completed"}
            or (code is not None and type(code) is not str)
            or any(type(count) is not int for count in (observations, analysis_count, recall_count))
        ):
            _invalid()
        if status != "completed":
            if (
                _HEADER in final
                or evidence is not None
                or observations != 0
                or analysis_count != 0
                or recall_count != 0
            ):
                _invalid()
            return {
                "conversation_status": "not_completed",
                "conversation_error_code": "conversation_not_completed",
                "conversation_evidence_mode": None,
                "conversation_observation_count": 0,
                "conversation_analysis_characters": 0,
                "conversation_recall_characters": 0,
            }
        if (
            code is not None
            or type(evidence) is not str
            or evidence != expected_evidence
            or not 1 <= observations <= 3
            or not 1 <= analysis_count <= 4000
            or not 1 <= recall_count <= 8192
            or final.count(_HEADER) != 1
        ):
            _invalid()
        analysis, recall, resources = _canonical_sections(final)
        if (
            not resources.issubset(resource_ids)
            or len(resources) > observations
            or len(analysis) != analysis_count
            or len(recall) != recall_count
        ):
            _invalid()
        return {
            "conversation_status": "completed",
            "conversation_error_code": None,
            "conversation_evidence_mode": evidence,
            "conversation_observation_count": observations,
            "conversation_analysis_characters": analysis_count,
            "conversation_recall_characters": recall_count,
        }
    except LocalWebRejected:
        raise
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        UnicodeError,
        RecursionError,
        OverflowError,
    ):
        _invalid()


def conversation_narration(result, *, adaptive=False):
    """Read-only speech of a server-owned completed native conversation result.

    This does not establish ticket, account, provenance or source authority. The
    caller must obtain the result from the authenticated analysis service and
    require its native conversation schema first. The same strict renderer and
    metadata checks are reused; no model, summary, normalization or repair runs.
    A malformed or ineligible projection returns None for canonical fallback.
    """
    fields = {
        "query", "response_text", "intent", "governance_decision", "memory_record_ref",
        "timestamp", "evidence_mode", "generative_status", "authority",
        "conversation_status", "conversation_error_code", "conversation_evidence_mode",
        "conversation_observation_count", "conversation_analysis_characters",
        "conversation_recall_characters",
    }
    try:
        if (type(result) is not dict or set(result) != fields
                or result["intent"] != ("general_assistance" if adaptive else "analysis")
                or result["governance_decision"] != "allow"
                or result["evidence_mode"] != "core_local"
                or result["generative_status"] != "disabled" or result["authority"] != "none"
                or result["conversation_status"] != "completed"):
            return None
        final = _text(result["response_text"], MAX_RESPONSE_CHARACTERS)
        analysis, recall, resources = _canonical_sections(final)
        synthesis = dict(zip(_FIELDS, (
            result["conversation_status"], result["conversation_error_code"],
            result["conversation_evidence_mode"], result["conversation_observation_count"],
            result["conversation_analysis_characters"], result["conversation_recall_characters"],
        ), strict=True))
        conversation_metadata(final, synthesis,
                              expected_evidence=result["conversation_evidence_mode"],
                              resource_ids=tuple(sorted(resources)))
        not_found = "Não identifiquei uma declaração sua para responder a essa parte; não sei."
        if recall != not_found:
            prefix = "Você declarou anteriormente: "
            if not recall.startswith(prefix):
                return None
            encoded = recall[len(prefix):]
            quote, end = json.JSONDecoder().raw_decode(encoded)
            _text(quote, 1024)
            if end != len(encoded) or json.dumps(quote, ensure_ascii=True) != encoded:
                return None
            recall = prefix + "“" + quote + "”"
        narration = analysis + "\n\n" + recall
        if len(narration) > 6000:
            return None
        return narration
    except (LocalWebRejected, ValueError, TypeError, KeyError, IndexError, UnicodeError,
            RecursionError, OverflowError):
        return None
