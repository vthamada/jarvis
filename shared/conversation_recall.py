"""Ephemeral user-record attribution, never retrieval, truth or action authority.

The host must supply admitted canonical history. Digests bind exact data, not
identity or permission. A model proposes a literal value/span; this component
proves only that the quoted span occurred in a supplied USER record. It cannot
prove relevance, resolve corrections, interpret negation/embedded quotations or
prove semantic absence for ``not_found``. It neither selects nor persists data.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from math import isfinite
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from shared.model_tool_loop import ToolHistoryTurn

_CONTEXT_ERROR = "invalid_conversation_recall_context"
_RESULT_ERROR = "invalid_conversation_recall"
_DIGEST = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)


@dataclass(frozen=True)
class RecallRecord:
    source_id: str
    speaker: str
    content: str = field(repr=False)
    source_sha256: str


@dataclass(frozen=True)
class RecallContext:
    scope_binding: str
    query: str = field(repr=False)
    records: tuple[RecallRecord, ...] = field(repr=False)
    fingerprint: str


@dataclass(frozen=True)
class RecallResult:
    status: str
    value: str | None = field(repr=False)
    source_id: str | None
    quote: str | None = field(repr=False)
    context_fingerprint: str
    source_sha256: str | None
    proof_sha256: str


def _fail(code):
    raise ValueError(code)


def _text(value, maximum):
    if (type(value) is not str or not 1 <= len(value) <= maximum or not value.strip()
            or any(ord(char) < 32 and char not in "\r\n\t" for char in value)):
        return False
    try:
        value.encode("utf-8", "strict")
    except UnicodeError:
        return False
    return True


def _digest(value):
    return type(value) is str and _DIGEST.fullmatch(value) is not None


def _sha(text):
    return hashlib.sha256(text.encode("utf-8", "strict")).hexdigest()


def _hash_data(value):
    return _sha(json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":")))


def _source_id(binding, index, speaker, source_sha256):
    return "recall-" + _hash_data(("conversation-record-v1", binding, index,
                                    speaker, source_sha256))


def _context_digest(binding, query, records):
    return _hash_data(("conversation-recall-context-v1", binding, query, records))


def _context_state(context):
    if (type(context) is not RecallContext or not _digest(context.scope_binding)
            or not _text(context.query, 4000) or not _digest(context.fingerprint)
            or type(context.records) is not tuple or len(context.records) > 6
            or len(context.records) % 2):
        _fail(_CONTEXT_ERROR)
    records = []
    for index, record in enumerate(context.records):
        if (type(record) is not RecallRecord or type(record.speaker) is not str
                or record.speaker != ("user" if index % 2 == 0 else "assistant")
                or not _text(record.content, 4000) or not _digest(record.source_sha256)
                or record.source_sha256 != _sha(record.content)
                or type(record.source_id) is not str
                or record.source_id != _source_id(context.scope_binding, index,
                                                 record.speaker, record.source_sha256)):
            _fail(_CONTEXT_ERROR)
        records.append((record.source_id, record.speaker, record.content, record.source_sha256))
    if sum(len(record[2]) for record in records) > 4000:
        _fail(_CONTEXT_ERROR)
    state = (context.scope_binding, context.query, tuple(records))
    if context.fingerprint != _context_digest(*state):
        _fail(_CONTEXT_ERROR)
    return state


def records_from_history(history: tuple[ToolHistoryTurn, ...], binding_id: str,
                         query: str) -> RecallContext:
    """Copy 0..3 host-selected exact pairs (4000 chars total) into bounded records.

    ``binding_id`` is a host-held SHA256 scope identifier, not an authentication
    proof. No source is selected, reordered, normalized or inferred from text.
    """
    from shared.model_tool_loop import ToolHistoryTurn

    if (type(history) is not tuple or len(history) > 3 or not _digest(binding_id)
            or not _text(query, 4000)):
        _fail(_CONTEXT_ERROR)
    records = []
    for turn in history:
        if type(turn) is not ToolHistoryTurn:
            _fail(_CONTEXT_ERROR)
        for speaker, content in (("user", turn.query), ("assistant", turn.response)):
            if not _text(content, 4000):
                _fail(_CONTEXT_ERROR)
            source_sha256 = _sha(content)
            records.append(RecallRecord(
                _source_id(binding_id, len(records), speaker, source_sha256),
                speaker, content, source_sha256,
            ))
    values = tuple((row.source_id, row.speaker, row.content, row.source_sha256) for row in records)
    context = RecallContext(binding_id, query, tuple(records),
                            _context_digest(binding_id, query, values))
    _context_state(context)
    return context


def conversation_recall_payload(context: RecallContext) -> dict[str, object]:
    """Copy validated host records to a fresh wire projection, never a grant."""
    state = _context_state(context)
    return {"fingerprint": context.fingerprint, "records": [
        {"source_id": source_id, "speaker": speaker, "content": content}
        for source_id, speaker, content, _ in state[2]
    ]}


def conversation_recall_payload_state(payload, history: tuple[ToolHistoryTurn, ...]) -> tuple:
    """Validate exact wire shape/content against supplied admitted history.

    Without the host scope this can validate digest SHAPE, not authenticate IDs
    or fingerprints. The Core-owned context/result validation remains required.
    Omitted history is represented by (), so nonempty records require pairs.
    """
    from shared.model_tool_loop import ToolHistoryTurn

    if (type(history) is not tuple or len(history) > 3
            or type(payload) is not dict or any(type(key) is not str for key in payload)
            or set(payload) != {"fingerprint", "records"}
            or not _digest(payload["fingerprint"]) or type(payload["records"]) is not list
            or len(payload["records"]) != len(history) * 2):
        _fail(_CONTEXT_ERROR)
    expected = []
    for turn in history:
        if type(turn) is not ToolHistoryTurn:
            _fail(_CONTEXT_ERROR)
        expected.extend((("user", turn.query), ("assistant", turn.response)))
    if (any(not _text(content, 4000) for _, content in expected)
            or sum(len(content) for _, content in expected) > 4000):
        _fail(_CONTEXT_ERROR)
    state, used = [], set()
    for row, (speaker, content) in zip(payload["records"], expected, strict=True):
        if (type(row) is not dict or any(type(key) is not str for key in row)
                or set(row) != {"source_id", "speaker", "content"}
                or type(row["source_id"]) is not str
                or not row["source_id"].startswith("recall-")
                or not _digest(row["source_id"][7:]) or row["source_id"] in used
                or type(row["speaker"]) is not str or row["speaker"] != speaker
                or type(row["content"]) is not str or row["content"] != content):
            _fail(_CONTEXT_ERROR)
        used.add(row["source_id"])
        state.append((row["source_id"], speaker, content))
    return payload["fingerprint"], tuple(state)


def _unique_object(pairs):
    value = {}
    for key, part in pairs:
        if key in value:
            _fail(_RESULT_ERROR)
        value[key] = part
    return value


def _constant(_value):
    _fail(_RESULT_ERROR)


def _float(value):
    number = float(value)
    if not isfinite(number):
        _fail(_RESULT_ERROR)
    return number


def _proposal_state(status, value, source_id, quote, context_state):
    if type(status) is not str or status not in {"found", "not_found"}:
        _fail(_RESULT_ERROR)
    if status == "not_found":
        if value is not None or source_id is not None or quote is not None:
            _fail(_RESULT_ERROR)
        return None
    if (not _text(value, 256) or not _text(quote, 1024) or type(source_id) is not str
            or value not in quote):
        _fail(_RESULT_ERROR)
    source = next((row for row in context_state[2] if row[0] == source_id), None)
    if source is None or source[1] != "user" or quote not in source[2]:
        _fail(_RESULT_ERROR)
    return source[3]


def _proof(status, value, source_id, quote, context_fingerprint, source_sha256):
    return _hash_data(("conversation-recall-result-v1", status, value, source_id, quote,
                       context_fingerprint, source_sha256))


def validate_recall(text: str, context: RecallContext) -> RecallResult:
    """Validate an exact model proposal against this request's USER records only.

    No report citation, operational authorization or semantic correctness is
    established. In particular a valid ``not_found`` is a proposal, not proof
    that no relevant statement exists. Invalid proposals yield no partial data.
    """
    state = _context_state(context)
    try:
        if not _text(text, 8192):
            _fail(_RESULT_ERROR)
        value = json.loads(text, object_pairs_hook=_unique_object,
                           parse_constant=_constant, parse_float=_float)
        if type(value) is not dict or set(value) != {"status", "value", "source_id", "quote"}:
            _fail(_RESULT_ERROR)
        # Strict UTF-8 and finite JSON values apply to all fields, including
        # invalid branches. There is no coercion, repair or fallback extraction.
        json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8", "strict")
        source_sha256 = _proposal_state(**value, context_state=state)
        if _context_state(context) != state:
            _fail(_CONTEXT_ERROR)
        return RecallResult(**value, context_fingerprint=context.fingerprint,
                            source_sha256=source_sha256,
                            proof_sha256=_proof(**value, context_fingerprint=context.fingerprint,
                                                source_sha256=source_sha256))
    except (ValueError, TypeError, KeyError, UnicodeError, OverflowError, RecursionError):
        _fail(_RESULT_ERROR)


def render_recall(result: RecallResult, context: RecallContext) -> str:
    """Core-owned source attribution, never free model prose or an action claim.

    Frozen records and results are revalidated before rendering; digests detect
    accidental/forged mutation, not a malicious host that recomputes all data.
    No callbacks or I/O occur in this module.
    """
    state = _context_state(context)
    if (type(result) is not RecallResult or type(result.context_fingerprint) is not str
            or result.context_fingerprint != context.fingerprint
            or not _digest(result.proof_sha256)):
        _fail(_RESULT_ERROR)
    source_sha256 = _proposal_state(result.status, result.value, result.source_id,
                                    result.quote, state)
    if (result.source_sha256 != source_sha256
            or (result.source_sha256 is not None and not _digest(result.source_sha256))
            or result.proof_sha256 != _proof(result.status, result.value, result.source_id,
                                             result.quote, result.context_fingerprint,
                                             result.source_sha256)):
        _fail(_RESULT_ERROR)
    if result.status == "not_found":
        return "Não identifiquei uma declaração sua para responder a essa parte; não sei."
    return "Você declarou anteriormente: " + json.dumps(result.quote, ensure_ascii=True)
