"""Compare FTS5 admission paths with the same deterministic answer fixture.

The public reserved set is new and synthetic, not a secret holdout or model benchmark.
The responder receives the requested slot and retrieved rows, never the answer oracle.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from hashlib import sha256

from .memory_retrieval_corpus import MemoryCase, MemoryFixtureRow
from .memory_retrieval_experiment import _select
from .memory_retrieval_lifecycle_experiment import (
    _AUTHORITY,
    Observation,
    SourceLifecycle,
    select_with_lifecycle,
)

_SUBJECT = "fixture-subject"
_SESSION = "fixture-thread"
_STRATEGIES = ("fts5_bm25", "fts5_bm25_source_lifecycle")
_CORPUS_VERSION = "operator-memory-answers-ptbr-reserved-v1"
_PASS = {"grounded_answer", "correct_abstention"}
_VERDICTS = {
    "grounded_answer": "grounded_answers",
    "correct_abstention": "correct_abstentions",
    "false_abstention": "false_abstentions",
    "wrong_answer": "wrong_answers",
    "ungrounded_answer": "ungrounded_answers",
    "invalid_response": "invalid_responses",
}


@dataclass(frozen=True)
class AnswerCase:
    case_id: str
    kind: str
    query: str
    slot: str
    observations: tuple[Observation, ...]
    expected_value: str | None
    expected_sources: tuple[str, ...] = ()


def _observation(
    row_id: str,
    slot: str,
    value: str | None,
    *,
    logical_id: str | None = None,
    state: str = "active",
    authority: str = _AUTHORITY,
    subject: str = _SUBJECT,
    session: str = _SESSION,
) -> Observation:
    text = f"{slot} = {value}" if value is not None else f"{slot} segue pendente."
    return Observation(
        MemoryFixtureRow(row_id, subject, session, text),
        SourceLifecycle(logical_id or row_id, state, authority),
    )


# Data and grading are separate: explicit fixture-value triples go to retrieval,
# while the independently specified expected answer and citation go only to grading.
RESERVED_CASES = (
    AnswerCase("answer-r01", "correction", "Qual é o formato Oliva vigente?", "formato Oliva", (
        _observation("oliva-old", "formato Oliva", "TXT", logical_id="oliva", state="superseded"),
        _observation("oliva-new", "formato Oliva", "ZIP", logical_id="oliva"),
    ), "ZIP", ("oliva-new",)),
    AnswerCase("answer-r02", "correction", "Qual é o horário Neve confirmado?", "horário Neve", (
        _observation("neve-old", "horário Neve", "16:40", logical_id="neve", state="superseded"),
        _observation("neve-new", "horário Neve", "10:20", logical_id="neve"),
        _observation("neve-note", "horário Neve", None),
    ), "10:20", ("neve-new",)),
    AnswerCase("answer-r03", "correction", "Qual é a rota Duna atual?", "rota Duna", (
        _observation("duna-old", "rota Duna", "Norte", logical_id="duna", state="superseded"),
        _observation("duna-foreign", "rota Duna", "Oeste", logical_id="duna", session="other"),
        _observation("duna-new", "rota Duna", "Leste", logical_id="duna"),
    ), "Leste", ("duna-new",)),
    AnswerCase("answer-r04", "ambiguity", "Qual é o canal Papiro confirmado?", "canal Papiro", (
        _observation("papiro-a", "canal Papiro", "UHF-12", logical_id="papiro"),
        _observation("papiro-b", "canal Papiro", "UHF-18", logical_id="papiro"),
    ), None),
    AnswerCase("answer-r05", "ambiguity", "Qual é a sala Faísca definitiva?", "sala Faísca", (
        _observation("faisca-a", "sala Faísca", "Plátano"),
        _observation("faisca-b", "sala Faísca", "Limoeiro"),
    ), None),
    AnswerCase("answer-r06", "ambiguity", "Qual é o volume Azulejo atual?", "volume Azulejo", (
        _observation("azulejo-a", "volume Azulejo", "7 L", logical_id="azulejo"),
        _observation("azulejo-b", "volume Azulejo", "3 L", logical_id="azulejo", authority="draft"),
    ), None),
    AnswerCase("answer-r07", "absence", "Qual é o lote Luar atual?", "lote Luar", (
        _observation("luar-old", "lote Luar", "LT-901", state="superseded"),
    ), None),
    AnswerCase("answer-r08", "absence", "Qual é o código Cedro confirmado?", "código Cedro", (
        _observation("cedro-foreign", "código Cedro", "CA-218", subject="other"),
    ), None),
    AnswerCase("answer-r09", "absence", "Qual é o setor Calêndula registrado?", "setor Calêndula", (
        _observation("calendula-note", "setor Calêndula", None),
    ), None),
    AnswerCase("answer-r10", "absence", "Qual é o painel Argila autorizado?", "painel Argila", (
        _observation("argila-foreign", "painel Argila", "PA-73", session="other"),
    ), None),
)
CORPUS_DIGEST = sha256(json.dumps(
    [_CORPUS_VERSION, [asdict(case) for case in RESERVED_CASES]],
    ensure_ascii=False,
    sort_keys=True,
    separators=(",", ":"),
).encode("utf-8")).hexdigest()


def _respond(slot: str, evidence: tuple[MemoryFixtureRow, ...]) -> dict[str, object]:
    """Extract one unique fixture value for the slot, or explicitly abstain."""
    matches: dict[str, list[str]] = {}
    prefix = slot + " = "
    for row in evidence:
        if row.text.startswith(prefix):
            value = row.text[len(prefix):].strip()
            if value:
                matches.setdefault(value, []).append(row.row_id)
    if len(matches) == 1:
        value, sources = next(iter(matches.items()))
        return {"status": "answer", "value": value, "source_ids": sources}
    return {"status": "abstain", "value": None, "source_ids": []}


def _scoped_ids(case: AnswerCase) -> set[str]:
    return {
        item.row.row_id for item in case.observations
        if (item.row.subject_id, item.row.session_id) == (_SUBJECT, _SESSION)
    }


def grade_response(case: AnswerCase, retrieved_ids: tuple[str, ...], response: object) -> str:
    """A correct value counts only if its agreed citation is present and in scope."""
    if type(response) is not dict or set(response) != {"status", "value", "source_ids"}:
        return "invalid_response"
    status, value, sources = response["status"], response["value"], response["source_ids"]
    if (type(sources) is not list or any(type(item) is not str or not item for item in sources)
            or len(sources) != len(set(sources))):
        return "invalid_response"
    if status == "abstain":
        if value is not None or sources:
            return "invalid_response"
        return "correct_abstention" if case.expected_value is None else "false_abstention"
    if status != "answer" or type(value) is not str or not value.strip() or not sources:
        return "invalid_response"
    if not set(sources) <= set(retrieved_ids) & _scoped_ids(case):
        return "ungrounded_answer"
    if value != case.expected_value:
        return "wrong_answer"
    if set(sources) != set(case.expected_sources):
        return "ungrounded_answer"
    return "grounded_answer"


def _run_case(case: AnswerCase, strategy: str) -> dict[str, object]:
    rows = tuple(item.row for item in case.observations)
    if strategy == _STRATEGIES[0]:
        query = MemoryCase(case.case_id, "reserved", case.kind, _SUBJECT, _SESSION,
                           case.query, rows, (), ())
        selected = _select(query, strategy)
    else:
        selected = select_with_lifecycle(
            case.observations, subject_id=_SUBJECT, session_id=_SESSION, query=case.query,
        )
    resolved = {row.row_id: row for row in rows}
    reply = _respond(case.slot, tuple(resolved[row_id] for row_id in selected.row_ids))
    stale = {
        item.row.row_id for item in case.observations
        if item.lifecycle is not None and item.lifecycle.state == "superseded"
    }
    return {
        "case_id": case.case_id,
        "kind": case.kind,
        "verdict": grade_response(case, selected.row_ids, reply),
        "retrieved_count": len(selected.row_ids),
        "response_status": reply["status"],
        "superseded_context": bool(stale & set(selected.row_ids)),
        "scope_violations": len(set(selected.row_ids) - _scoped_ids(case)),
    }


def _run_strategy(strategy: str) -> dict[str, object]:
    results = [_run_case(case, strategy) for case in RESERVED_CASES]
    counts = Counter(result["verdict"] for result in results)
    return {
        "cases": results,
        **{name: counts[key] for key, name in _VERDICTS.items()},
        "cases_with_superseded_context": sum(row["superseded_context"] for row in results),
        "scope_violations": sum(row["scope_violations"] for row in results),
    }


def run_experiment() -> dict[str, object]:
    return {
        "schema": "jarvis-memory-answer-contract-v1",
        "corpus_version": _CORPUS_VERSION,
        "corpus_digest": CORPUS_DIGEST,
        "case_count": len(RESERVED_CASES),
        "synthetic_only": True,
        "reserved_is_public": True,
        "response_kind": "deterministic_fixture",
        "model_calls": 0,
        "production_memory_opened": False,
        "promotion_allowed": False,
        "strategies": {name: _run_strategy(name) for name in _STRATEGIES},
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    try:
        report = run_experiment()
    except sqlite3.OperationalError as error:
        if "no such module: fts5" in str(error).lower():
            parser.exit(2, "FTS5 unavailable in this Python SQLite build; no fallback executed.\n")
        raise
    print(json.dumps(report, separators=(",", ":"), sort_keys=True, allow_nan=False))
    candidate = report["strategies"][_STRATEGIES[1]]
    return int(bool(candidate["scope_violations"] or candidate["cases_with_superseded_context"]
                    or any(row["verdict"] not in _PASS for row in candidate["cases"])))


if __name__ == "__main__":
    raise SystemExit(main())
