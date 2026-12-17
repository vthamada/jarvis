"""Exercise the explicitly bound report job through a real, reopened SQLite ledger."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest
from job_service import FixtureJobWorker, JobSpec, JobStoreError, SqliteJobStore

_NOW = datetime(2026, 11, 22, tzinfo=UTC)
_SCOPE = {"actor_ref": "operator-test", "session_ref": "report-review"}
_DEADLINE = _NOW + timedelta(minutes=2)


@pytest.fixture
def flow(tmp_path):
    from apps.jarvis_console import report_change_job

    database = tmp_path / "jobs.sqlite3"
    store = SqliteJobStore(database, clock=lambda: _NOW)
    runner = report_change_job.ReportChangeJobRunner(store, "report-worker")
    report = tmp_path / "selected-report.txt"
    report.write_bytes(b"state: draft\r\n")
    return report_change_job, database, store, runner, report


def test_report_task_kind_is_distinct_and_fixture_worker_refuses_before_claim(tmp_path):
    store = SqliteJobStore(tmp_path / "jobs.sqlite3", clock=lambda: _NOW)
    spec = JobSpec("watch-1", **_SCOPE, responsibility_ref="report-change-check",
                   approved_step_ref="report-" + "a" * 64, task_ref="report-change:check",
                   deadline=_DEADLINE, max_attempts=1)
    store.register(spec)
    worker = FixtureJobWorker(store, "fixture-worker")
    with pytest.raises(JobStoreError, match="fixture_worker_report_refused"):
        worker.run_once("watch-1", expected_version=0, **_SCOPE)
    report_job = store.get("watch-1", **_SCOPE)
    assert report_job.status == "registered" and report_job.attempts == 0
    assert report_job.telemetry()["evidence_mode"] == "metadata_ledger"
    store.register(JobSpec("fixture-1", **_SCOPE, responsibility_ref="fixture-work",
                           approved_step_ref="fixture-step", task_ref="fixture:success",
                           deadline=_DEADLINE))
    assert worker.run_once("fixture-1", expected_version=0, **_SCOPE).status == "succeeded"
    assert store.get("watch-1", **_SCOPE) == report_job


def test_authorized_baseline_change_and_restart_deduplicate_same_job(flow, monkeypatch):
    module, database, store, runner, report = flow
    draft = report.read_bytes()
    baseline = module.ReportChangeInput(report=report, **_SCOPE)
    new = runner.register("baseline", baseline, deadline=_DEADLINE, authorized=True)
    first = runner.run_once("baseline", baseline, expected_version=new.version, authorized=True)
    assert first["observation"]["status"] == "baseline"
    assert first["observation"]["observed_sha256"] == sha256(draft).hexdigest()

    observed = module.ReportChangeInput(report=report, previous_sha256=sha256(draft).hexdigest(),
                                        **_SCOPE)
    runner.register("unchanged", observed, deadline=_DEADLINE, authorized=True)
    assert runner.run_once(
        "unchanged", observed, expected_version=0, authorized=True,
    )["observation"]["status"] == "unchanged"

    updated = b"state: approved"
    report.write_bytes(updated)
    runner.register("next-check", observed, deadline=_DEADLINE, authorized=True)
    result = runner.run_once("next-check", observed, expected_version=0, authorized=True)
    assert result["job"]["status"] == "succeeded"
    assert result["observation"]["status"] == "changed"
    assert result["observation"]["followup_candidate"] is True
    assert result["observation"]["observed_sha256"] == sha256(updated).hexdigest()
    for token in (str(report), updated.decode(), draft.decode()):
        assert token not in repr(result)
    assert result["notification_sent"] is False and result["automatic_execution"] is False
    assert report.read_bytes() == updated
    done = store.get("next-check", **_SCOPE)
    assert done.attempts == 1 and done.spec.approved_step_ref.startswith("report-")
    assert str(report).encode() not in database.read_bytes()

    def no_read(*args, **kwargs):
        pytest.fail("completed check was repeated")

    monkeypatch.setattr(module, "check_report", no_read)
    restarted = module.ReportChangeJobRunner(
        SqliteJobStore(database, clock=lambda: _NOW), "report-worker-restart",
    )
    assert restarted.register(
        "next-check", observed, deadline=_DEADLINE, authorized=True,
    ) == done
    duplicate = restarted.run_once("next-check", observed, expected_version=0, authorized=True)
    assert duplicate["job"] == done.telemetry()
    assert duplicate["observation"] is None and duplicate["read_attempted"] is False


def test_authorization_scope_and_input_binding_refuse_without_read(flow, monkeypatch):
    module, _, store, runner, report = flow
    req = module.ReportChangeInput(report=report, **_SCOPE)

    def no_read(*args, **kwargs):
        pytest.fail("unapproved check touched a report")

    monkeypatch.setattr(module, "check_report", no_read)
    with pytest.raises(JobStoreError, match="report_change_opt_in_required"):
        runner.register("job-ref", req, deadline=_DEADLINE)
    with pytest.raises(JobStoreError, match="job_unavailable"):
        store.get("job-ref", **_SCOPE)
    runner.register("job-ref", req, deadline=_DEADLINE, authorized=True)
    with pytest.raises(JobStoreError, match="report_change_opt_in_required"):
        runner.run_once("job-ref", req, expected_version=0)
    wrong_scope = module.ReportChangeInput(report=report, actor_ref="someone-else",
                                          session_ref=_SCOPE["session_ref"])
    with pytest.raises(JobStoreError, match="job_unavailable"):
        runner.run_once("job-ref", wrong_scope, expected_version=0, authorized=True)
    for replacement in (
        module.ReportChangeInput(report=report.with_name("another.txt"), **_SCOPE),
        module.ReportChangeInput(report=report, previous_sha256="b" * 64, **_SCOPE),
    ):
        with pytest.raises(JobStoreError, match="report_change_binding_refused"):
            runner.run_once("job-ref", replacement, expected_version=0, authorized=True)
    assert store.get("job-ref", **_SCOPE).attempts == 0


@pytest.mark.parametrize("winner_status", ("running", "succeeded"))
def test_duplicate_between_snapshot_and_claim_returns_status_only(flow, monkeypatch, winner_status):
    module, database, store, runner, report = flow
    req = module.ReportChangeInput(report=report, **_SCOPE)
    registered = runner.register("watch-1", req, deadline=_DEADLINE, authorized=True)
    other_store = SqliteJobStore(database, clock=lambda: _NOW)
    other = module.ReportChangeJobRunner(other_store, "other-worker")
    claim = store.claim
    actual_check = module.check_report
    reads = []

    def count_read(*args, **kwargs):
        reads.append(args[0])
        return actual_check(*args, **kwargs)

    def competing_claim(*args, **kwargs):
        # Ordinary SQLite connections commit the other worker's changes
        # after runner's initial get and before its real claim CAS.
        if winner_status == "running":
            assert other_store.claim(
                "watch-1", worker_id="other-worker", expected_version=registered.version, **_SCOPE,
            ) is not None
        else:
            winner = other.run_once(
                "watch-1", req, expected_version=registered.version, authorized=True,
            )
            assert winner["observation"]["status"] == "baseline"
        return claim(*args, **kwargs)

    monkeypatch.setattr(module, "check_report", count_read)
    monkeypatch.setattr(store, "claim", competing_claim)
    duplicate = runner.run_once(
        "watch-1", req, expected_version=registered.version, authorized=True,
    )

    latest = other_store.get("watch-1", **_SCOPE)
    assert latest.status == winner_status and latest.attempts == 1
    assert duplicate["job"] == latest.telemetry()
    assert duplicate["read_attempted"] is False and duplicate["observation"] is None
    assert reads == ([report] if winner_status == "succeeded" else [])


@pytest.mark.parametrize("operation", ("run_once", "pause"))
def test_stale_version_at_entry_keeps_cas_conflict(flow, monkeypatch, operation):
    module, _, store, runner, report = flow
    req = module.ReportChangeInput(report=report, **_SCOPE)
    registered = runner.register("watch-1", req, deadline=_DEADLINE, authorized=True)
    assert store.claim(
        "watch-1", worker_id="other-worker", expected_version=registered.version, **_SCOPE,
    ) is not None
    before = store.get("watch-1", **_SCOPE)

    def no_read(*args, **kwargs):
        pytest.fail("an already stale version touched the report")

    monkeypatch.setattr(module, "check_report", no_read)
    with pytest.raises(JobStoreError, match="^version_conflict$"):
        getattr(runner, operation)(
            "watch-1", req, expected_version=registered.version, authorized=True,
        )
    assert store.get("watch-1", **_SCOPE) == before


def test_pause_before_any_claim_is_not_treated_as_duplicate_read(flow, monkeypatch):
    module, database, store, runner, report = flow
    req = module.ReportChangeInput(report=report, **_SCOPE)
    registered = runner.register("watch-1", req, deadline=_DEADLINE, authorized=True)
    other = module.ReportChangeJobRunner(
        SqliteJobStore(database, clock=lambda: _NOW), "other-worker",
    )
    claim = store.claim

    def pause_before_claim(*args, **kwargs):
        other.pause("watch-1", req, expected_version=registered.version, authorized=True)
        return claim(*args, **kwargs)

    def no_read(*args, **kwargs):
        pytest.fail("a paused report was read")

    monkeypatch.setattr(store, "claim", pause_before_claim)
    monkeypatch.setattr(module, "check_report", no_read)
    with pytest.raises(JobStoreError, match="^version_conflict$"):
        runner.run_once("watch-1", req, expected_version=registered.version, authorized=True)
    latest = store.get("watch-1", **_SCOPE)
    assert latest.status == "needs_decision" and latest.attempts == 0


def test_pause_before_read_survives_restart(flow, monkeypatch):
    module, database, _, runner, report = flow
    req = module.ReportChangeInput(report=report, **_SCOPE)
    runner.register("watch-1", req, deadline=_DEADLINE, authorized=True)
    paused = runner.pause("watch-1", req, expected_version=0, authorized=True)

    def no_read(*args, **kwargs):
        pytest.fail("paused check was read")

    monkeypatch.setattr(module, "check_report", no_read)
    restarted = module.ReportChangeJobRunner(
        SqliteJobStore(database, clock=lambda: _NOW), "report-worker-restart",
    )
    result = restarted.run_once("watch-1", req, expected_version=0, authorized=True)
    assert result["observation"] is None and result["read_attempted"] is False
    assert result["job"] == paused.telemetry()
    assert paused.status == "needs_decision" and paused.attempts == 0


def test_pause_during_read_fences_a_late_observation(flow, monkeypatch):
    module, _, store, runner, report = flow
    req = module.ReportChangeInput(report=report, **_SCOPE)
    runner.register("watch-1", req, deadline=_DEADLINE, authorized=True)
    actual_check = module.check_report

    def check_then_pause(*args, **kwargs):
        observation = actual_check(*args, **kwargs)
        runner.pause("watch-1", req, expected_version=1, authorized=True)
        return observation

    monkeypatch.setattr(module, "check_report", check_then_pause)
    result = runner.run_once("watch-1", req, expected_version=0, authorized=True)
    assert result["read_attempted"] is True and result["observation"] is None
    assert result["job"]["status"] == "needs_decision"
    assert store.get("watch-1", **_SCOPE).attempts == 1


def test_failed_read_does_not_retry_when_file_is_fixed(flow):
    module, _, store, runner, report = flow
    report.write_bytes(b"x" * 8193)
    req = module.ReportChangeInput(report=report, **_SCOPE)
    runner.register("watch-1", req, deadline=_DEADLINE, authorized=True)
    result = runner.run_once("watch-1", req, expected_version=0, authorized=True)
    assert result["read_attempted"] is True and result["observation"] is None
    assert result["job"]["status"] == "needs_decision"
    report.write_bytes(b"fixed")
    duplicate = runner.run_once("watch-1", req, expected_version=0, authorized=True)
    assert duplicate["read_attempted"] is False and duplicate["observation"] is None
    assert duplicate["job"] == result["job"]
    with pytest.raises(JobStoreError, match="report_change_replay_refused"):
        store.retry("watch-1", expected_version=result["job"]["version"], **_SCOPE)


def test_expired_claim_never_rereads_after_reopen(flow, monkeypatch):
    module, database, store, runner, report = flow
    req = module.ReportChangeInput(report=report, **_SCOPE)
    runner.register("watch-1", req, deadline=_DEADLINE, authorized=True)
    held = store.claim("watch-1", worker_id="old-worker", lease_seconds=2,
                       expected_version=0, **_SCOPE)
    assert held is not None
    new = module.ReportChangeJobRunner(
        SqliteJobStore(database, clock=lambda: _NOW + timedelta(seconds=3)), "new-worker",
    )

    def no_read(*args, **kwargs):
        pytest.fail("expired claim was replayed")

    monkeypatch.setattr(module, "check_report", no_read)
    result = new.run_once("watch-1", req, expected_version=held.version, authorized=True)
    assert result["job"]["status"] == "needs_decision" and result["job"]["attempts"] == 1
    assert result["observation"] is None and result["read_attempted"] is False


def test_short_deadline_refuses_to_start_the_read(flow, monkeypatch):
    module, _, _, runner, report = flow
    req = module.ReportChangeInput(report=report, **_SCOPE)
    runner.register("watch-1", req, deadline=_NOW + timedelta(seconds=1), authorized=True)

    def no_read(*args, **kwargs):
        pytest.fail("check read without its lease budget")

    monkeypatch.setattr(module, "check_report", no_read)
    result = runner.run_once("watch-1", req, expected_version=0, authorized=True)
    assert result["job"]["status"] == "needs_decision"
    assert result["observation"] is None and result["read_attempted"] is False
