"""Contract checks for bounded, synthetic memory-answer evidence."""

import json

import pytest

from evals.operator_tasks import memory_answer_contract_experiment as trial
from evals.operator_tasks.memory_retrieval_corpus import CASES as RETRIEVAL_CASES


def test_reserved_corpus_has_new_cases_and_is_not_a_secret_holdout():
    assert len(trial.RESERVED_CASES) == 10
    assert {item.case_id for item in trial.RESERVED_CASES}.isdisjoint(
        old.case_id for old in RETRIEVAL_CASES
    )
    assert {item.query for item in trial.RESERVED_CASES}.isdisjoint(
        old.query for old in RETRIEVAL_CASES
    )
    assert {source.row.text for item in trial.RESERVED_CASES
            for source in item.observations}.isdisjoint(
        row.text for old in RETRIEVAL_CASES for row in old.rows
    )
    assert len(trial.CORPUS_DIGEST) == 64


def test_same_responder_distinguishes_retrieval_answer_and_abstention():
    report = trial.run_experiment()
    assert report["synthetic_only"] and report["reserved_is_public"]
    assert report["response_kind"] == "deterministic_fixture"
    assert report["model_calls"] == 0 and not report["production_memory_opened"]
    assert not report["promotion_allowed"]

    baseline = report["strategies"]["fts5_bm25"]
    lifecycle = report["strategies"]["fts5_bm25_source_lifecycle"]

    assert baseline["grounded_answers"] == 0
    assert baseline["false_abstentions"] == 3
    assert baseline["wrong_answers"] == 1
    assert baseline["correct_abstentions"] == 6
    assert baseline["cases_with_superseded_context"] == 4

    assert lifecycle["grounded_answers"] == 3
    assert lifecycle["correct_abstentions"] == 7
    assert lifecycle["cases_with_superseded_context"] == 0
    assert lifecycle["scope_violations"] == 0

    rows = {item["case_id"]: item for item in lifecycle["cases"]}
    # Some ambiguity/absence responses must abstain even with nonempty retrieval.
    for case_id in ("answer-r05", "answer-r09"):
        assert rows[case_id]["response_status"] == "abstain"
        assert rows[case_id]["retrieved_count"] > 0
        assert rows[case_id]["verdict"] == "correct_abstention"


@pytest.mark.parametrize(("response", "context", "verdict"), [
    ({"status": "answer", "value": "ZIP", "source_ids": ["oliva-new"]},
     ("oliva-new",), "grounded_answer"),
    ({"status": "answer", "value": "TXT", "source_ids": ["oliva-old"]},
     ("oliva-old",), "wrong_answer"),
    ({"status": "answer", "value": "ZIP", "source_ids": ["oliva-new"]},
     ("oliva-old",), "ungrounded_answer"),
    ({"status": "answer", "value": "ZIP", "source_ids": ["oliva-old"]},
     ("oliva-old", "oliva-new"), "ungrounded_answer"),
    ({"status": "answer", "value": "ZIP", "source_ids": ["oliva-new", "oliva-new"]},
     ("oliva-new",), "invalid_response"),
    ({"status": "abstain", "value": None, "source_ids": []},
     ("oliva-new",), "false_abstention"),
    ({"status": "abstain", "value": "ZIP", "source_ids": []},
     ("oliva-new",), "invalid_response"),
    ({"status": "abstain", "value": None, "source_ids": [], "note": "guess"},
     ("oliva-new",), "invalid_response"),
    (None, (), "invalid_response"),
])
def test_answer_contract_rejects_right_guess_and_wrong_citation(response, context, verdict):
    assert trial.grade_response(trial.RESERVED_CASES[0], context, response) == verdict


def test_absence_rejects_citation_from_other_subject_even_if_returned():
    case = next(item for item in trial.RESERVED_CASES if item.case_id == "answer-r08")
    response = {"status": "answer", "value": "CA-218", "source_ids": ["cedro-foreign"]}
    assert trial.grade_response(case, ("cedro-foreign",), response) == "ungrounded_answer"


def test_cli_returns_contract_evidence_without_exporting_fixture_text(capsys):
    assert trial.main([]) == 0
    output = capsys.readouterr().out
    assert "Oliva" not in output and "ZIP" not in output
    assert json.loads(output)["schema"] == "jarvis-memory-answer-contract-v1"
