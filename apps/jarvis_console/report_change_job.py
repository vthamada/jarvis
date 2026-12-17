# ruff: noqa: E402
"""One explicitly authorized check of a selected report, using the job ledger.

No watcher loop, automatic resume, scheduler, notification or Core dispatch.
The ledger stores metadata and an input binding, not report paths or contents.
An opt-in receipt keeps only the observed digest and status. A later read
still requires new authorization and a new job ID.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from apps.jarvis_console.bootstrap import ensure_src_paths
from apps.jarvis_console.report_change_check import _DIGEST, _observation, check_report

ensure_src_paths()

from job_service import JobSnapshot, JobSpec, JobStoreError, SqliteJobStore
from job_service.store import REPORT_CHANGE_TASK, _ref, _version
from operational_service.adapters.local_report_reader import LocalReportReader

_RESPONSIBILITY = "report-change-check"


def _step_ref(report: Path, previous: str | None, source_id: str | None) -> str:
    # Preserve legacy bindings byte-for-byte. Two identical observations
    # from distinct jobs must not be interchangeable on a follow-up.
    parts = [str(report), previous]
    if source_id is not None:
        parts.append(source_id)
    encoded = json.dumps(parts, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    return "report-" + sha256(encoded).hexdigest()


@dataclass(frozen=True)
class _ReceiptOrigin:
    """Inputs needed to reconstruct the immediate predecessor's binding."""

    job_id: str
    previous_sha256: str | None
    source_id: str | None


@dataclass(frozen=True)
class ReportChangeInput:
    """A caller-selected path and baseline digest; neither constitutes approval."""

    report: Path
    actor_ref: str
    session_ref: str
    previous_sha256: str | None = None
    _origin: _ReceiptOrigin | None = field(default=None, repr=False, kw_only=True)

    def __post_init__(self) -> None:
        _ref(self.actor_ref)
        _ref(self.session_ref)
        if self.previous_sha256 is not None and (
            type(self.previous_sha256) is not str or not _DIGEST.fullmatch(self.previous_sha256)
        ):
            raise JobStoreError("invalid_report_change_input")
        if self._origin is not None:
            if type(self._origin) is not _ReceiptOrigin or self.previous_sha256 is None:
                raise JobStoreError("invalid_report_change_input")
            _ref(self._origin.job_id)
        # The adapter constructor only validates the lexical path; it does not read.
        LocalReportReader({"selected": self.report})

    @property
    def step_ref(self) -> str:
        return _step_ref(self.report, self.previous_sha256, self.baseline_job_id)

    @property
    def baseline_job_id(self) -> str | None:
        return self._origin.job_id if self._origin is not None else None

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

    def __init__(
        self, store: SqliteJobStore, worker_id: str, *, persist_observation: bool = False,
    ) -> None:
        # The durable Core ledger has additional dispatch/journal semantics.
        if type(store) is not SqliteJobStore:
            raise JobStoreError("invalid_report_change_store")
        if type(persist_observation) is not bool:
            raise JobStoreError("invalid_report_change_receipt_mode")
        _ref(worker_id)
        self.store, self.worker_id = store, worker_id
        self._persist_observation = persist_observation

    def _verified_digest(self, source: _ReceiptOrigin, request: ReportChangeInput) -> str:
        if not self._persist_observation:
            raise JobStoreError("report_change_receipt_required")
        saved = self.store.read_report_change_observation(
            source.job_id, **request.scope,
            approved_step_ref=_step_ref(request.report, source.previous_sha256, source.source_id),
        )
        if saved is None:
            raise JobStoreError("report_change_receipt_required")
        status, digest = saved
        expected = ("baseline" if source.previous_sha256 is None else
                    "unchanged" if source.previous_sha256 == digest else "changed")
        if status != expected:
            raise JobStoreError("invalid_report_change_observation")
        return digest

    def followup_input(
        self, source_job_id: str, source: ReportChangeInput, *, authorized: bool = False,
    ) -> ReportChangeInput:
        """Build a fresh input from one verified receipt without touching the report."""
        _require_input(source, authorized)
        origin = _ReceiptOrigin(source_job_id, source.previous_sha256, source.baseline_job_id)
        digest = self._verified_digest(origin, source)
        return replace(source, previous_sha256=digest, _origin=origin)

    def _verify_origin(self, job_id: str, request: ReportChangeInput) -> None:
        origin = request._origin
        if origin is not None and (
            origin.job_id == job_id or self._verified_digest(origin, request)
            != request.previous_sha256
        ):
            raise JobStoreError("report_change_binding_refused")

    def register(
        self, job_id: str, request: ReportChangeInput, *, deadline: datetime,
        authorized: bool = False,
    ) -> JobSnapshot:
        _require_input(request, authorized)
        self._verify_origin(job_id, request)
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

    def _result(self, report: dict, state: JobSnapshot, request: ReportChangeInput) -> dict:
        report["job"] = state.telemetry()
        if (
            self._persist_observation
            and state.status == "succeeded"
            and report["observation"] is None
        ):
            saved = self.store.read_report_change_observation(
                state.spec.job_id, approved_step_ref=request.step_ref, **request.scope,
            )
            if saved is not None:
                report["observation"] = _observation(*saved)
        return report

    def run_once(
        self, job_id: str, request: ReportChangeInput, *, expected_version: int,
        authorized: bool = False,
    ) -> dict:
        _require_input(request, authorized)
        _version(expected_version)
        before = self._get_bound(job_id, request)
        self._verify_origin(job_id, request)
        report = {"schema_version": "jarvis-report-change-job-v1", "job": before.telemetry(),
                  "observation": None, "read_attempted": False, "authority": "none",
                  "automatic_execution": False, "notification_sent": False}
        # Repeat delivery never reads the source. An opted-in worker may read
        # a receipt already committed with success under the same binding.
        if before.status not in {"registered", "running"}:
            return self._result(report, before, request)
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
            return self._result(report, current, request)
        if claim is None:
            return self._result(report, self._get_bound(job_id, request), request)
        try:
            self.store.validate_claim(claim)
            # Preserve the one-shot reader's cooperative five-second budget.
            if claim.lease_until.timestamp() - self.store._now() < 5:
                raise JobStoreError("report_change_lease_too_short")
            report["read_attempted"] = True
            observation = check_report(
                request.report, authorized=True, previous_sha256=request.previous_sha256,
            )
            if self._persist_observation:
                final = self.store.finish_report_change(
                    claim, status=observation["status"],
                    observed_sha256=observation["observed_sha256"],
                )
            else:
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
        return self._result(report, final, request)
