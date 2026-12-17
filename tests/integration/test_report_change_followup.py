"""A prior receipt is an observation, never consent for a new read."""

import sqlite3
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest
from job_service import JobStoreError, SqliteJobStore

from apps.jarvis_console import report_change_job as job

NOW = datetime(2026, 12, 12, tzinfo=UTC)
DEADLINE = NOW + timedelta(minutes=1)


def reopen(db, enabled=True):
    return job.ReportChangeJobRunner(
        SqliteJobStore(db, clock=lambda: NOW), "report-worker", persist_observation=enabled,
    )


def submit(runner, name, request):
    runner.register(name, request, deadline=DEADLINE, authorized=True)
    return runner.run_once(name, request, expected_version=0, authorized=True)


@pytest.fixture
def flow(tmp_path):
    report = tmp_path / "selected.txt"
    report.write_bytes(b"first private text")
    db = tmp_path / "jobs.db"
    source = job.ReportChangeInput(report, "owner", "session")
    runner = reopen(db)
    assert submit(runner, "first", source)["observation"]["status"] == "baseline"
    return db, source


def test_prior_observation_can_seed_multiple_generations_across_restarts(flow, monkeypatch):
    db, first = flow
    first.report.unlink()
    after = reopen(db)
    second = after.followup_input("first", first, authorized=True)
    assert second.previous_sha256 == sha256(b"first private text").hexdigest()
    after.register("second", second, deadline=DEADLINE, authorized=True)

    calls = []
    original = job.check_report

    def observe(path, **options):
        calls.append(path)
        return original(path, **options)

    monkeypatch.setattr(job, "check_report", observe)
    first.report.write_bytes(b"updated private text")
    restarted = reopen(db)
    rebuilt = restarted.followup_input("first", first, authorized=True)
    result = submit(restarted, "second", rebuilt)
    assert result["observation"]["status"] == "changed"
    assert result["observation"]["followup_candidate"] is True
    assert result["notification_sent"] is result["automatic_execution"] is False
    assert result["authority"] == "none"
    third = reopen(db).followup_input("second", rebuilt, authorized=True)
    assert submit(reopen(db), "third", third)["observation"]["status"] == "unchanged"
    fourth = reopen(db).followup_input("third", third, authorized=True)
    assert submit(reopen(db), "fourth", fourth)["observation"]["status"] == "unchanged"
    first.report.unlink()
    duplicate = submit(reopen(db), "second", rebuilt)
    assert duplicate["observation"] == result["observation"]
    assert not duplicate["read_attempted"]
    assert calls == [first.report] * 3
    for token in (b"first private text", b"updated private text", str(first.report).encode()):
        assert token not in db.read_bytes()


def test_followup_refuses_missing_permission_wrong_scope_or_substituted_ancestor(flow):
    db, source = flow
    runner = reopen(db)
    with pytest.raises(JobStoreError, match="opt_in"):
        runner.followup_input("first", source)
    with pytest.raises(JobStoreError, match="receipt"):
        reopen(db, False).followup_input("first", source, authorized=True)
    for other in (
        replace(source, actor_ref="foreign"),
        replace(source, session_ref="foreign"),
        replace(source, report=source.report.with_name("other.txt")),
        replace(source, previous_sha256="a" * 64),
    ):
        with pytest.raises(JobStoreError):
            runner.followup_input("first", other, authorized=True)
    child = runner.followup_input("first", source, authorized=True)
    with pytest.raises(JobStoreError):
        runner.register("first", child, deadline=DEADLINE, authorized=True)
    with pytest.raises(JobStoreError, match="opt_in"):
        runner.register("second", child, deadline=DEADLINE)
    with pytest.raises(JobStoreError):
        submit(runner, "wrong-path", replace(child, report=source.report.with_name("other.txt")))
    with pytest.raises(JobStoreError):
        submit(runner, "wrong-actor", replace(child, actor_ref="foreign"))
    with pytest.raises(JobStoreError):
        submit(runner, "wrong-session", replace(child, session_ref="foreign"))
    with pytest.raises(JobStoreError):
        submit(runner, "wrong-digest", replace(child, previous_sha256="a" * 64))
    with pytest.raises(JobStoreError):
        submit(reopen(db, False), "disabled", child)
    runner.register("second", child, deadline=DEADLINE, authorized=True)
    with pytest.raises(JobStoreError, match="opt_in"):
        runner.run_once("second", child, expected_version=0)
    submit(runner, "same-bytes", source)
    different = runner.followup_input("same-bytes", source, authorized=True)
    assert child.previous_sha256 == different.previous_sha256
    manual = replace(source, previous_sha256=child.previous_sha256)
    for incorrect in (different, manual):
        with pytest.raises(JobStoreError, match="binding"):
            runner.run_once("second", incorrect, expected_version=0, authorized=True)
    assert runner.store.get("second", **child.scope).attempts == 0


def test_parent_receipt_corrupted_after_registration_fails_before_claim(flow, monkeypatch):
    db, source = flow
    runner = reopen(db)
    child = runner.followup_input("first", source, authorized=True)
    runner.register("second", child, deadline=DEADLINE, authorized=True)
    with sqlite3.connect(db) as connection:
        connection.execute(
            "UPDATE report_change_receipts_v1 SET observed_sha256=? WHERE job_id='first'",
            ("a" * 64,),
        )
    monkeypatch.setattr(job, "check_report", lambda *a, **k: pytest.fail("unexpected read"))
    with pytest.raises(JobStoreError, match="invalid_report_change_observation"):
        reopen(db).run_once("second", child, expected_version=0, authorized=True)
    assert runner.store.get("second", **child.scope).attempts == 0
    paused = runner.pause("second", child, expected_version=0, authorized=True)
    assert paused.status == "needs_decision"


@pytest.mark.parametrize("phase", ["registered", "cancelled", "legacy"])
def test_no_inference_of_a_baseline_when_no_receipt_exists(flow, phase, monkeypatch):
    db, source = flow
    runner = reopen(db)
    if phase == "legacy":
        submit(reopen(db, False), "no-receipt", source)
    else:
        runner.register("no-receipt", source, deadline=DEADLINE, authorized=True)
        if phase == "cancelled":
            runner.store.cancel("no-receipt", **source.scope, expected_version=0)
    monkeypatch.setattr(job, "check_report", lambda *a, **k: pytest.fail("unexpected read"))
    with pytest.raises(JobStoreError, match="receipt_required"):
        runner.followup_input("no-receipt", source, authorized=True)


def test_receipt_seeded_by_a_manual_digest_preserves_the_old_binding(flow):
    db, source = flow
    runner = reopen(db)
    manual = replace(source, previous_sha256="0" * 64)
    assert submit(runner, "manual", manual)["observation"]["status"] == "changed"
    with pytest.raises(JobStoreError, match="binding"):
        runner.followup_input("manual", source, authorized=True)
    child = runner.followup_input("manual", manual, authorized=True)
    assert child.baseline_job_id == "manual"
    assert submit(runner, "next", child)["observation"]["status"] == "unchanged"
