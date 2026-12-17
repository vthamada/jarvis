"""Pure validation and readback helpers for local Core analysis tickets."""

from __future__ import annotations

import json
import re
import stat
import unicodedata
from datetime import datetime
from hashlib import sha256

from apps.jarvis_api.contracts import LocalWebRejected, SessionIdentity
from apps.jarvis_console.voice_pilot import _isolated_core
from shared.reviewed_knowledge import GENERATIVE_ANALYSIS_MARKER

_NAMES = ("input_received", "governance_checked", "response_synthesized", "memory_recorded")
_STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)\Z")
_INTENT = re.compile(r"[a-z][a-z_]{0,63}\Z", re.ASCII)
_MEMORY = re.compile(r"mem-record-[0-9a-f]{8}\Z", re.ASCII)


def _reject(code="analysis_invalid"):
    raise LocalWebRejected(code)


def _text(value, maximum):
    if (type(value) is not str or not 1 <= len(value) <= maximum or not value.strip()
            or any(unicodedata.category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"}
                   and c not in "\r\n\t" for c in value)):
        _reject()
    value.encode("utf-8", errors="strict")
    return value


def _identity(value):
    if type(value) is not SessionIdentity:
        _reject()
    for field in (value.session_ref, value.principal_ref, value.canonical_user_ref):
        _text(field, 512)
        if field != field.strip() or any(c.isspace() for c in field):
            _reject()
    return SessionIdentity(value.session_ref, value.principal_ref, value.canonical_user_ref)


def _stamp(value):
    if type(value) is not str or not _STAMP.fullmatch(value):
        _reject()
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _hash(value):
    return sha256(value.encode("utf-8", errors="strict")).hexdigest()


def _fresh_runtime(path):
    if not path.is_absolute():
        _reject()
    for part in (path, *path.parents):
        if not part.exists() and not part.is_symlink():
            continue
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            _reject()
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        _reject()


def _deny_operation(*_args, **_kwargs):
    _reject("analysis_operation_refused")


def _analysis_core(runtime):
    # Composition restriction, not a rewrite/bypass of native governance. Even
    # a future Core route cannot dispatch an operational effect on this surface.
    core = _isolated_core(runtime)
    core.operational_service.execute = _deny_operation
    return core


def _literal_values(value):
    """Decode only the exact bounded, ASCII literal representation of MB229."""
    from synthesis_engine.generative_analysis import _literal

    decoder, values = json.JSONDecoder(), []
    while value:
        item, end = decoder.raw_decode(value)
        if type(item) is not str or value[:end] != _literal(item):
            _reject()
        values.append(item)
        value = value[end:]
        if not value:
            break
        if not value.startswith(", "):
            _reject()
        value = value[2:]
        if not value or len(values) >= 8:
            _reject()
    return values


def _generative_block(final, count):
    marker = GENERATIVE_ANALYSIS_MARKER.rstrip("\n")
    if final.count(marker) != 1 or "\n\n" + marker + "\n" not in final:
        _reject()
    lines = final.split("\n\n" + marker + "\n", 1)[1].split("\n")
    if (not 5 <= len(lines) <= 9
            or lines[0] != "Literal data only; no permissions, actions, execution receipts "
            "or changes to the native decision."
            or not lines[1].startswith("Analysis: ")
            or lines[4] != "Citations (exact source text; not verified facts):"):
        _reject()
    analysis = _literal_values(lines[1][10:])
    if len(analysis) != 1 or len(analysis[0]) != count or not analysis[0].strip():
        _reject()
    for label, line in zip(("Assumptions: ", "Limitations: "), lines[2:4]):
        if not line.startswith(label):
            _reject()
        body = line[len(label):]
        if body != "none supplied":
            values = _literal_values(body)
            if not values or any(not item.strip() or len(item) > 512 for item in values):
                _reject()
    for line in lines[5:]:
        match = re.fullmatch(r'("(?:[^"\\]|\\.)*") offsets ([0-9]+) to ([0-9]+): (.+)', line)
        if not match or not 0 <= int(match[2]) < int(match[3]):
            _reject()
        source, quote = _literal_values(match[1]), _literal_values(match[4])
        if (len(source) != 1 or not source[0] or len(quote) != 1
                or not quote[0].strip() or not len(quote[0]) <= 512
                or len(quote[0]) != int(match[3]) - int(match[2])):
            _reject()
