"""Opt-in evidence survives the process, without retaining the selected report."""

import json
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from job_service import JobStoreError, SqliteJobStore

from apps.jarvis_console import report_change_job as job

NOW = datetime(2026, 12, 4, tzinfo=UTC)
PAYLOAD = b"independent synthetic receipt example\r\n"
SCOPE = {"actor_ref": "report-receipt-test", "session_ref": "owner-session"}


@pytest.fixture
def flow(tmp_path):
    db = tmp_path / "jobs.sqlite3"
    report = tmp_path / "private-selected-report.txt"
    report.write_bytes(PAYLOAD)
    store = SqliteJobStore(db, clock=lambda: NOW)
    runner = job.ReportChangeJobRunner(store, "first-worker", persist_observation=True)
    return db, report, store, runner


def register(runner, key, request):
    return runner.register(key, request, deadline=NOW + timedelta(minutes=2), authorized=True)


def run(runner, key, request):
    return runner.run_once(key, request, expected_version=0, authorized=True)


@pytest.mark.parametrize("status", ["baseline", "unchanged", "changed"])
def test_receipt_is_reopened_in_a_different_process_without_the_source(flow, status):
    db, report, _, runner = flow
    digest = sha256(PAYLOAD).hexdigest()
    prev = {"baseline": None, "unchanged": digest, "changed": "f" * 64}[status]
    request = job.ReportChangeInput(report, **SCOPE, previous_sha256=prev)
    register(runner, "recover", request)
    initial = run(runner, "recover", request)
    assert initial["read_attempted"] and initial["job"]["status"] == "succeeded"
    assert initial["observation"]["observed_sha256"] == digest
    assert initial["observation"]["status"] == status
    report.rename(report.with_name("source-offline.txt"))
    assert not report.exists()
    script = (
        "import json, sys; from pathlib import Path; from datetime import datetime; "
        "from apps.jarvis_console import report_change_job as j; "
        "a=json.loads(sys.argv[1]); s=j.SqliteJobStore(a['db'], "
        "clock=lambda: datetime.fromisoformat(a['now'])); "
        "r=j.ReportChangeJobRunner(s,'fresh-worker',persist_observation=True); "
        "q=j.ReportChangeInput(Path(a['path']),**a['scope'],previous_sha256=a['prev']); "
        "print(json.dumps(r.run_once('recover',q,expected_version=0,authorized=True)))"
    )
    result = subprocess.run(
        [sys.executable, "-B", "-c", script, json.dumps({
            "db": str(db), "path": str(report), "scope": SCOPE, "prev": prev,
            "now": NOW.isoformat(),
        })],
        cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 0, result.stderr
    recovered = json.loads(result.stdout)
    assert recovered["observation"] == initial["observation"]
    assert recovered["job"] == initial["job"]
    assert recovered["read_attempted"] is False
    assert recovered["notification_sent"] is recovered["automatic_execution"] is False
    assert recovered["authority"] == "none"
    blob = db.read_bytes()
    assert str(report).encode() not in blob
    assert PAYLOAD.strip() not in blob


def test_existing_scope_and_authorization_also_bind_recovered_receipts(flow):
    _, report, store, runner = flow
    request = job.ReportChangeInput(report, **SCOPE)
    register(runner, "scoped", request)
    assert run(runner, "scoped", request)["observation"] is not None
    with pytest.raises(JobStoreError, match="report_change_opt_in_required"):
        runner.run_once("scoped", request, expected_version=0)
    other = job.ReportChangeInput(report, actor_ref=SCOPE["actor_ref"], session_ref="isolated")
    with pytest.raises(JobStoreError, match="job_unavailable"):
        run(runner, "scoped", other)
    other_actor = job.ReportChangeInput(
        report, actor_ref="isolated", session_ref=SCOPE["session_ref"],
    )
    with pytest.raises(JobStoreError, match="job_unavailable"):
        run(runner, "scoped", other_actor)
    other_input = job.ReportChangeInput(report, **SCOPE, previous_sha256="a" * 64)
    with pytest.raises(JobStoreError, match="report_change_binding_refused"):
        run(runner, "scoped", other_input)
    disabled = job.ReportChangeJobRunner(store, "default-worker")
    assert run(disabled, "scoped", request)["observation"] is None
    register(disabled, "legacy", request)
    assert run(disabled, "legacy", request)["observation"] is not None
    assert run(runner, "legacy", request)["observation"] is None


def test_cancel_after_the_read_prevents_persistence_and_replay(flow, monkeypatch):
    _, report, store, runner = flow
    request = job.ReportChangeInput(report, **SCOPE)
    register(runner, "cancelled", request)
    real = job.check_report

    def read_then_cancel(*args, **kwargs):
        observation = real(*args, **kwargs)
        snapshot = store.get("cancelled", **SCOPE)
        store.cancel("cancelled", expected_version=snapshot.version, **SCOPE)
        return observation

    monkeypatch.setattr(job, "check_report", read_then_cancel)
    result = run(runner, "cancelled", request)
    assert result["job"]["status"] == "cancelled"
    assert result["read_attempted"] is True and result["observation"] is None
    again = run(runner, "cancelled", request)
    assert again["observation"] is None and not again["read_attempted"]


@pytest.mark.parametrize("failure", ["ABORT,'synthetic failure'", "IGNORE"])
def test_failed_receipt_write_cannot_commit_succeeded(flow, failure):
    db, report, store, runner = flow
    request = job.ReportChangeInput(report, **SCOPE)
    register(runner, "create-table", request)
    assert run(runner, "create-table", request)["job"]["status"] == "succeeded"
    with sqlite3.connect(db) as connection:
        connection.execute(f"""
            CREATE TRIGGER test_insert_failure BEFORE INSERT ON report_change_receipts_v1
            WHEN NEW.job_id='atomic' BEGIN SELECT RAISE({failure}); END
        """)
    register(runner, "atomic", request)
    first = run(runner, "atomic", request)
    assert first["read_attempted"] and first["observation"] is None
    assert store.get("atomic", **SCOPE).status == "needs_decision"
    second = run(runner, "atomic", request)
    assert not second["read_attempted"] and second["observation"] is None


@pytest.mark.parametrize("defect", ["shape", "wrong_digest", "wrong_status", "wrong_job"])
def test_invalid_receipt_is_refused_without_dispatch(flow, monkeypatch, defect):
    db, report, store, runner = flow
    request = job.ReportChangeInput(report, **SCOPE)
    register(runner, "subject", request)
    assert run(runner, "subject", request)["job"]["status"] == "succeeded"

    # Even an intact digest copied from another job is not this job's receipt.
    if defect == "wrong_job":
        register(runner, "other", request)
        assert run(runner, "other", request)["job"]["status"] == "succeeded"
    with sqlite3.connect(db) as connection:
        if defect == "wrong_job":
            connection.execute("DELETE FROM report_change_receipts_v1 WHERE job_id='subject'")
            connection.execute("UPDATE report_change_receipts_v1 SET job_id='subject'")
        elif defect == "wrong_status":
            connection.execute("UPDATE report_change_receipts_v1 SET status='changed'")
        else:
            connection.execute(
                "UPDATE report_change_receipts_v1 SET observed_sha256=?",
                ("invalid" if defect == "shape" else "a" * 64,),
            )

    def no_read(*args, **kwargs):
        pytest.fail("corruption must never trigger another read")

    monkeypatch.setattr(job, "check_report", no_read)
    restarted = job.ReportChangeJobRunner(
        SqliteJobStore(db, clock=lambda: NOW), "new-worker", persist_observation=True,
    )
    with pytest.raises(JobStoreError, match="invalid_report_change_observation"):
        run(restarted, "subject", request)
    assert store.get("subject", **SCOPE).attempts == 1


def test_expired_lease_cannot_commit_a_receipt_or_retry(flow, monkeypatch):
    _, report, store, runner = flow
    request = job.ReportChangeInput(report, **SCOPE)
    register(runner, "expiry", request)
    real = job.check_report

    def read_then_expire(*args, **kwargs):
        observation = real(*args, **kwargs)
        monkeypatch.setattr(store, "_clock", lambda: NOW + timedelta(seconds=31))
        return observation

    monkeypatch.setattr(job, "check_report", read_then_expire)
    first = run(runner, "expiry", request)
    assert first["job"]["status"] == "needs_decision"
    assert first["observation"] is None and first["read_attempted"]
    second = run(runner, "expiry", request)
    assert second["observation"] is None and not second["read_attempted"]


def test_default_runner_never_initializes_receipts(flow):
    db, report, store, runner = flow
    request = job.ReportChangeInput(report, **SCOPE)
    normal = job.ReportChangeJobRunner(store, "default-worker")
    register(normal, "legacy", request)
    assert run(normal, "legacy", request)["observation"] is not None
    assert run(runner, "legacy", request)["observation"] is None
    with sqlite3.connect(db) as connection:
        assert not connection.execute(
            "SELECT 1 FROM sqlite_master WHERE name LIKE 'report_change_receipts%'"
        ).fetchall()
    with pytest.raises(JobStoreError, match="invalid_report_change_receipt_mode"):
        job.ReportChangeJobRunner(store, "invalid", persist_observation=1)


def test_competing_delivery_recovers_winners_receipt_without_duplicate_read(flow, monkeypatch):
    db, report, store, losing = flow
    request = job.ReportChangeInput(report, **SCOPE)
    winning = job.ReportChangeJobRunner(
        SqliteJobStore(db, clock=lambda: NOW), "winner", persist_observation=True,
    )
    register(losing, "one-read", request)
    claim = store.claim
    check = job.check_report
    reads = []

    def observe(*args, **kwargs):
        reads.append(args[0])
        return check(*args, **kwargs)

    def interleave(*args, **kwargs):
        win = run(winning, "one-read", request)
        assert win["read_attempted"] and win["observation"]["status"] == "baseline"
        return claim(*args, **kwargs)

    monkeypatch.setattr(job, "check_report", observe)
    monkeypatch.setattr(store, "claim", interleave)
    duplicate = run(losing, "one-read", request)
    assert not duplicate["read_attempted"]
    assert duplicate["observation"]["observed_sha256"] == sha256(PAYLOAD).hexdigest()
    assert duplicate["job"]["attempts"] == 1
    assert reads == [report]
