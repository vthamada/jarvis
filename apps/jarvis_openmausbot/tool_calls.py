"""Bounded non-stream tool calls, adapted from OpenMausBot ChatToolCalls.

Copyright 2026 Milind Soni and OpenMausBot contributors.
Licensed under Apache-2.0; see LICENSE, NOTICE and PROVENANCE.md in this package.

Modified for JARVIS: Python translation of the non-stream add/finish validation
path; exactly one call, stricter primitive/JSON checks and no stream accumulator.
This module normalizes data only. It never executes tools or authorizes effects.
"""

from __future__ import annotations

import json
import re
from math import isfinite

_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}", flags=re.ASCII)
_NAME = re.compile(r"[A-Za-z0-9_-]{1,64}", flags=re.ASCII)
_MAX_ARGUMENT_CHARS = 8000
_MAX_ARGUMENT_DEPTH = 32
_MAX_ARGUMENT_VALUES = 4096


def _invalid(*_args):
    raise ValueError("invalid_native_tool_call")


def _object(value, required, allowed):
    return (type(value) is dict and all(type(key) is str for key in value)
            and required <= set(value) <= allowed)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            _invalid()
        result[key] = value
    return result


def _finite_float(value):
    number = float(value)
    if not isfinite(number):
        _invalid()
    return number


def _arguments(value):
    if (type(value) is not str or not 1 <= len(value) <= _MAX_ARGUMENT_CHARS
            or "\x00" in value):
        _invalid()
    value.encode("utf-8", errors="strict")
    decoded = json.loads(value, object_pairs_hook=_unique_object,
                         parse_constant=_invalid, parse_float=_finite_float)
    if type(decoded) is not dict:
        _invalid()
    pending, count = [(decoded, 0)], 0
    while pending:
        item, depth = pending.pop()
        count += 1
        if depth > _MAX_ARGUMENT_DEPTH or count > _MAX_ARGUMENT_VALUES:
            _invalid()
        if type(item) is dict:
            pending.extend((part, depth + 1) for pair in item.items() for part in pair)
        elif type(item) is list:
            pending.extend((part, depth + 1) for part in item)
        elif type(item) is str:
            if "\x00" in item:
                _invalid()
            item.encode("utf-8", errors="strict")
        elif type(item) is float:
            if not isfinite(item):
                _invalid()
        elif item is not None and type(item) not in {int, bool}:
            _invalid()
    return decoded


def normalize_tool_call(message: dict, finish_reason: str) -> tuple[str, str, dict]:
    """Normalize one complete function call, never assistant prose or partial data.

    The returned function name and arguments remain untrusted proposals. Tool
    allowlists, phase/schema checks, scope and execution belong to the caller/Core.
    Rejections never reveal arguments or return a prefix of a multi-call response.
    """
    try:
        if type(finish_reason) is not str or finish_reason not in {"tool_calls", "stop"}:
            _invalid()
        if not _object(message, {"role", "tool_calls"}, {
            "role", "content", "tool_calls", "refusal", "audio",
        }):
            _invalid()
        if type(message["role"]) is not str or message["role"] != "assistant":
            _invalid()
        content = message.get("content")
        if content is not None and (type(content) is not str or content != ""):
            _invalid()
        if message.get("refusal") is not None or message.get("audio") is not None:
            _invalid()
        calls = message["tool_calls"]
        if type(calls) is not list or len(calls) != 1:
            _invalid()
        call = calls[0]
        if not _object(call, {"id", "type", "function"}, {
            "id", "type", "function", "index",
        }):
            _invalid()
        if (type(call["type"]) is not str or call["type"] != "function"
                or type(call["id"]) is not str or _IDENTIFIER.fullmatch(call["id"]) is None
                or ("index" in call and (type(call["index"]) is not int or call["index"] != 0))):
            _invalid()
        function = call["function"]
        if not _object(function, {"name", "arguments"}, {"name", "arguments"}):
            _invalid()
        if type(function["name"]) is not str or _NAME.fullmatch(function["name"]) is None:
            _invalid()
        return call["id"], function["name"], _arguments(function["arguments"])
    except (ValueError, TypeError, UnicodeError, OverflowError, RecursionError):
        raise ValueError("invalid_native_tool_call") from None
