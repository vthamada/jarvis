"""Query-aware USER projection over canonical rows, not another memory store.

The existing lexical selector ranks ephemeral USER-only copies. Its projection
hashes are internal lookup keys, NOT references to the original canonical rows.
Only exact admitted USER text reaches the existing bounded recall protocol.
Lexical overlap proves neither relevance, current truth nor semantic absence.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timezone

from memory_service.recall import (
    RecallLimits,
    RecallScope,
    select_readonly_recall,
    turn_source_ref,
)
from memory_service.repository import StoredTurn

from orchestrator_service.canonical_history import _text, select_canonical_history
from shared.model_tool_loop import ToolHistoryTurn

HISTORY_CANDIDATES = 100


@dataclass(frozen=True)
class QueryHistory:
    history: tuple[ToolHistoryTurn, ...]
    inspected_count: int
    lexical_match_count: int
    selector_status: str


def select_query_history(rows, *, subject_id, session_id, query, now=None,
                         cancelled=None, deadline=None, monotonic_clock=time.monotonic):
    """Best lexical match plus recent context, at most three pairs/4000 chars.

    Retrieval ranks at most 100 rows, inside one exact subject/session. Older
    lexical candidates use the selector's 30-day freshness bound; recent fallback
    preserves the existing admission policy (not a new fact-expiration policy).
    Whole USER records only, never truncated. Assistant and plan text do not rank.
    """
    select_canonical_history([], subject_id=subject_id, session_id=session_id)
    if (type(rows) not in {list, tuple} or len(rows) > HISTORY_CANDIDATES
            or not _text(query, 4000)):
        raise ValueError("invalid_query_history")

    def check():
        if (cancelled is not None and cancelled()
                or deadline is not None and monotonic_clock() >= deadline):
            raise ValueError("query_history_interrupted")

    check()
    latest, admitted = {}, {}
    for index, row in enumerate(rows):
        check()
        if type(row) is not StoredTurn:
            raise ValueError("invalid_query_history_source")
        if (type(row.user_id) is not str or type(row.session_id) is not str
                or row.user_id != subject_id or row.session_id != session_id):
            continue  # Ownership before reading any content or timestamp.
        pair = select_canonical_history([row], subject_id=subject_id, session_id=session_id,
                                        user_recall_only=True)
        if not pair:
            continue
        if not _text(row.timestamp, 128):
            raise ValueError("invalid_query_history_source")
        # Never hash or tokenize the omitted assistant/plan fields. Canonical
        # rows remain unchanged; these copies exist only during this selection.
        projection = StoredTurn(session_id, None, subject_id, pair[0].query,
                                "history_user_projection", "", row.timestamp)
        latest[pair[0].query] = (projection, index)
        admitted[index] = pair[0]
    # Exact duplicate USER strings do not crowd distinct sources out of the
    # three-item lexical result. Keep the newest copy, without normalization.
    projections = [projection for projection, _ in latest.values()]
    lookup = {turn_source_ref(projection): index for projection, index in latest.values()}
    selection = select_readonly_recall(
        projections, scope=RecallScope(
            subject_id, (session_id,), datetime.now(timezone.utc) if now is None else now,
        ),
        query=query, limits=RecallLimits(max_candidates=HISTORY_CANDIDATES, max_items=3,
                                        max_query_chars=4000, max_output_chars=12000,
                                        deadline_monotonic=deadline),
        cancelled=cancelled, monotonic_clock=monotonic_clock,
    )
    check()
    if selection.status not in {"selected", "no_match"}:
        raise ValueError("query_history_unavailable")
    ranked = [lookup[item.source_ref] for item in selection.items if not item.truncated]
    recent = list(reversed(admitted))
    priorities = ranked[:1] + recent[:1] + ranked[1:] + recent[1:]
    chosen, characters, seen_queries = {}, 0, set()
    for index in priorities:
        check()
        if index in chosen or admitted[index].query in seen_queries:
            continue
        pair = admitted[index]
        size = len(pair.query) + len(pair.response)
        if characters + size <= 4000:
            chosen[index] = pair
            seen_queries.add(pair.query)
            characters += size
        if len(chosen) == 3:
            break
    check()
    return QueryHistory(tuple(chosen[index] for index in sorted(chosen)), len(rows),
                        len(ranked), selection.status)
