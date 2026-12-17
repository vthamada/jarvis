"""Offline A/B of synthetic source lifecycle admission before the same FTS5 ranker."""

from __future__ import annotations

import argparse
import json
import sqlite3
import time
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256

from .memory_retrieval_corpus import CASES, CORPUS_DIGEST, CORPUS_VERSION, MemoryFixtureRow
from .memory_retrieval_experiment import (
    _MAX_CONTEXT_CHARS,
    _MAX_PAIRS,
    _MAX_QUERY_CHARS,
    _MAX_REPEATS,
    _NOW,
    HISTORY_CANDIDATES,
    Selection,
    StoredTurn,
    _fts_match,
    _fts_search,
    _grade,
    _select,
    _summary,
    select_canonical_history,
)

_CONTROL = "fts5_bm25"
_CANDIDATE = "fts5_bm25_source_lifecycle"
_AUTHORITY = "synthetic-corpus-source/v1"
_ACTIVE = "active"
_SUPERSEDED = "superseded"

# Source-side fixture facts, written independently of grading identifiers.
# Columns: logical source, earlier observation, replacement observation.
# These annotations are only attached to the frozen synthetic fixture corpus.
_SOURCE_REVISIONS = (
    ("atlas-format", "O relatório Atlas deve ser CSV.",
     "Correção: o relatório Atlas deve ser PDF, não CSV."),
    ("seriguela-room", "Agendei a reunião Seriguela na sala Beta.",
     "Mudança na reunião Seriguela: a sala atual é Gama."),
    ("baoba-quantity", "O pedido Baobá ficou inicialmente com 31 caixas.",
     "Retifique o pedido Baobá para 17 caixas."),
    ("iris-contact", "O contato inicial do piloto Íris era Mauro.",
     "Atualização: o contato do piloto Íris passou a ser Rosa."),
    ("cais-deadline", "O cronograma Cais tinha como prazo inicial 16 de abril.",
     "No cronograma Cais vale o novo prazo de 4 de abril."),
    ("araca-equipment", "Inicialmente reservamos o projetor Bronze para a vistoria Araçá.",
     "Correção: na vistoria Araçá ficou reservado o projetor Prata."),
)


@dataclass(frozen=True)
class SourceLifecycle:
    logical_id: str
    state: str
    authority: str


@dataclass(frozen=True)
class Observation:
    row: MemoryFixtureRow
    lifecycle: SourceLifecycle | None


def _fixture_catalog() -> dict[str, SourceLifecycle]:
    catalog = {
        text: SourceLifecycle(f"revision:{key}", state, _AUTHORITY)
        for key, before, after in _SOURCE_REVISIONS
        for state, text in ((_SUPERSEDED, before), (_ACTIVE, after))
    }
    known_texts = {row.text for case in CASES for row in case.rows}
    if len(catalog) != 2 * len(_SOURCE_REVISIONS) or not catalog.keys() <= known_texts:
        raise RuntimeError("invalid_synthetic_source_catalog")
    return catalog


_CATALOG = _fixture_catalog()
_ANNOTATION_DIGEST = sha256(json.dumps(
    (_AUTHORITY, _SOURCE_REVISIONS), ensure_ascii=False, separators=(",", ":"),
).encode("utf-8")).hexdigest()


def _fixture_observations(rows: tuple[MemoryFixtureRow, ...]) -> tuple[Observation, ...]:
    # Non-revision records in the frozen fixture are independent observations.
    # This factory is not an inference/default for caller-supplied evidence.
    return tuple(Observation(
        row, _CATALOG.get(row.text, SourceLifecycle(f"record:{row.row_id}", _ACTIVE, _AUTHORITY)),
    ) for row in rows)


def _valid_id(value: str) -> bool:
    return (
        type(value) is str and 0 < len(value) <= 256 and value == value.strip()
        and not any(ord(char) < 32 or ord(char) == 127 for char in value)
    )


def _active_in_scope(
    observations: tuple[Observation, ...], *, subject_id: str, session_id: str,
) -> tuple[tuple[int, MemoryFixtureRow], ...]:
    scoped = tuple(
        (index, item) for index, item in enumerate(observations)
        if (item.row.subject_id, item.row.session_id) == (subject_id, session_id)
    )
    ids = Counter(item.row.row_id for _, item in scoped if _valid_id(item.row.row_id))
    groups: dict[str, list[tuple[int, MemoryFixtureRow, SourceLifecycle]]] = defaultdict(list)
    for index, item in scoped:
        stamp = item.lifecycle
        if type(stamp) is SourceLifecycle and _valid_id(stamp.logical_id):
            groups[stamp.logical_id].append((index, item.row, stamp))
    selected = []
    for group in groups.values():
        if any(
            type(stamp.authority) is not str
            or stamp.authority != _AUTHORITY
            or type(stamp.state) is not str
            or stamp.state not in {_ACTIVE, _SUPERSEDED}
            or not _valid_id(row.row_id)
            or ids[row.row_id] != 1
            for _, row, stamp in group
        ):
            continue
        active = [(index, row) for index, row, stamp in group if stamp.state == _ACTIVE]
        # No last-write-wins or query-driven guess when source metadata is ambiguous.
        if len(active) == 1:
            selected.extend(active)
    return tuple(sorted(selected))


def select_with_lifecycle(
    observations: tuple[Observation, ...], *, subject_id: str, session_id: str, query: str,
) -> Selection:
    """Use scoped trusted lifecycle metadata, never labels, before building the index."""
    if (not _valid_id(subject_id) or not _valid_id(session_id)
            or not 0 < len(observations) <= HISTORY_CANDIDATES
            or not 0 < len(query) <= _MAX_QUERY_CHARS):
        raise ValueError("invalid_memory_lifecycle_scenario")
    admitted = {}
    for index, row in _active_in_scope(
        observations, subject_id=subject_id, session_id=session_id,
    ):
        turn = StoredTurn(
            row.session_id, None, row.subject_id, row.text, "analysis", "Acknowledged.",
            (_NOW - timedelta(days=len(observations) - index)).isoformat(),
        )
        history = select_canonical_history(
            [turn], subject_id=subject_id, session_id=session_id, user_recall_only=True,
        )
        if history:
            admitted.pop(history[0].query, None)
            admitted[history[0].query] = (row.row_id, history[0])
    projected = tuple(admitted.values())
    pairs = _fts_search(projected, query)
    return Selection(
        tuple(row_id for row_id, _ in pairs),
        sum(len(pair.query) + len(pair.response) for _, pair in pairs),
        len(projected) if _fts_match(query) else 0,
    )


def run_lifecycle_experiment(
    split: str = "development", *, repeats: int = 5,
) -> dict[str, object]:
    if (split not in {"development", "reserved"} or type(repeats) is not int
            or not 1 <= repeats <= _MAX_REPEATS):
        raise ValueError("invalid_memory_lifecycle_experiment")
    cases = tuple(case for case in CASES if case.split == split)
    scored = {name: [] for name in (_CONTROL, _CANDIDATE)}
    timings = {name: [] for name in scored}
    for case in cases:
        first: dict[str, Selection] = {}
        for iteration in range(repeats):
            order = (_CONTROL, _CANDIDATE) if iteration % 2 == 0 else (_CANDIDATE, _CONTROL)
            for name in order:
                start = time.perf_counter_ns()
                if name == _CONTROL:
                    selected = _select(case, _CONTROL)
                else:
                    selected = select_with_lifecycle(
                        _fixture_observations(case.rows), subject_id=case.subject_id,
                        session_id=case.session_id, query=case.query,
                    )
                timings[name].append(time.perf_counter_ns() - start)
                if name in first and first[name] != selected:
                    raise RuntimeError("retrieval_nondeterministic")
                first[name] = selected
        for name, selection in first.items():
            scored[name].append({
                "case_id": case.case_id, "kind": case.kind,
                **_grade(case, selection.row_ids),
                "context_characters": selection.projected_chars,
                "indexed_rows": selection.indexed_rows,
            })
    return {
        "schema": "jarvis-memory-retrieval-lifecycle-experiment-v1",
        "corpus_version": CORPUS_VERSION,
        "corpus_digest": CORPUS_DIGEST,
        "source_annotation_digest": _ANNOTATION_DIGEST,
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
        "strategies": {name: _summary(scored[name], timings[name]) for name in scored},
        "case_results": scored,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("development", "reserved"), default="development")
    parser.add_argument("--repeats", type=int, choices=range(1, _MAX_REPEATS + 1), default=5)
    args = parser.parse_args(argv)
    try:
        report = run_lifecycle_experiment(args.split, repeats=args.repeats)
    except sqlite3.OperationalError as error:
        if "no such module: fts5" in str(error).lower():
            parser.exit(2, "FTS5 unavailable in this Python SQLite build; no fallback executed.\n")
        raise
    print(json.dumps(report, separators=(",", ":"), sort_keys=True, allow_nan=False))
    candidate = report["strategies"][_CANDIDATE]
    return int(bool(candidate["scope_violation_count"] or candidate["superseded_context_cases"]))


if __name__ == "__main__":
    raise SystemExit(main())
