"""Offline retrieval experiment: scope, evidence grading and CLI, never inference."""

import json
import subprocess
import sys
from collections import Counter
from dataclasses import replace

from evals.operator_tasks.memory_retrieval_corpus import CASES, CORPUS_DIGEST, corpus_digest
from evals.operator_tasks.memory_retrieval_experiment import (
    STRATEGIES,
    _fts_match,
    _grade,
    _select,
    run_experiment,
)


def _case(kind):
    return next(case for case in CASES if case.split == "development" and case.kind == kind)


def test_frozen_splits_are_disjoint_and_cover_each_task_kind():
    assert len({case.case_id for case in CASES}) == 30
    assert len({(case.subject_id, case.session_id) for case in CASES}) == 30
    assert Counter(case.split for case in CASES) == {"development": 20, "reserved": 10}
    assert all(Counter(case.kind for case in CASES if case.split == split) == {
        "direct": count, "multi": count, "correction": count, "absence": count, "isolation": count,
    } for split, count in (("development", 4), ("reserved", 2)))
    frozen = "8ec812d8ab86cfeddc3661ca45f7a6a778f443169b00111ee3b9e71b9c6e2dc4"
    assert corpus_digest(CASES) == CORPUS_DIGEST == frozen


def test_recall_all_requires_every_source_and_a_correction_can_still_be_stale():
    case = _case("multi")
    partial = _grade(case, case.expected_ids[:1])
    assert partial["any_evidence"] is True and partial["all_evidence"] is False
    assert partial["source_recall"] == 0.5
    assert _grade(case, case.expected_ids)["all_evidence"] is True
    correction = _case("correction")
    assert _grade(correction, correction.expected_ids)["clean_correction"] is True
    stale = _grade(correction, correction.expected_ids + correction.superseded_ids)
    assert stale["all_evidence"] is True and stale["clean_correction"] is False
    assert stale["superseded_context"] is True


def test_fts_uses_searchable_original_text_and_accent_insensitive_exact_scope():
    case = _case("direct")
    row = next(row for row in case.rows if row.row_id in case.expected_ids)
    permitted = replace(row, text="O identificador da manutenção é abelia.")
    sibling_group = replace(
        permitted, row_id="other-group", session_id="another-group",
        text="A manutenção é ibisco.",
    )
    sibling_user = replace(
        permitted, row_id="other-user", subject_id="another-subject",
        text="A manutenção é carvalho.",
    )
    scenario = replace(case, query='Qual foi a manutencao?', rows=(
        permitted, sibling_group, sibling_user,
    ))
    result = _select(scenario, "fts5_bm25")
    assert result.row_ids == (permitted.row_id,)
    assert result.indexed_rows == 1
    assert result.projected_chars > len(permitted.text)
    assert result.projected_chars <= 4000
    denied = replace(scenario, rows=(sibling_group, sibling_user))
    assert all(not _select(denied, strategy).row_ids for strategy in STRATEGIES)


def test_query_terms_do_not_interpret_fts_syntax():
    assert _fts_match('"ópera" OR chave:* -campo') == '"ópera" OR "chave" OR "campo"'
    assert _fts_match("qual a de e?") == ""
    terms = _fts_match(" ".join(f"clue{i}" for i in range(150))).split(" OR ")
    assert len(terms) == 32 and terms[-1] == '"clue31"'


def test_local_development_export_contains_no_queries_texts_or_claims_of_inference():
    result = run_experiment("development", repeats=1)
    assert result["synthetic_only"] and result["model_calls"] == 0
    assert not result["promotion_allowed"] and not result["answers_evaluated"]
    assert result["split"] == "development" and result["case_count"] == 20
    for name in STRATEGIES:
        metrics = result["strategies"][name]
        assert metrics["answerable_cases"] == 12
        assert metrics["no_evidence_cases"] == 8
        assert metrics["scope_violation_count"] == 0
        assert metrics["max_context_characters"] <= 4000
        assert metrics["latency_samples"] == 20
    encoded = json.dumps(result, ensure_ascii=False)
    assert all(case.query not in encoded for case in CASES)


def test_module_cli_emits_machine_readable_report():
    process = subprocess.run(
        [sys.executable, "-m", "evals.operator_tasks.memory_retrieval_experiment",
         "--split", "development", "--repeats", "1"],
        capture_output=True, text=True, check=True, timeout=30,
    )
    assert process.stderr == ""
    assert json.loads(process.stdout)["case_count"] == 20
