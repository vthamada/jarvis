"""Closed, opt-in progress-bound schemas; never a tool grant or output repair.

Only host-selected progress narrows the existing report/recall schema. The
Core retains authorization, fresh-ID validation, observations and publication.
This module authenticates neither message origin nor semantic recall quality.
"""

from __future__ import annotations

import json

from apps.jarvis_hermes.replay import _build_memory_context_block, build_replay_messages
from inference_service.native_tool_format import _identifier, _object, _progress, _text
from inference_service.tool_loop_format import (
    _agent_reply_profile,
    _matches,
    tool_loop_grounded_recall,
    tool_loop_response_format,
)

_CONTEXT_ERROR = "invalid_progress_context"
_FORMAT_ERROR = "invalid_progress_response_format"
_FIELDS = {"query", "available_resource_ids", "tool", "continuation", "observations"}
_OPTIONAL = {"history", "agent_context", "conversation_recall"}
_MARKER = "__jarvis_progress_payload__"
_PREFIX, _SUFFIX = _build_memory_context_block(_MARKER).split(_MARKER)


def _invalid(*_args):
    raise ValueError(_CONTEXT_ERROR)


def _pairs(values):
    result = {}
    for key, value in values:
        if key in result:
            _invalid()
        result[key] = value
    return result


def _loads(content):
    value = json.loads(content, object_pairs_hook=_pairs, parse_constant=_invalid)
    # Also reject overflowed floats and invalid Unicode in unused data fields.
    json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8", "strict")
    return value


def _messages_context(messages, *, allow_legacy_phase=False):
    if type(messages) is not list or not 1 <= len(messages) <= 8:
        _invalid()
    for index, message in enumerate(messages):
        if (not _object(message, {"role", "content"})
                or type(message["role"]) is not str
                or message["role"] not in {"system", "user", "assistant"}
                or (message["role"] == "system" and index != 0)):
            _invalid()
        _text(message["content"], 32_000)
    body = messages[1:] if messages[0]["role"] == "system" else messages
    if not body or body[-1]["role"] != "user":
        _invalid()
    content = body[-1]["content"]
    # Only the exact final Hermes sidecar is progress; never scan history,
    # current query, source text, system text or an arbitrary embedded block.
    query, separator, fenced = content.rpartition("\n\n" + _PREFIX)
    if separator:
        if not fenced.endswith(_SUFFIX):
            _invalid()
        raw = fenced[:-len(_SUFFIX)]
        metadata = _loads(raw)
        if (type(metadata) is not dict or "query" in metadata or "history" in metadata
                or raw != json.dumps(metadata, ensure_ascii=False, allow_nan=False,
                                      separators=(",", ":"))):
            _invalid()
        # Reconstruct using the existing attributed replay, with exact prefix
        # roles/content. This excludes sidecar searches in historical messages.
        canonical = build_replay_messages(body[:-1], query, raw)
        if not _matches(body, canonical):
            _invalid()
        value = {"query": query, **metadata}
        if body[:-1]:
            value["history"] = [
                {"query": body[index]["content"], "response": body[index + 1]["content"]}
                for index in range(0, len(body) - 1, 2)
            ]
    else:
        if len(body) != 1:
            _invalid()
        value = _loads(content)
        if allow_legacy_phase and type(value) is dict and "continuation" not in value:
            _agent_reply_profile(value)
            return value
        # A direct v1 phase need not carry a catalog. Only the fixed-schema
        # transport can request this path; it still validates the exact phase
        # and recall projection. Never relax replay, reply or adaptive inputs.
        progress = value.get("continuation") if type(value) is dict else None
        if (allow_legacy_phase and type(progress) is dict
                and "required_unread_resource_ids" not in progress
                and type(progress.get("allowed_response_kinds")) is list
                and "reply" not in progress["allowed_response_kinds"]):
            return value
    if (type(value) is not dict or not _FIELDS <= set(value)
            or not set(value) <= _FIELDS | _OPTIONAL):
        _invalid()
    _text(value["query"], 4000)
    return value


def _context(messages):
    value = _messages_context(messages)
    resources, observations = value["available_resource_ids"], value["observations"]
    if (type(resources) is not list or not 1 <= len(resources) <= 32
            or any(not _identifier(resource) for resource in resources)
            or len(set(resources)) != len(resources)
            or not _object(value["tool"], {"name", "read_only"})
            or type(value["tool"]["name"]) is not str
            or value["tool"]["name"] != "read_local_report"
            or value["tool"]["read_only"] is not True
            or type(observations) is not list or len(observations) > 3):
        _invalid()
    calls, observed = [], []
    for item in observations:
        if (not _object(item, {"call_id", "tool", "resource_id", "text"})
                or not _identifier(item["call_id"]) or item["call_id"] in calls
                or type(item["tool"]) is not str or item["tool"] != "read_local_report"
                or not _identifier(item["resource_id"])
                or item["resource_id"] not in resources):
            _invalid()
        _text(item["text"], 8192)
        calls.append(item["call_id"])
        if item["resource_id"] not in observed:
            observed.append(item["resource_id"])
    # Reuse the already tested strict native progress contract. This validates
    # all counters/lists/action/suggestion, not just a convenient subset.
    _progress(value["continuation"], resources, calls, observed)
    grounded = tool_loop_grounded_recall(json.dumps(value, ensure_ascii=False, allow_nan=False))
    return value["continuation"], calls, grounded


def progress_response_format(messages: list[dict[str, str]]) -> dict[str, object]:
    """Return a fresh fixed-family schema narrowed to validated current progress.

    With unread resources and remaining budget, one unused suggested ID and
    unread resources are advertised. Otherwise only a cited final is offered.
    Actual response enforcement and tool permissions remain Core concerns.
    """
    try:
        progress, calls, grounded = _context(messages)
        reading = bool(progress["remaining_tool_calls"] and progress["unread_resource_ids"])
        if not reading and not calls:
            _invalid()
        result = tool_loop_response_format(
            ("tool_call",) if reading else ("final",), grounded_recall=grounded,
        )
        result["json_schema"]["name"] = (
            "jarvis_tool_loop_progress_recall_v1" if grounded
            else "jarvis_tool_loop_progress_v1"
        )
        properties = result["json_schema"]["schema"]["anyOf"][0]["properties"]
        if reading:
            properties["call_id"]["enum"] = [progress["suggested_call_id"]]
            properties["arguments"]["properties"]["resource_id"]["enum"] = list(
                progress["unread_resource_ids"],
            )
        else:
            properties["citations"]["items"]["properties"]["call_id"]["enum"] = list(calls)
        return result
    except (ValueError, TypeError, KeyError, UnicodeError, OverflowError, RecursionError):
        raise ValueError(_CONTEXT_ERROR) from None


def progress_format_state(schema, messages: list[dict[str, str]]) -> tuple:
    """Reconstruct and compare the entire closed schema; include enum values.

    No arbitrary JSON Schema or best-effort matching is accepted. Repeated
    validation against messages fences drift, not a malicious originating host.
    """
    try:
        expected = progress_response_format(messages)
        if not _matches(schema, expected):
            raise ValueError
        branch = expected["json_schema"]["schema"]["anyOf"][0]["properties"]
        kind = branch["kind"]["enum"][0]
        read_id, resources, cited_ids = None, (), ()
        if kind == "tool_call":
            read_id = branch["call_id"]["enum"][0]
            resources = tuple(branch["arguments"]["properties"]["resource_id"]["enum"])
        else:
            cited_ids = tuple(branch["citations"]["items"]["properties"]["call_id"]["enum"])
        return expected["json_schema"]["name"], (kind,), read_id, resources, cited_ids
    except (ValueError, TypeError, KeyError, UnicodeError, OverflowError, RecursionError):
        raise ValueError(_FORMAT_ERROR) from None
