"""Fixed phase-bound report/recall generation hints, never Core authority.

This is not an arbitrary-schema interface or a replacement for the loop parser.
Host progress selects a variant; selected resources, fresh IDs and exact
citations remain Core checks. Endpoints may ignore even a phase-bound hint.
"""

from __future__ import annotations

import json
import re

TOOL_LOOP_SCHEMA_NAME = "jarvis_tool_loop_v1"
TOOL_LOOP_RECALL_SCHEMA_NAME = "jarvis_tool_loop_recall_v1"
TOOL_LOOP_EMPTY_RECALL_SCHEMA_NAME = "jarvis_tool_loop_no_history_v1"
_PHASE_KINDS = (("tool_call",), ("tool_call", "final"), ("final",))
_REPLY_CHOICE = ("tool_call", "reply")
_REPLY_ONLY = ("reply",)
_GROUNDED_KINDS = (*_PHASE_KINDS, _REPLY_CHOICE, _REPLY_ONLY)


def tool_loop_response_format(allowed_kinds=("tool_call", "final"), *,
                              grounded_recall=False, empty_recall=False) -> dict[str, object]:
    """Return a fresh, host-owned schema with no query, source or model fields."""
    if (type(allowed_kinds) is not tuple or any(type(kind) is not str for kind in allowed_kinds)
            or type(grounded_recall) is not bool or type(empty_recall) is not bool
            or empty_recall and (not grounded_recall or allowed_kinds == ("tool_call",))
            or allowed_kinds not in (_GROUNDED_KINDS if grounded_recall else _PHASE_KINDS)):
        raise ValueError("invalid_chat_response_format")

    def identifier():
        return {"type": "string", "minLength": 1, "maxLength": 80,
                "pattern": "^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$"}

    response_format = {
        "type": "json_schema",
        "json_schema": {
            "name": TOOL_LOOP_SCHEMA_NAME, "strict": True,
            "schema": {
                "type": "object",
                "anyOf": [
                    {
                        "type": "object",
                        "properties": {
                            "kind": {"enum": ["tool_call"]},
                            "call_id": identifier(),
                            "tool": {"enum": ["read_local_report"]},
                            "arguments": {
                                "type": "object",
                                "properties": {"resource_id": identifier()},
                                "required": ["resource_id"], "additionalProperties": False,
                            },
                        },
                        "required": ["kind", "call_id", "tool", "arguments"],
                        "additionalProperties": False,
                    },
                    {
                        "type": "object",
                        "properties": {
                            "kind": {"enum": ["final"]},
                            "analysis": {"type": "string", "minLength": 1, "maxLength": 4000},
                            "citations": {
                                "type": "array", "minItems": 1, "maxItems": 3,
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "call_id": identifier(),
                                        "quote": {"type": "string", "minLength": 1,
                                                  "maxLength": 512},
                                    },
                                    "required": ["call_id", "quote"],
                                    "additionalProperties": False,
                                },
                            },
                        },
                        "required": ["kind", "analysis", "citations"],
                        "additionalProperties": False,
                    },
                ],
            },
        },
    }
    schema = response_format["json_schema"]["schema"]
    if grounded_recall:
        response_format["json_schema"]["name"] = TOOL_LOOP_RECALL_SCHEMA_NAME
        final = schema["anyOf"][1]
        final["properties"]["recall"] = {
            "type": "object", "anyOf": [
                {
                    "type": "object", "properties": {
                        "status": {"enum": ["found"]},
                        "value": {"type": "string", "minLength": 1, "maxLength": 256},
                        "source_id": {"type": "string", "minLength": 71, "maxLength": 71,
                                      "pattern": "^recall-[0-9a-f]{64}$"},
                        "quote": {"type": "string", "minLength": 1, "maxLength": 1024},
                    },
                    "required": ["status", "value", "source_id", "quote"],
                    "additionalProperties": False,
                },
                {
                    "type": "object", "properties": {
                        "status": {"enum": ["not_found"]},
                        "value": {"type": "null"}, "source_id": {"type": "null"},
                        "quote": {"type": "null"},
                    },
                    "required": ["status", "value", "source_id", "quote"],
                    "additionalProperties": False,
                },
            ],
        }
        if empty_recall:
            # Reuse exactly the closed not_found branch. No candidate IDs,
            # reports or task text enter a schema; Core still checks the output.
            response_format["json_schema"]["name"] = TOOL_LOOP_EMPTY_RECALL_SCHEMA_NAME
            final["properties"]["recall"] = final["properties"]["recall"]["anyOf"][1]
        final["required"].append("recall")
        if allowed_kinds in (_REPLY_CHOICE, _REPLY_ONLY):
            schema["anyOf"][1] = {
                "type": "object",
                "properties": {
                    "kind": {"enum": ["reply"]},
                    "reply": {"type": "string", "minLength": 1, "maxLength": 4000},
                    "recall": final["properties"]["recall"],
                },
                "required": ["kind", "reply", "recall"],
                "additionalProperties": False,
            }
    schema["anyOf"] = [branch for branch in schema["anyOf"]
                       if branch["properties"]["kind"]["enum"][0] in allowed_kinds]
    return response_format


def _unique_object(pairs):
    result = {}
    for key, item in pairs:
        if key in result:
            raise ValueError("invalid_tool_loop_context")
        result[key] = item
    return result


def _invalid_constant(_value):
    raise ValueError("invalid_tool_loop_context")


def _recall_metadata(value):
    """Check projection shape/exact admitted history, never authenticate host scope."""
    if "conversation_recall" not in value:
        return False
    from shared.conversation_recall import conversation_recall_payload_state
    from shared.model_tool_loop import ToolHistoryTurn

    history = value.get("history", [])
    if (type(history) is not list or len(history) > 3
            or any(type(row) is not dict or set(row) != {"query", "response"} for row in history)):
        raise ValueError("invalid_tool_loop_context")
    pairs = tuple(ToolHistoryTurn(row["query"], row["response"]) for row in history)
    conversation_recall_payload_state(value["conversation_recall"], pairs)
    return True


def tool_loop_grounded_recall(content: str) -> bool:
    """Only explicit, validated host metadata selects the extra fixed family."""
    try:
        if type(content) is not str or not 1 <= len(content) <= 30_000:
            raise ValueError
        value = json.loads(content, object_pairs_hook=_unique_object,
                           parse_constant=_invalid_constant)
        json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8", "strict")
        if type(value) is not dict:
            raise ValueError
        return _recall_metadata(value)
    except (ValueError, TypeError, KeyError, UnicodeError, OverflowError, RecursionError):
        raise ValueError("invalid_tool_loop_context") from None


def _catalog_state(value):
    resources, observations = value.get("available_resource_ids"), value.get("observations")

    def identifier(item):
        return (type(item) is str and re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}", item, flags=re.ASCII,
        ) is not None)

    if (type(resources) is not list or not 1 <= len(resources) <= 32
            or any(not identifier(item) for item in resources)
            or len(set(resources)) != len(resources)
            or type(observations) is not list or len(observations) > 3):
        raise ValueError("invalid_tool_loop_context")
    calls, observed = [], []
    for item in observations:
        if (type(item) is not dict
                or set(item) != {"call_id", "tool", "resource_id", "text"}
                or not identifier(item["call_id"]) or item["call_id"] in calls
                or type(item["tool"]) is not str or item["tool"] != "read_local_report"
                or not identifier(item["resource_id"]) or item["resource_id"] not in resources
                or type(item["text"]) is not str or not item["text"].strip()
                or len(item["text"]) > 8192 or "\x00" in item["text"]):
            raise ValueError("invalid_tool_loop_context")
        calls.append(item["call_id"])
        if item["resource_id"] not in observed:
            observed.append(item["resource_id"])
    return resources, calls, observed


def _catalog_progress(value, *, choosing=False):
    """Validate a phase against observations, not query/source wording.

    This consistency check is not evidence authentication or a Core permission.
    The Core still owns observations, exact citations, grants and publication.
    """
    resources, calls, observed = _catalog_state(value)
    progress = value["continuation"]
    remaining = progress.get("remaining_tool_calls")
    if (progress.get("used_call_ids") != calls
            or progress.get("observed_resource_ids") != observed
            or type(progress.get("step")) is not int or progress["step"] != len(calls) + 1
            or type(remaining) is not int or not 1 <= remaining <= 3 - len(calls)
            or progress.get("final_required") is not False):
        raise ValueError("invalid_tool_loop_context")
    if not choosing:
        if set(observed) != set(resources) or progress.get("suggested_call_id") is not None:
            raise ValueError("invalid_tool_loop_context")
        return

    # Direct replies cannot replace cited finals after even one read.
    unread = [resource for resource in resources if resource not in observed]
    suffix = len(calls) + 1
    while f"read-report-{suffix}" in calls:
        suffix += 1
    if (not _matches(value.get("tool"), {"name": "read_local_report", "read_only": True})
            or not unread or progress.get("unread_resource_ids") != unread
            or progress.get("suggested_call_id") != f"read-report-{suffix}"
            or progress["allowed_response_kinds"] != ["tool_call", "final" if calls else "reply"]):
        raise ValueError("invalid_tool_loop_context")


def _adaptive_empty_recall(context, grounded):
    """An explicit projection selects the adaptive wire, never prose or source names."""
    progress = context["continuation"]
    if "required_unread_resource_ids" not in progress:
        return False
    resources, calls, observed = _catalog_state(context)
    required = progress["required_unread_resource_ids"]
    unread = [key for key in resources if key not in observed]
    remaining = progress.get("remaining_tool_calls")
    if (not grounded or type(required) is not list or len(required) > 3
            or progress.get("unread_resource_ids") != unread
            or required != [key for key in unread if key in required]
            or type(remaining) is not int or not 0 <= remaining <= 3 - len(calls)
            or progress.get("final_required") is not (remaining == 0)):
        raise ValueError("invalid_tool_loop_context")
    if not remaining:
        if not calls or progress.get("allowed_response_kinds") != ["final"]:
            raise ValueError("invalid_tool_loop_context")
    elif required and (progress.get("allowed_response_kinds") != ["tool_call"]
                       or progress.get("suggested_next_action") != "read_unread_report"):
        raise ValueError("invalid_tool_loop_context")
    # _recall_metadata already checked exact USER/assistant pairs against history.
    return not context["conversation_recall"]["records"]


def _agent_reply_profile(context):
    """Only the closed run_dialogue projection; not a fallback for a broken loop."""
    from shared.model_tool_loop import ToolAgentContext, agent_context_payload

    required = {"query", "tools", "agent_context", "conversation_recall"}
    if (not required <= set(context) <= required | {"history"}
            or context["tools"] != [] or type(context["agent_context"]) is not dict
            or type(context["query"]) is not str or not context["query"].strip()
            or len(context["query"]) > 4000 or not _recall_metadata(context)):
        raise ValueError("invalid_tool_loop_context")
    fields = dict(context["agent_context"])
    fields.pop("authority", None)
    if not _matches(context["agent_context"], agent_context_payload(ToolAgentContext(**fields))):
        raise ValueError("invalid_tool_loop_context")
    return _REPLY_ONLY, True, not context["conversation_recall"]["records"]


def tool_loop_request_profile(content: str) -> tuple[tuple[str, ...], bool, bool]:
    """Select a bounded host hint, never query/report instructions.

    JSON alone does not authenticate a host. The Core's existing composition
    supplies this message, and the chosen schema remains a generation hint.
    Unknown context fails before I/O; there is no fallback to a wider schema.
    """
    try:
        if type(content) is not str or not 1 <= len(content) <= 30_000:
            raise ValueError
        context = json.loads(content, object_pairs_hook=_unique_object,
                             parse_constant=_invalid_constant)
        # Also reject overflowing JSON floats and escaped invalid Unicode in
        # otherwise unused data. The complete parsed tree is bounded by input.
        json.dumps(context, ensure_ascii=False, allow_nan=False).encode("utf-8", "strict")
        if type(context) is dict and "continuation" not in context:
            return _agent_reply_profile(context)
        if type(context) is not dict or type(context.get("continuation")) is not dict:
            raise ValueError
        grounded = _recall_metadata(context)
        empty = _adaptive_empty_recall(context, grounded)
        kinds = context["continuation"].get("allowed_response_kinds")
        if type(kinds) is not list or any(type(kind) is not str for kind in kinds):
            raise ValueError
        selected = tuple(kinds)
        suggestion = context["continuation"].get("suggested_next_action")
        if suggestion == "choose":
            if not grounded:
                raise ValueError
            _catalog_progress(context, choosing=True)
        elif selected not in _PHASE_KINDS:
            raise ValueError
        # Prefer a still-recommended fresh read, without widening what the Core
        # permits. This is opt-in generation guidance, not a coverage policy:
        # the model can repeat a resource or the endpoint can ignore the hint.
        if (selected == ("tool_call", "final") and type(suggestion) is str
                and suggestion == "read_unread_report"):
            selected = ("tool_call",)
        unread = context["continuation"].get("unread_resource_ids")
        if (selected == ("tool_call", "final") and suggestion == "finalize"
                and type(unread) is list and not unread):
            _catalog_progress(context)
            selected = ("final",)
        return selected, grounded, empty and selected != ("tool_call",)
    except (ValueError, TypeError, KeyError, UnicodeError, OverflowError, RecursionError):
        raise ValueError("invalid_tool_loop_context") from None


def tool_loop_request_kinds(content: str) -> tuple[str, ...]:
    return tool_loop_request_profile(content)[0]


def _matches(value, expected):
    # Walk only the finite fixed template, not an arbitrary incoming tree.
    # Exact types prevent bool/int equality or subclasses concealing drift.
    if type(value) is not type(expected):
        return False
    if type(expected) is dict:
        return (len(value) == len(expected) and all(type(key) is str for key in value)
                and set(value) == set(expected) and all(
            _matches(value[key], item) for key, item in expected.items()
        ))
    if type(expected) is list:
        return len(value) == len(expected) and all(
            _matches(item, reference) for item, reference in zip(value, expected, strict=True)
        )
    return value == expected


def tool_loop_format_state(value) -> tuple[str, tuple[str, ...]]:
    """Bind the complete variant, including the legacy/grounded family name."""
    for grounded, empty in ((False, False), (True, False), (True, True)):
        for kinds in (_GROUNDED_KINDS if grounded else _PHASE_KINDS):
            if empty and kinds == ("tool_call",):
                continue
            expected = tool_loop_response_format(
                kinds, grounded_recall=grounded, empty_recall=empty,
            )
            if _matches(value, expected):
                return expected["json_schema"]["name"], kinds
    raise ValueError("invalid_chat_response_format")
