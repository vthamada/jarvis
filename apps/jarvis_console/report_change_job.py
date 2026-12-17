# ruff: noqa: E402
"""One explicitly authorized check of a selected report, using the job ledger.

No watcher loop, automatic resume, scheduler, notification or Core dispatch.
The ledger stores metadata and an input binding, not report paths, contents or
observation receipts. A later check requires new opt-in and a new job ID.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from apps.jarvis_console.bootstrap import ensure_src_paths
from apps.jarvis_console.report_change_check import _DIGEST, check_report

ensure_src_paths()

from job_service import JobSnapshot, JobSpec, JobStoreError, SqliteJobStore
from job_service.store import REPORT_CHANGE_TASK, _ref, _version
from operational_service.adapters.local_report_reader import LocalReportReader

_RESPONSIBILITY = "report-change-check"


@dataclass(frozen=True)
class ReportChangeInput:
    """A caller-selected path and baseline digest; neither constitutes approval."""

    report: Path
    actor_ref: str
    session_ref: str
    previous_sha256: str | None = None

    def __post_init__(self) -> None:
        _ref(self.actor_ref)
        _ref(self.session_ref)
        if self.previous_sha256 is not None and (
            type(self.previous_sha256) is not str or not _DIGEST.fullmatch(self.previous_sha256)
        ):
            raise JobStoreError("invalid_report_change_input")
        # The adapter constructor only validates the lexical path; it does not read.
        LocalReportReader({"selected": self.report})

    @property
    def step_ref(self) -> str:
        encoded = json.dumps(
            [str(self.report), self.previous_sha256], ensure_ascii=True, separators=(",", ":"),
        ).encode("ascii")
        return "report-" + sha256(encoded).hexdigest()

    @property
    def scope(self) -> dict[str, str]:
        return {"actor_ref": self.actor_ref, "session_ref": self.session_ref}


def _require_input(request: ReportChangeInput, authorized: bool) -> None:
    if authorized is not True:
        raise JobStoreError("report_change_opt_in_required")
    if type(request) is not ReportChangeInput:
        raise JobStoreError("invalid_report_change_input")


class ReportChangeJobRunner:
    """Local composition only, for an explicitly supplied base SQLite ledger."""

    def __init__(self, store: SqliteJobStore, worker_id: str) -> None:
        # The durable Core ledger has additional dispatch/journal semantics.
        if type(store) is not SqliteJobStore:
            raise JobStoreError("invalid_report_change_store")
        _ref(worker_id)
        self.store, self.worker_id = store, worker_id

    def register(
        self, job_id: str, request: ReportChangeInput, *, deadline: datetime,
        authorized: bool = False,
    ) -> JobSnapshot:
        _require_input(request, authorized)
        return self.store.register(JobSpec(
            job_id, request.actor_ref, request.session_ref, _RESPONSIBILITY,
            request.step_ref, REPORT_CHANGE_TASK, deadline, 1,
        ))

    def _get_bound(self, job_id: str, request: ReportChangeInput) -> JobSnapshot:
        before = self.store.get(job_id, **request.scope)
        if before.spec.task_ref != REPORT_CHANGE_TASK or before.spec.approved_step_ref != (
            request.step_ref
        ):
            raise JobStoreError("report_change_binding_refused")
        return before

    def pause(
        self, job_id: str, request: ReportChangeInput, *, expected_version: int,
        authorized: bool = False,
    ) -> JobSnapshot:
        _require_input(request, authorized)
        self._get_bound(job_id, request)
        return self.store.pause(job_id, expected_version=expected_version, **request.scope)

    def run_once(
        self, job_id: str, request: ReportChangeInput, *, expected_version: int,
        authorized: bool = False,
    ) -> dict:
        _require_input(request, authorized)
        _version(expected_version)
        before = self._get_bound(job_id, request)
        report = {"schema_version": "jarvis-report-change-job-v1", "job": before.telemetry(),
                  "observation": None, "read_attempted": False, "authority": "none",
                  "automatic_execution": False, "notification_sent": False}
        # Repeat delivery of a terminal request is status-only. Active work
        # still uses the ledger's expected-version check before acquiring a lease.
        if before.status not in {"registered", "running"}:
            return report
        try:
            claim = self.store.claim(job_id, worker_id=self.worker_id, lease_seconds=30,
                                     expected_version=expected_version, **request.scope)
        except JobStoreError as error:
            if str(error) != "version_conflict" or before.version != expected_version:
                raise
            # A matching request lost the race to the one-shot attempt. An
            # already stale request or an unclaimed pause must still fail CAS.
            current = self._get_bound(job_id, request)
            if (current.spec != before.spec or current.version <= before.version
                    or current.status == "registered" or current.attempts != 1):
                raise
            report["job"] = current.telemetry()
            return report
        if claim is None:
            report["job"] = self.store.get(job_id, **request.scope).telemetry()
            return report
        try:
            self.store.validate_claim(claim)
            # Preserve the one-shot reader's cooperative five-second budget.
            if claim.lease_until.timestamp() - self.store._now() < 5:
                raise JobStoreError("report_change_lease_too_short")
            report["read_attempted"] = True
            observation = check_report(
                request.report, authorized=True, previous_sha256=request.previous_sha256,
            )
            final = self.store.finish(claim, "succeeded")
            report["observation"] = observation
        except (ValueError, OSError, KeyboardInterrupt):
            # A cancel, pause or expiry can invalidate the read before finish.
            # Do not emit the observation or replay a work item on uncertainty.
            current = self.store.get(job_id, **request.scope)
            if current.status == "running" and current.version == claim.version:
                try:
                    self.store.pause(job_id, expected_version=current.version, **request.scope)
                except JobStoreError:
                    pass
            final = self.store.get(job_id, **request.scope)
        report["job"] = final.telemetry()
        return report
