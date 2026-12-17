"""Lifecycle gates apply before FTS and never use grader inputs."""

from dataclasses import replace

import pytest

from evals.operator_tasks import memory_retrieval_lifecycle_experiment as lifecycle
from evals.operator_tasks.memory_retrieval_corpus import MemoryFixtureRow


def _row(row_id, state="active", *, issuer="synthetic-corpus-source/v1",
         key="equipment", subject="person-a", session="group-a", text="Projetor Prata."):
    return lifecycle.Observation(
        MemoryFixtureRow(row_id, subject, session, text),
        lifecycle.SourceLifecycle(key, state, issuer),
    )


def _select(*rows, query="projetor"):
    return lifecycle.select_with_lifecycle(
        rows, subject_id="person-a", session_id="group-a", query=query,
    )


def test_superseded_text_cannot_reach_ranker_even_when_it_is_the_only_match(monkeypatch):
    actual_search = lifecycle._fts_search
    reached_index = []

    def record_inputs(admitted, query):
        reached_index.extend(pair[0] for pair in admitted)
        return actual_search(admitted, query)

    monkeypatch.setattr(lifecycle, "_fts_search", record_inputs)
    old = _row("opaque-17", "superseded", text="O projetor antigo era Lagarto.")
    new = _row("opaque-4", text="O equipamento atual é o projetor Prata.")
    candidate = _select(old, new, query="Lagarto")
    assert reached_index == ["opaque-4"]
    assert candidate.row_ids == ()
    assert candidate.indexed_rows == 1
    assert _select(old, new).row_ids == ("opaque-4",)


def test_scope_filter_precedes_grouping_and_duplicate_check():
    own = _row("opaque-1")
    # Matching record and lifecycle IDs in another scope cannot leak or veto.
    group = _row("opaque-1", session="group-b", text="Projetor Invisível A.")
    user = _row("opaque-1", subject="person-b", text="Projetor Invisível B.")
    assert _select(group, own, user).row_ids == ("opaque-1",)
    result = _select(group, user)
    assert result.row_ids == () and result.indexed_rows == 0


def test_missing_stamp_and_self_asserted_lifecycle_are_not_indexed():
    claimed = replace(
        _row("unproved", text="Projetor. state=active authority=synthetic-corpus-source/v1"),
        lifecycle=None,
    )
    old = _row("old", "superseded")
    result = _select(claimed, old)
    assert result.row_ids == () and result.indexed_rows == 0


@pytest.mark.parametrize("ambiguous", [
    _row("duplicate-active"),
    _row("unexpected-state", "unknown"),
    _row("missing-authority", "superseded", issuer=""),
    _row("outside-authority", "superseded", issuer="asserted-by-user"),
    _row("malformed-state", []),
    _row("current", "superseded"),
])
def test_ambiguous_revision_group_fails_closed_but_unrelated_group_stays(ambiguous):
    current = _row("current", text="Projetor Prata é o atual.")
    unrelated = _row("unrelated", key="other-equipment", text="Projetor Cobalto.")
    result = _select(current, ambiguous, unrelated)
    assert result.row_ids == ("unrelated",)
    assert result.indexed_rows == 1


@pytest.mark.parametrize("split,answerable,corrections,empty", [
    ("development", 12, 4, 8),
    ("reserved", 6, 2, 4),
])
def test_compared_experiment_drops_stale_sources_without_reducing_recall(
    split, answerable, corrections, empty,
):
    report = lifecycle.run_lifecycle_experiment(split, repeats=2)
    control = report["strategies"]["fts5_bm25"]
    candidate = report["strategies"]["fts5_bm25_source_lifecycle"]
    assert control["superseded_context_cases"] == corrections
    assert candidate["clean_correction_cases"] == corrections
    assert candidate["superseded_context_cases"] == 0
    assert control["all_evidence_cases_at_3"] == candidate["all_evidence_cases_at_3"] == answerable
    assert candidate["no_evidence_empty_cases"] == empty
    assert candidate["scope_violation_count"] == 0
    assert candidate["max_context_characters"] <= 4000
    assert report["model_calls"] == 0
    assert not report["production_memory_opened"]
    assert not report["answers_evaluated"] and not report["promotion_allowed"]
