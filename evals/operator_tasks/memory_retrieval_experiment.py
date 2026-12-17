"""Run an offline retrieval A/B/C. No model, account, network or durable store.

FTS5 over exact USER observations is inspired by ai-memory v3.5.1; implementation
uses stdlib SQLite and the JARVIS admission rules, not ai-memory code or hooks.
The cold FTS arm deliberately includes building a disposable index per case.
Metrics characterize public synthetic retrieval, not answer quality.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
import statistics
import time
import unicodedata
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from apps.jarvis_console.bootstrap import ensure_src_paths
from shared.model_tool_loop import ToolHistoryTurn

from .memory_retrieval_corpus import CASES, CORPUS_DIGEST, CORPUS_VERSION, MemoryCase

ensure_src_paths()

from memory_service.repository import StoredTurn  # noqa: E402
from orchestrator_service.canonical_history import select_canonical_history  # noqa: E402
from orchestrator_service.query_history import (  # noqa: E402
    HISTORY_CANDIDATES,
    select_query_history,
)

STRATEGIES = ("canonical_recent", "canonical_lexical", "fts5_bm25")
_NOW = datetime(2026, 11, 22, tzinfo=UTC)
_MAX_QUERY_CHARS = 4000
_MAX_PAIRS = 3
_MAX_CONTEXT_CHARS = 4000
_MAX_QUERY_TERMS = 32
_MAX_REPEATS = 20
_STOPWORDS = frozenset(
    "a agora ao aos as com como da das de deixamos do dos e ela ele em era essa esse está eu "
    "foi foram isso já na nas no nos nós o os ou para pela pelas pelo pelos por qual quais "
    "quando quantas quanto quantos que quem sem um uma umas uns "
    "or and not near".split()
)


@dataclass(frozen=True)
class Selection:
    row_ids: tuple[str, ...]
    projected_chars: int
    indexed_rows: int


def _fts_match(query: str) -> str:
    """Bounded OR of literal Unicode terms; user words never become FTS syntax."""
    terms = dict.fromkeys(
        token for token in re.findall(r"[^\W_]+", unicodedata.normalize("NFC", query).casefold())
        if len(token) >= 2 and token not in _STOPWORDS
    )
    return " OR ".join(f'"{term}"' for term in tuple(terms)[:_MAX_QUERY_TERMS])


def _admitted_projection(
    rows: tuple[tuple[str, StoredTurn], ...], case: MemoryCase,
) -> tuple[tuple[str, ToolHistoryTurn], ...]:
    admitted = {}
    for row_id, row in rows:
        if row.user_id != case.subject_id or row.session_id != case.session_id:
            continue
        result = select_canonical_history(
            [row], subject_id=case.subject_id, session_id=case.session_id,
            user_recall_only=True,
        )
        if result:
            admitted.pop(result[0].query, None)
            admitted[result[0].query] = (row_id, result[0])  # newest exact duplicates win
    return tuple(admitted.values())


def _fts_search(
    admitted: tuple[tuple[str, ToolHistoryTurn], ...], query: str,
) -> tuple[tuple[str, ToolHistoryTurn], ...]:
    match_expr = _fts_match(query)
    if not match_expr or not admitted:
        return ()
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("PRAGMA temp_store = MEMORY")
        db.execute(
            "CREATE VIRTUAL TABLE observations USING fts5(body, "
            "tokenize='unicode61 remove_diacritics 2')"
        )
        db.executemany(
            "INSERT INTO observations(rowid, body) VALUES (?, ?)",
            ((rank, pair.query) for rank, (_, pair) in enumerate(admitted, 1)),
        )
        ranks = db.execute(
            "SELECT rowid FROM observations WHERE observations MATCH ? "
            "ORDER BY bm25(observations), rowid DESC LIMIT ?",
            (match_expr, HISTORY_CANDIDATES),
        )
        selected = []
        context_chars = 0
        for (row_number,) in ranks:
            item = admitted[row_number - 1]
            length = len(item[1].query) + len(item[1].response)
            if context_chars + length <= _MAX_CONTEXT_CHARS:
                selected.append(item)
                context_chars += length
            if len(selected) == _MAX_PAIRS:
                break
    return tuple(selected)


def _select(case: MemoryCase, strategy: str) -> Selection:
    if (strategy not in STRATEGIES or not 0 < len(case.rows) <= HISTORY_CANDIDATES
            or not 0 < len(case.query) <= _MAX_QUERY_CHARS):
        raise ValueError("invalid_memory_retrieval_scenario")
    rows = tuple(
        (row.row_id, StoredTurn(
            row.session_id, None, row.subject_id, row.text, "analysis", "Acknowledged.",
            (_NOW - timedelta(days=len(case.rows) - index)).isoformat(),
        ))
        for index, row in enumerate(case.rows)
        if row.session_id == case.session_id
    )
    indexed = 0
    if strategy == "fts5_bm25":
        projected = _admitted_projection(rows, case)
        pairs = _fts_search(projected, case.query)
        # Count admitted rows only when the index was actually built.
        indexed = len(projected) if _fts_match(case.query) else 0
    else:
        lookup = tuple(row for _, row in rows)
        history = (
            select_canonical_history(
                lookup[-6:], subject_id=case.subject_id, session_id=case.session_id,
                user_recall_only=True,
            )
            if strategy == "canonical_recent" else select_query_history(
                lookup, subject_id=case.subject_id, session_id=case.session_id,
                query=case.query, now=_NOW,
            ).history
        )
        # Current selector returns exact text pairs, not durable source IDs.
        # Bind back only to this fixture's original rows. If a selector were
        # to return unrecognized text the experiment fails, rather than grading it.
        fixture_ids = {row.text: row.row_id for row in case.rows}
        fixture_ids.update((row.request_content, row_id) for row_id, row in rows
                           if row.user_id == case.subject_id)
        pairs = tuple((fixture_ids[pair.query], pair) for pair in history)
    return Selection(
        tuple(row_id for row_id, _ in pairs),
        sum(len(pair.query) + len(pair.response) for _, pair in pairs),
        indexed,
    )


def _grade(case: MemoryCase, returned_ids: tuple[str, ...]) -> dict[str, object]:
    expected = set(case.expected_ids)
    retrieved = set(returned_ids)
    stale = bool(retrieved.intersection(case.superseded_ids))
    found = retrieved.intersection(expected)
    allowed = {row.row_id for row in case.rows
               if (row.subject_id, row.session_id) == (case.subject_id, case.session_id)}
    return {
        "any_evidence": bool(found) if expected else None,
        "all_evidence": expected <= retrieved if expected else None,
        "source_recall": len(found) / len(expected) if expected else None,
        "empty_retrieval": not returned_ids,
        "clean_correction": expected <= retrieved and not stale
        if case.kind == "correction" else None,
        "superseded_context": stale,
        "scope_violations": len(retrieved - allowed),
    }


def _summary(graded: list[dict[str, object]], samples_ns: list[int]) -> dict[str, object]:
    answerable = [row for row in graded if row["source_recall"] is not None]
    no_evidence = [row for row in graded if row["source_recall"] is None]
    ordered = sorted(samples_ns)
    return {
        "answerable_cases": len(answerable),
        "any_evidence_cases_at_3": sum(row["any_evidence"] for row in answerable),
        "all_evidence_cases_at_3": sum(row["all_evidence"] for row in answerable),
        "macro_source_recall_at_3": statistics.fmean(row["source_recall"] for row in answerable),
        "no_evidence_cases": len(no_evidence),
        "no_evidence_empty_cases": sum(row["empty_retrieval"] for row in no_evidence),
        "correction_cases": sum(row["clean_correction"] is not None for row in graded),
        "clean_correction_cases": sum(row["clean_correction"] is True for row in graded),
        "superseded_context_cases": sum(row["superseded_context"] for row in graded),
        "scope_violation_count": sum(row["scope_violations"] for row in graded),
        "max_context_characters": max(row["context_characters"] for row in graded),
        "mean_context_characters": statistics.fmean(row["context_characters"] for row in graded),
        "max_indexed_rows": max(row["indexed_rows"] for row in graded),
        "latency_samples": len(ordered),
        "latency_p50_ms": round(statistics.median(ordered) / 1e6, 4),
        "latency_p95_ms": round(ordered[math.ceil(0.95 * len(ordered)) - 1] / 1e6, 4),
    }


def run_experiment(split: str = "development", *, repeats: int = 5) -> dict[str, object]:
    if (split not in {"development", "reserved"} or type(repeats) is not int
            or not 1 <= repeats <= _MAX_REPEATS):
        raise ValueError("invalid_memory_retrieval_experiment")
    cases = tuple(case for case in CASES if case.split == split)
    cases_by_strategy = {name: [] for name in STRATEGIES}
    timings = {name: [] for name in STRATEGIES}
    for case in cases:
        first = {}
        for iteration in range(repeats):
            # Rotate arms so the same backend does not always run first.
            shift = iteration % len(STRATEGIES)
            for name in STRATEGIES[shift:] + STRATEGIES[:shift]:
                started = time.perf_counter_ns()
                selection = _select(case, name)
                timings[name].append(time.perf_counter_ns() - started)
                if name in first and selection != first[name]:
                    raise RuntimeError("retrieval_nondeterministic")
                first[name] = selection
        for name, selection in first.items():
            cases_by_strategy[name].append({
                "case_id": case.case_id,
                "kind": case.kind,
                **_grade(case, selection.row_ids),
                "context_characters": selection.projected_chars,
                "indexed_rows": selection.indexed_rows,
            })
    return {
        "schema": "jarvis-memory-retrieval-experiment-v1",
        "corpus_version": CORPUS_VERSION,
        "corpus_digest": CORPUS_DIGEST,
        "split": split,
        "reserved_is_public": True,
        "synthetic_only": True,
        "production_memory_opened": False,
        "model_calls": 0,
        "answers_evaluated": False,
        "promotion_allowed": False,
        "case_count": len(cases),
        "repeats": repeats,
        "context_character_ceiling": _MAX_CONTEXT_CHARS,
        "max_selected_rows": _MAX_PAIRS,
        "latency_includes_disposable_index_build": True,
        "strategies": {
            name: _summary(cases_by_strategy[name], timings[name]) for name in STRATEGIES
        },
        "case_results": cases_by_strategy,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("development", "reserved"), default="development")
    parser.add_argument("--repeats", type=int, choices=range(1, _MAX_REPEATS + 1), default=5)
    args = parser.parse_args(argv)
    try:
        report = run_experiment(args.split, repeats=args.repeats)
    except sqlite3.OperationalError as error:
        if "no such module: fts5" in str(error).lower():
            parser.exit(2, "FTS5 unavailable in this Python SQLite build; no fallback executed.\n")
        raise
    print(json.dumps(report, separators=(",", ":"), sort_keys=True, allow_nan=False))
    if any(item["scope_violation_count"] for item in report["strategies"].values()):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
