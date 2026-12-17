"""Operator restart via the real durable CLI; never recover by guessing a version."""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime

import pytest
from job_service import JobStoreError
from test_durable_task_resume import JOB, QUERY, SCOPE, _run_crash
from test_model_dialogue_core import DialoguePeer, configured

from apps.jarvis_console import durable_task_cli as cli


def _submit(tmp_path, query=QUERY):
    options = dict(runtime_dir=tmp_path / "owned", job_id=JOB, **SCOPE, authorized=True)
    cli.operate_task("submit", confirmed=True, **options, document={
        "schema_version": cli.INPUT_SCHEMA, "query": query,
    })
    return options


def test_status_metadata_is_readonly_scoped_and_uses_the_cli(tmp_path, monkeypatch, capsys):
    options = _submit(tmp_path)
    runtime = options["runtime_dir"]
    path = runtime / "jobs.db"
    before = path.read_bytes()
    monkeypatch.setattr(cli, "_isolated_core", lambda *_: pytest.fail("Core opened"))
    monkeypatch.setattr(cli.DurableCoreJobStore, "__init__", lambda *_: pytest.fail("DDL"))
    args = ["status", "--authorized", "--job-id", JOB, "--actor-ref", SCOPE["actor_ref"],
            "--session-ref", SCOPE["session_ref"], "--runtime-dir", str(runtime)]
    assert cli.main(args) == 0
    reply = capsys.readouterr().out
    assert not any(value in reply for value in (QUERY, str(runtime), *SCOPE.values()))
    result = json.loads(reply)
    assert result["job"]["version"] == 0 and result["checkpoint_phase"] == "prepared"
    assert result["recovery_action"] == "resume_explicit"
    assert result["core_invoked"] is result["action_authority"] is False
    assert result["canonical_final_verified"] is False and not result["content_included"]
    for change in ({"actor_ref": "other"}, {"session_ref": "other"}, {"job_id": "other"},
                   {"include_content": True}, {"expected_version": 0}, {"authorized": 1}):
        with pytest.raises(JobStoreError):
            cli.operate_task("status", **(options | change))
    assert path.read_bytes() == before
    path.rename(runtime / "jobs-offline.db")
    with pytest.raises(JobStoreError):
        cli.operate_task("status", **options)
    assert not any((runtime / name).exists() for name in ("jobs.db", "memory.db", "events.db"))


def test_status_checks_checkpoint_binding(tmp_path):
    options = _submit(tmp_path)
    with closing(sqlite3.connect(options["runtime_dir"] / "jobs.db")) as db, db:
        db.execute("UPDATE durable_core_tasks SET input_text='unexpected'")
    with pytest.raises(JobStoreError):
        cli.operate_task("status", **options)


def test_reconcile_only_cannot_start_a_prepared_task(tmp_path, monkeypatch):
    options = _submit(tmp_path)
    root = options["runtime_dir"]
    store = cli.DurableCoreJobStore(root / "jobs.db")
    core = cli._isolated_core(root)
    monkeypatch.setattr(core, "handle_input", lambda *_: pytest.fail("unrequested dispatch"))
    runner = cli.DurableCoreJobRunner(store, core, "owner")
    with pytest.raises(JobStoreError, match="dispatch_not_started"):
        runner.resume(JOB, **SCOPE, expected_version=0, authorized=True, reconcile_only=True)
    monkeypatch.setattr(cli, "_isolated_core", lambda *_: pytest.fail("Core opened"))
    with pytest.raises(JobStoreError, match="dispatch_not_started"):
        cli.operate_task("reconcile", expected_version=0, **options)
    assert store.get(JOB, **SCOPE).attempts == 0


def test_native_resume_rejects_dialogue_before_reserving(tmp_path):
    options = _submit(tmp_path, "Olá JARVIS, como está nossa conversa hoje?")
    root = options["runtime_dir"]
    store = cli.DurableCoreJobStore(root / "jobs.db")
    peer = DialoguePeer()
    runner = cli.DurableCoreJobRunner(store, configured(root, peer), "owner")
    with pytest.raises(JobStoreError, match="durable_native_only"):
        runner.resume(JOB, **SCOPE, expected_version=0, authorized=True)
    assert not peer.calls and store.get(JOB, **SCOPE).attempts == 0


@pytest.mark.parametrize("control", ["pause", "cancel"])
def test_status_stale_after_stop_cannot_restart(tmp_path, control):
    options = _submit(tmp_path)
    before = cli.operate_task("status", **options)
    cli.operate_task(control, expected_version=0, **options)
    with pytest.raises(JobStoreError, match="version_conflict"):
        cli.operate_task("resume", expected_version=before["job"]["version"], **options)
    stopped = cli.operate_task("status", **options)
    assert stopped["recovery_action"] == "stopped" and stopped["job"]["attempts"] == 0


def test_live_claim_never_prompts_redispatch(tmp_path, monkeypatch):
    options = _submit(tmp_path)
    store = cli.DurableCoreJobStore(options["runtime_dir"] / "jobs.db")
    claim = store.claim_task(JOB, **SCOPE, expected_version=0, worker_id="active")
    monkeypatch.setattr(cli, "_isolated_core", lambda *_: pytest.fail("Core opened"))
    assert cli.operate_task("status", **options)["recovery_action"] == "wait_active"
    store.start_dispatch(claim)
    assert cli.operate_task("status", **options)["recovery_action"] == "wait_active"
    result = cli.operate_task("reconcile", expected_version=claim.version, **options)
    assert result["evidence_mode"] == "active_claim"


@pytest.mark.parametrize("stage", ["before_dispatch", "after_dispatch", "after_core_commit"])
def test_restart_when_last_ack_lost_never_repeats_dispatch(tmp_path, stage):
    options = _submit(tmp_path)
    root = options["runtime_dir"]
    _run_crash(root, [datetime.now(UTC)], stage)
    status = cli.operate_task("status", **options)
    version = status["job"]["version"]
    assert version == 1 and status["job"]["attempts"] == 1
    assert status["recovery_action"] == (
        "resume_explicit" if stage == "before_dispatch" else "reconcile_only"
    )
    with pytest.raises(JobStoreError, match="version_conflict"):
        cli.operate_task("resume", expected_version=0, **options)
    operation = "resume" if stage == "before_dispatch" else "reconcile"
    recovered = cli.operate_task(operation, expected_version=version, **options)
    assert recovered["core_invoked"] is (stage == "before_dispatch")
    accepted = stage != "after_dispatch"
    assert recovered["result_accepted"] is accepted
    after = cli.operate_task("status", **options)
    assert after["recovery_action"] == ("verify_recorded" if accepted else "reconcile_only")
    again = cli.operate_task("reconcile", expected_version=after["job"]["version"], **options)
    assert not again["core_invoked"] and again["job"] == recovered["job"]
    assert again["result_accepted"] is accepted
    assert again["job"]["attempts"] == 1
    assert again["checkpoint_phase"] == ("completed" if accepted else "uncertain")
    task = cli.DurableCoreJobStore(root / "jobs.db").load_task(JOB, **SCOPE)
    core = cli._isolated_core(root)
    assert len(core.memory_service.repository.fetch_recent_turns(task.core_session_id, 6)) == int(
        accepted
    )
