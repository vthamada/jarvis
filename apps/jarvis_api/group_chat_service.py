"""Bounded group dispatch over the existing Core, model profile and memory.

Explicit human dispatch and directed handoff only, not a scheduler. The Core is
single-flight; recipients execute in order. Canonical records survive cancellation
or lost acknowledgements, and an interrupted host's runs are never replayed.
"""

from __future__ import annotations

import copy
import json
import re
import secrets
import time
import unicodedata
from dataclasses import dataclass, field
from functools import partial
from hashlib import sha256
from threading import Event, Thread
from uuid import uuid4

from apps.jarvis_api.analysis_service import _text
from apps.jarvis_api.contracts import ADAPTIVE_DIALOGUE_SCHEMA, LocalWebRejected

_GROUP = re.compile(r"group-[0-9a-f]{32}\Z", re.ASCII)
_AGENT = re.compile(r"agent-[0-9a-f]{32}\Z", re.ASCII)
_RUN = re.compile(r"group-run-[0-9a-f]{32}\Z", re.ASCII)
_MESSAGE = re.compile(r"chat-message-[0-9a-f]{32}\Z", re.ASCII)
_REQUEST_KEY = re.compile(r"[0-9a-f]{32}\Z", re.ASCII)
_MENTION = re.compile(r'(?<![\w@])@(?:"([^"\r\n]{1,80})"|([\w:-]+(?:\.[\w:-]+)*))')
_UNSET = object()
_ERRORS = {"group_chat_refused", "group_chat_unavailable", "group_chat_cancelled",
           "group_chat_report_gap",
           "group_chat_timed_out", "group_chat_budget_exhausted", "group_chat_invalid"}


def _refuse(code="group_chat_refused"):
    raise LocalWebRejected(code)


def _id(value, pattern):
    if type(value) is not str or pattern.fullmatch(value) is None:
        _refuse("group_chat_invalid")
    return value


def resolve_recipients(content, supplied, agents):
    """Names are convenience selectors, never grants or provider destinations."""
    try:
        _text(content, 4000)
    except LocalWebRejected:
        _refuse("group_chat_invalid")
    if (type(supplied) is not list or len(supplied) > 3
            or any(type(item) is not str or _AGENT.fullmatch(item) is None for item in supplied)
            or len(set(supplied)) != len(supplied)):
        _refuse("group_chat_invalid")
    by_id = {row["agent_id"]: row for row in agents}
    def key(value):
        return unicodedata.normalize("NFC", value).casefold()
    selected = []
    for match in _MENTION.finditer(content):
        name = match[1] or match[2]
        matches = ([by_id[name]] if name in by_id else
                   [row for row in agents if key(row["name"]) == key(name)])
        if len(matches) != 1:
            _refuse("group_chat_invalid")
        identifier = matches[0]["agent_id"]
        if identifier not in selected:
            selected.append(identifier)
    if selected and supplied and set(selected) != set(supplied):
        _refuse("group_chat_invalid")
    selected = selected or supplied
    if (not 1 <= len(selected) <= 3 or any(identifier not in by_id
                                         or by_id[identifier]["status"] != "active"
                                         for identifier in selected)):
        _refuse("group_chat_invalid")
    return selected


@dataclass
class _Run:
    identity: object
    row: dict
    agents: tuple
    peer_context: str
    deadline: float
    cache: dict
    review_kind: str | None = None
    author_evidence: bool = False
    cancelled: Event = field(default_factory=Event)
    selected_profiles: tuple = ()
    mixed: bool = False
    adaptive: bool = False
    required_reports: tuple = ()
    checkpoint: str | None = None
    spent: int = 0
    available: dict = field(default_factory=dict)


class GroupChatService:
    """Host composition. All public methods are called under AnalysisService lock."""

    def __init__(self, analysis, profiles):
        self.analysis, self.profiles = analysis, profiles
        self.coordinator = analysis._core.collaboration_for("operator://local-workspace",
                                                           authorized=True)
        self.host_id = "group-host-" + uuid4().hex
        self.resume_key = secrets.token_bytes(32)
        self.jobs = {}

    def _view_run(self, row, *, schema=True):
        status, error = row["status"], row["error_code"]
        if error is not None and (type(error) is not str or error not in _ERRORS):
            error = "group_chat_unavailable"
        if status == "running" and row.get("paused") is True:
            status = "paused"
        if status == "running" and (row["host_id"] != self.host_id
                                     or row["run_id"] not in self.jobs
                                     or self.jobs[row["run_id"]].row["status"] != "running"
                                     or self.analysis._active != row["run_id"]):
            status, error = "unknown", "group_chat_unavailable"
        return {**({"schema_version": "jarvis-group-run-v1"} if schema else {}),
                "run_id": row["run_id"], "status": status,
                "recipient_ids": list(row["recipient_ids"]),
                "parent_message_id": row["parent_message_id"], "error_code": error}

    def _metadata(self, group_id):
        snapshot = self.profiles.snapshot()
        group = next((row for row in snapshot["groups"] if row["group_id"] == group_id), None)
        if group is None:
            _refuse()
        agents = [row for row in snapshot["agents"] if row["agent_id"] in group["agent_ids"]]
        if len(agents) != len(group["agent_ids"]):
            _refuse()
        return group, agents

    def _frame(self, row, *, projection=None, reader=None):
        if row["speaker_agent_id"] is not None and row.get("run_id") is not None:
            if not projection:
                if reader is None:
                    from apps.jarvis_api.group_chat_projection import read_group_reply

                    reader = partial(read_group_reply, self.analysis.runtime_dir)
                projection = reader(
                    row["group_id"], row["speaker_agent_id"],
                    row["request_id"], run_id=row["run_id"],
                    required_reports=row.get("required_reports", ()),
                    report_gap=row.get("report_gap", False),
                )
            if projection["result"]["response_text"] != row["content"]:
                _refuse("group_chat_unavailable")
        # The store computes these hints from the persisted review edge.
        # Neither dialogue text nor a client-supplied author establishes it.
        actions = {}
        if projection is not None and row.get("parent_message_id") is not None:
            if row.get("handoff_closed") is True:
                actions["handoff_closed"] = True
            elif row.get("return_to_agent_id") is not None:
                actions["return_to_agent_id"] = _id(row["return_to_agent_id"], _AGENT)
        return {**actions, "message_id": row["message_id"],
                "speaker_agent_id": row["speaker_agent_id"],
                "content": None if projection is not None else row["content"],
                "created_at": row["created_at"],
                "request_id": row["request_id"],
                "parent_message_id": row.get("parent_message_id"), "projection": projection}

    @staticmethod
    def _bounded_page(page, sequences):
        # Drop whole oldest frames, retaining an explicit cursor. Never slice
        # user text, canonical answers, quotes or their validated projection.
        while len(json.dumps(page, ensure_ascii=True).encode("ascii")) > 1900000:
            if len(page["messages"]) <= 1:
                _refuse("group_chat_unavailable")
            page["messages"].pop(0)
            sequences.pop(0)
            page["next_cursor"] = sequences[0]
        return page

    def read(self, identity, group_id, *, before=None, include_interruptions=False):
        self.analysis._history(identity)
        _id(group_id, _GROUP)
        active = self.jobs.get(self.analysis._active)
        if self.analysis._active is not None:
            if active is None or active.row["group_id"] != group_id or before is not None:
                _refuse("analysis_busy")
            value = copy.deepcopy(active.cache)
            value["runs"] = [self._view_run(active.row, schema=False)]
            return value
        self.analysis._selection_idle()
        group, agents = self._metadata(group_id)
        rows = self.coordinator.chat_messages(group_id=group_id, before=before)
        recent = self.coordinator.chat_runs(group_id=group_id)
        runs = [self._view_run(row, schema=False) for row in reversed(recent)]
        from apps.jarvis_api.group_chat_projection import group_reply_page

        with group_reply_page(self.analysis.runtime_dir) as reader:
            messages = [self._frame(row, reader=reader) for row in rows["messages"]]
        page = {"schema_version": "jarvis-group-chat-v1", "group": group, "agents": agents,
                "messages": messages,
                "next_cursor": rows["next_cursor"],
                "runs": runs}
        if include_interruptions is True:
            interrupted = {raw["run_id"]: raw for raw, run in zip(reversed(recent), runs,
                                                                   strict=True)
                           if run["status"] in ("unknown", "paused")}
            for raw, message in zip(rows["messages"], page["messages"], strict=True):
                source = interrupted.get(raw.get("run_id"))
                if source is None or raw["speaker_agent_id"] is not None:
                    continue
                if (source["message_id"] != message["message_id"]
                        or source["parent_message_id"] != message["parent_message_id"]
                        or source["group_id"] != group_id):
                    _refuse("group_chat_unavailable")
                message["interrupted_run_id"] = source["run_id"]
        return self._bounded_page(page, [row["row_seq"] for row in rows["messages"]])

    def interruptions(self, identity, group_id, *, before=None):
        """Orphans and intentional pauses. No replay or provider access."""
        self.analysis._history(identity)
        _id(group_id, _GROUP)
        self.analysis._selection_idle()
        group, agents = self._metadata(group_id)
        rows = self.coordinator.chat_unfinished(group_id=group_id, before=before)
        runs, messages = [], []
        for raw, source in zip(rows["messages"], rows["runs"], strict=True):
            run = self._view_run(source, schema=False)
            if (run["status"] not in ("unknown", "paused") or raw["speaker_agent_id"] is not None
                    or raw["group_id"] != group_id or source["group_id"] != group_id
                    or raw["run_id"] != run["run_id"] or raw["message_id"] != source["message_id"]
                    or raw["parent_message_id"] != run["parent_message_id"]):
                _refuse("group_chat_unavailable")
            messages.append({**self._frame(raw), "interrupted_run_id": run["run_id"]})
            runs.append(run)
        # At most 20 human inputs of 4,000 characters; no answer projections.
        # This cursor belongs to admissions, not to the transcript.
        return {"schema_version": "jarvis-group-interruptions-v1", "group": group,
                "agents": agents, "messages": messages, "runs": runs,
                "next_cursor": rows["next_cursor"]}

    def resume_plan(self, identity, group_id, run_id):
        from apps.jarvis_api.group_chat_resume import preview

        return preview(self, identity, group_id, run_id)

    def resume(self, identity, group_id, run_id, **values):
        from apps.jarvis_api.group_chat_resume import confirm

        return confirm(self, identity, group_id, run_id, **values)

    def _peer(self, group_id, parent_message_id, *, before=None):
        from apps.jarvis_api.group_chat_projection import public_reply_text

        rows = (self.coordinator.chat_messages(group_id=group_id, before=before)["messages"]
                if parent_message_id is None else
                [self.coordinator.chat_get_message(group_id=group_id,
                                                   message_id=parent_message_id)])
        selected = []
        for row in reversed(rows[-6:]):
            value = self._frame(row)
            try:
                projection = value["projection"]
                content = value["content"] if projection is None else public_reply_text(
                    projection["result"],
                    adaptive=projection["schema_version"] == ADAPTIVE_DIALOGUE_SCHEMA,
                )
            except LocalWebRejected:
                if parent_message_id is not None:
                    raise
                continue
            entry = {"speaker_agent_id": value["speaker_agent_id"], "content": content}
            proposed = [entry, *selected]
            material = json.dumps(proposed, ensure_ascii=False, allow_nan=False)
            if len(material) <= 4000:
                selected = proposed
            elif parent_message_id is not None:
                _refuse()
        return json.dumps(selected, ensure_ascii=False) if selected else ""

    def _author_peer(self, group_id, parent_id, agent, profile):
        """Fresh projection only. Store admission still checks the one-use review edge."""
        from apps.jarvis_api.group_chat_projection import author_return_context
        from shared.group_chat import LOCAL_AGENT_REF

        if (not self.analysis.adaptive_groups_enabled
                or profile.interaction_scope != "dialogue_tools"):
            _refuse("group_author_evidence_unavailable")
        ref = agent["model_ref"]
        if ref == LOCAL_AGENT_REF:
            # No account binding exists for the fixed Qwen loopback. Accept only
            # the exact primary profile, independently fenced as an agent too.
            _, members = self._metadata(group_id)
            if ({member["model_ref"] for member in members} != {LOCAL_AGENT_REF}
                    or self.analysis._personal_destination() != LOCAL_AGENT_REF
                    or self.analysis._turn_profile(None) is not profile):
                _refuse("group_author_evidence_unavailable")
            self.analysis._agent_profile_fence(ref, profile)
        else:
            if self.analysis._agent_destination(ref) is None:
                _refuse("group_author_evidence_unavailable")
            self.analysis._require_agent_destination(agent)
        review = self.coordinator.chat_get_message(group_id=group_id, message_id=parent_id)
        source_id = review["parent_message_id"]
        if (not source_id or review["group_id"] != group_id
                or review["message_id"] != parent_id or not review["speaker_agent_id"]
                or review["speaker_agent_id"] == agent["agent_id"]):
            _refuse("group_author_evidence_unavailable")
        source = self.coordinator.chat_get_message(group_id=group_id, message_id=source_id)
        if (source["group_id"] != group_id or source["message_id"] != source_id
                or source["parent_message_id"] is not None
                or source["speaker_agent_id"] != agent["agent_id"]
                or not source.get("required_reports") or source.get("report_gap") is not False
                or source["required_reports"] != profile.resource_ids):
            _refuse("group_author_evidence_unavailable")
        return author_return_context(self._frame(source), self._frame(review),
                                     profile.resource_ids, profile.evidence_mode)

    def start(self, identity, group_id, *, content, recipient_ids, consent,
              parent_message_id, delegation_consent, review_key=None, return_review=False,
              send_key=None, coverage=_UNSET, staged=False, author_evidence_consent=_UNSET):
        self.analysis._history(identity)
        self.analysis._selection_idle()
        _id(group_id, _GROUP)
        all_reports = coverage is not _UNSET
        if type(staged) is not bool or staged and (
            not self.analysis.adaptive_groups_enabled or send_key is None
            or all_reports or parent_message_id is not None
            or type(recipient_ids) is not list or len(recipient_ids) not in (2, 3)
        ):
            _refuse("group_chat_invalid")
        if all_reports and (
            type(coverage) is not str or coverage != "all_authorized"
            or not self.analysis.adaptive_groups_enabled or send_key is None
            or parent_message_id is not None or type(recipient_ids) is not list
            or len(recipient_ids) != 1
        ):
            _refuse("group_chat_invalid")
        if consent is not True:
            _refuse("group_chat_invalid")
        if type(delegation_consent) is not bool:
            _refuse("group_chat_invalid")
        if parent_message_id is not None:
            _id(parent_message_id, _MESSAGE)
            if delegation_consent is not True:
                _refuse()
        elif delegation_consent:
            _refuse("group_chat_invalid")
        if type(return_review) is not bool or (
                return_review and (review_key is None or not recipient_ids)):
            _refuse("group_chat_invalid")
        review_kind = None
        author_evidence = author_evidence_consent is not _UNSET
        if author_evidence and (author_evidence_consent is not True or not return_review):
            _refuse("group_chat_invalid")
        if send_key is not None:
            _id(send_key, _REQUEST_KEY)
            if parent_message_id is not None or review_key is not None:
                _refuse("group_chat_invalid")
        if review_key is not None:
            _id(review_key, _REQUEST_KEY)
            if parent_message_id is None:
                _refuse("group_chat_invalid")
            review_kind = "return" if return_review else "review"
        _, profiles = self._metadata(group_id)
        targets = resolve_recipients(content, recipient_ids, profiles)
        if staged and targets != recipient_ids:
            # The first destination is the only one authorized this time.
            _refuse("group_chat_invalid")
        # A mention alone is ambiguous at a local/remote boundary. Require the
        # browser to confirm the exact recipients; names cannot redirect them.
        aliases = {agent["model_ref"] for agent in profiles}
        if aliases != {"default"} and not recipient_ids:
            _refuse("group_chat_invalid")
        mixed = len(aliases) > 1
        agents = tuple(self.profiles.resolve_agent(identifier) for identifier in targets)
        # Group session IDs are shared by all members, including paused agents.
        # A mixed room may forward only one explicitly delegated public answer.
        peer = self._peer(group_id, parent_message_id) if parent_message_id is not None else ""
        if send_key is not None:
            # Resolve mentions before comparing the original effective destinations.
            # The key identifies an attempt, never permission to start another one.
            digest = sha256(("jarvis-group-send-v1:" + send_key).encode("ascii")).hexdigest()
            identifier = "group-run-" + digest[:32]
            receipt = self.coordinator.chat_find_send(
                run_id=identifier, group_id=group_id, recipient_ids=targets, content=content,
                all_reports=all_reports, staged=staged,
            )
            if receipt is not None:
                return self._view_run(receipt)
        elif review_key is None:
            identifier = "group-run-" + uuid4().hex
        else:
            if len(targets) != 1 or not peer:
                _refuse("group_chat_invalid")
            # Unique inside the workspace, not a grant. A new random message ID
            # makes concurrent attempts conflict in the existing SQLite admission.
            domain = "jarvis-review-return-v1:" if return_review else "jarvis-review-v1:"
            if author_evidence:
                domain = "jarvis-review-return-evidence-v1:"
            digest = sha256((domain + review_key).encode("ascii")).hexdigest()
            identifier = "group-run-" + digest[:32]
            receipt = self.coordinator.chat_find_review(
                run_id=identifier, group_id=group_id, parent_message_id=parent_message_id,
                target=targets[0], content=content, review_kind=review_kind,
            )
            if receipt is not None:
                return self._view_run(receipt)
        # A duplicate keyed request needs only its receipt. For a fresh dispatch,
        # validate every destination before admitting any message or inference.
        # A new account or local model must not inherit the same alias's
        # history, including through a paused member of a single-engine room.
        destinations = {agent["model_ref"] for agent in agents}
        for member in profiles:
            if member["model_ref"] in destinations:
                self.analysis._require_agent_destination(member)
        if review_kind is not None or send_key is not None:
            # Under the service lock, this key has no receipt and admission has
            # not started. Never translate a generic failure into a safe resend.
            for ref in destinations:
                destination = self.analysis._destination_info(ref)
                if (destination["state"] == "exhausted" and type(destination["remaining"]) is int
                        and destination["remaining"] == 0):
                    _refuse("group_profile_unavailable")
        selected = tuple(
            self.analysis._agent_profile(agent["model_ref"]) if staged and index else
            self.analysis._agent_consent(consent, agent["model_ref"])
            for index, agent in enumerate(agents)
        )
        # A direct turn may use canonical USER recall, never a peer transcript
        # as tool instructions. One explicit return may include its own source.
        if author_evidence:
            peer = self._author_peer(group_id, parent_message_id, agents[0], selected[0])
        adaptive = (self.analysis.adaptive_groups_enabled and parent_message_id is None
                    and len(selected) == 1 and selected[0].interaction_scope == "dialogue_tools")
        required = ()
        if all_reports:
            if not adaptive or not selected[0].resource_ids:
                _refuse("group_chat_invalid")
            required = selected[0].resource_ids
        # Ambient group context is history too. Do not even build it without
        # permission. Delegating one selected reply is a separate grant above.
        if (not adaptive and parent_message_id is None and not mixed and selected
                and all(profile.group_history_enabled for profile in selected)):
            peer = self._peer(group_id, None)
        cancelled = self.analysis._new_cancellation(identity)
        message_id = "chat-message-" + uuid4().hex
        checkpoint, funds, available = None, None, {}
        if self.analysis.adaptive_groups_enabled and send_key is not None and len(agents) > 1:
            from apps.jarvis_api.group_chat_resume import allowances, plan_digest

            funds = allowances(selected)
            checkpoint = plan_digest(self, identifier, group_id, message_id, content, peer,
                                     agents, selected, mixed, funds, staged=staged)
            available = {a["model_ref"]: balance for a, balance in zip(agents, funds, strict=True)}
        row = self.coordinator.chat_start_run(
            run_id=identifier, host_id=self.host_id, group_id=group_id,
            message_id=message_id, content=content, recipient_ids=targets,
            parent_message_id=parent_message_id, delegation_authorized=delegation_consent,
            review_kind=review_kind, required_reports=required,
            checkpoint=checkpoint, allowances=funds, staged=staged,
        )
        # Read while Core is idle, so lost POST acknowledgements can be safely
        # reconciled by GET even while inference later owns the Core slots.
        cache = self.read(identity, group_id)
        if checkpoint:
            from apps.jarvis_api.group_chat_resume import batch_deadline

            deadline = batch_deadline(row)
        else:
            deadline = time.monotonic() + 110
        if staged:
            agents, selected = agents[:1], selected[:1]
        job = _Run(identity, row, agents, peer, deadline, cache,
                   cancelled=cancelled, adaptive=adaptive, required_reports=required,
                   review_kind=review_kind, selected_profiles=selected, mixed=mixed,
                   author_evidence=author_evidence,
                   checkpoint=checkpoint, available=available)
        return self._launch(job, content)

    def _launch(self, job, content):
        identifier = job.row["run_id"]
        # Bind a new or resumed worker to the current revocable session.
        self.analysis._identities[job.identity.session_ref] = job.identity
        self.jobs[identifier] = job
        if len(self.jobs) > 64:
            for old in list(self.jobs):
                if old != identifier and self.jobs[old].row["status"] != "running":
                    del self.jobs[old]
                    break
        self.analysis._active = identifier
        worker = Thread(target=self._execute, args=(job, content), daemon=True)
        self.analysis._worker = worker
        try:
            worker.start()
        except Exception:
            self.analysis._active = None
            job.row = self.coordinator.chat_finish_run(
                run_id=identifier, status="failed", host_id=self.host_id,
                error_code="group_chat_unavailable",
            )
        return self._view_run(job.row)

    def status(self, identity, run_id):
        self.analysis._history(identity)
        _id(run_id, _RUN)
        job = self.jobs.get(run_id)
        if job is not None:
            return self._view_run(job.row)
        if self.analysis._active is not None:
            _refuse("analysis_busy")
        return self._view_run(self.coordinator.chat_get_run(run_id=run_id))

    def cancel(self, identity, run_id):
        self.analysis._history(identity)
        _id(run_id, _RUN)
        job = self.jobs.get(run_id)
        if job is not None:
            if job.identity != identity:
                _refuse()
            job.cancelled.set()
            if job.checkpoint and job.row["status"] == "running":
                # The stop signal alone does not survive process loss. Whichever
                # transaction won (final publication or stop) owns the receipt.
                row = self.coordinator.chat_get_run(run_id=run_id)
                if row["status"] == "running" and (
                        row["host_id"] == self.host_id or row.get("paused") is True):
                    row = self.coordinator.chat_finish_run(
                        run_id=run_id, host_id=row["host_id"], status="cancelled",
                        error_code="group_chat_cancelled",
                    )
                job.row = row
            return self._view_run(job.row)
        self.analysis._selection_idle()
        row = self.coordinator.chat_get_run(run_id=run_id)
        if row["status"] == "running":
            row = self.coordinator.chat_finish_run(
                run_id=run_id, status="cancelled", host_id=row["host_id"],
                error_code="group_chat_cancelled",
            )
        return self._view_run(row)

    def revoke(self, identity=None):
        for job in self.jobs.values():
            if identity is None or job.identity == identity:
                job.cancelled.set()

    def _guard(self, job):
        self.analysis._bound(job.identity)
        if job.cancelled.is_set() or self.analysis._closed:
            _refuse("group_chat_cancelled")
        if time.monotonic() >= job.deadline:
            job.cancelled.set()
            _refuse("group_chat_timed_out")
        current = self.coordinator.chat_validate_run(run_id=job.row["run_id"])
        if job.author_evidence and (
            current["recipient_ids"] != [job.agents[0]["agent_id"]]
            or current["parent_message_id"] != job.row["parent_message_id"]
            or current["group_id"] != job.row["group_id"]
            or self._author_peer(current["group_id"], current["parent_message_id"],
                                 job.agents[0], job.selected_profiles[0]) != job.peer_context
        ):
            _refuse("group_chat_unavailable")
        if (current.get("required_reports", ()) != job.required_reports
                or current["host_id"] != self.host_id):
            _refuse("group_chat_unavailable")

    def _execute(self, job, query):
        from apps.jarvis_api.group_chat_execution import ApplicationBudget, execute_group_turn

        status, error = "completed", None
        try:
            budget = ApplicationBudget(maximum=1 if job.review_kind else 12)
            for agent, profile in zip(job.agents, job.selected_profiles, strict=True):
                with self.analysis._lock:
                    self._guard(job)
                    if job.checkpoint:
                        limit = min(12 - job.spent, job.available[agent["model_ref"]])
                        if limit < 1:
                            _refuse("group_chat_budget_exhausted")
                        budget = ApplicationBudget(maximum=limit)
                        self.coordinator.chat_begin_recipient(
                            run_id=job.row["run_id"], host_id=self.host_id,
                            agent_id=agent["agent_id"], plan_digest=job.checkpoint,
                        )
                        self._guard(job)
                result, response = execute_group_turn(
                    self.analysis._core, profile,
                    run_id=job.row["run_id"], group_id=job.row["group_id"], agent=agent,
                    query=query, peer_context=job.peer_context, cancellation=job.cancelled,
                    readback=partial(
                        self.analysis._readback, agent_model_ref=agent["model_ref"],
                        required_reports=job.required_reports if job.adaptive else None,
                    ),
                    adaptive=job.adaptive, required_reports=job.required_reports,
                    remaining_seconds=job.deadline - time.monotonic(), application_budget=budget,
                    review_only=job.review_kind is not None, mixed=job.mixed,
                    return_review=job.review_kind == "return",
                    author_evidence=job.author_evidence,
                    profile_fence=self.analysis._agent_profile_fence,
                )
                with self.analysis._lock:
                    self._guard(job)
                    self.analysis._agent_profile_fence(agent["model_ref"], profile)
                    gap = result.get("dialogue_tools_status") == "partial"
                    charges = {}
                    if job.checkpoint:
                        job.spent += budget.used
                        job.available[agent["model_ref"]] -= budget.used
                        charges = {"host_id": self.host_id, "used": job.spent}
                    self.coordinator.chat_publish_reply(
                        run_id=job.row["run_id"], agent_id=agent["agent_id"],
                        message_id="chat-message-" + uuid4().hex, response=response, partial=gap,
                        **charges,
                    )
                    if gap:
                        # This receipt is committed atomically with the only reply.
                        status, error = "failed", "group_chat_report_gap"
                        break
                    # Store-backed replay/final page remains authoritative. The
                    # in-flight cache is only a bounded read-only UI snapshot.
                    job.cache["runs"] = [self._view_run(job.row, schema=False)]
        except Exception as failure:
            code = failure.code if isinstance(failure, LocalWebRejected) else None
            error = code if code in _ERRORS else "group_chat_unavailable"
            # The batch deadline also sets the stop signal. Conversely the
            # Core can report cancellation before the host signal is set.
            if job.cancelled.is_set() and error != "group_chat_timed_out":
                error = "group_chat_cancelled"
            status = "cancelled" if error == "group_chat_cancelled" else "failed"
        finally:
            with self.analysis._lock:
                try:
                    if job.checkpoint and status == "completed":
                        # The terminal receipt is part of the last publication.
                        job.row = self.coordinator.chat_get_run(run_id=job.row["run_id"])
                    else:
                        job.row = self.coordinator.chat_finish_run(
                            run_id=job.row["run_id"], status=status, error_code=error,
                            host_id=self.host_id,
                        )
                except Exception:
                    job.row = {**job.row, "status": "failed",
                               "error_code": "group_chat_unavailable"}
                if job.row.get("staged"):
                    # A pause has no active worker. A different process can
                    # claim the next stage; read its durable status, never ours.
                    self.jobs.pop(job.row["run_id"], None)
                self.analysis._active = None
                if self.analysis._closed:
                    self.analysis._workspace.close()
