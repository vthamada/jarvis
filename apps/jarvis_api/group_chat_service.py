"""Bounded group dispatch over the existing Core, model profile and memory.

Explicit human dispatch and directed handoff only, not a scheduler. The Core is
single-flight; recipients execute in order. Canonical records survive cancellation
or lost acknowledgements, and an interrupted host's runs are never replayed.
"""

from __future__ import annotations

import copy
import json
import re
import time
import unicodedata
from dataclasses import dataclass, field
from threading import Event, Thread
from uuid import uuid4

from apps.jarvis_api.analysis_service import _text
from apps.jarvis_api.contracts import DIALOGUE_SCHEMA, DIALOGUE_TOOLS_SCHEMA, LocalWebRejected

_GROUP = re.compile(r"group-[0-9a-f]{32}\Z", re.ASCII)
_AGENT = re.compile(r"agent-[0-9a-f]{32}\Z", re.ASCII)
_RUN = re.compile(r"group-run-[0-9a-f]{32}\Z", re.ASCII)
_MESSAGE = re.compile(r"chat-message-[0-9a-f]{32}\Z", re.ASCII)
_MENTION = re.compile(r'(?<![\w@])@(?:"([^"\r\n]{1,80})"|([\w:-]+(?:\.[\w:-]+)*))')
_ERRORS = {"group_chat_refused", "group_chat_unavailable", "group_chat_cancelled",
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
    cancelled: Event = field(default_factory=Event)


class GroupChatService:
    """Host composition. All public methods are called under AnalysisService lock."""

    def __init__(self, analysis, profiles):
        self.analysis, self.profiles = analysis, profiles
        self.coordinator = analysis._core.collaboration_for("operator://local-workspace",
                                                           authorized=True)
        self.host_id = "group-host-" + uuid4().hex
        self.jobs = {}

    def _view_run(self, row, *, schema=True):
        status, error = row["status"], row["error_code"]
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

    @staticmethod
    def _projection(row, result):
        schema = DIALOGUE_TOOLS_SCHEMA if "dialogue_tools_status" in result else DIALOGUE_SCHEMA
        return {"request_ref": row["request_id"], "schema_version": schema, "result": result}

    def _frame(self, row, *, projection=None):
        if row["speaker_agent_id"] is not None and row.get("run_id") is not None:
            from apps.jarvis_api.group_chat_projection import read_group_reply

            projection = projection or read_group_reply(
                self.analysis.runtime_dir, row["group_id"], row["speaker_agent_id"],
                row["request_id"], run_id=row["run_id"],
            )
            if projection["result"]["response_text"] != row["content"]:
                _refuse("group_chat_unavailable")
        return {"message_id": row["message_id"], "speaker_agent_id": row["speaker_agent_id"],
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

    def read(self, identity, group_id, *, before=None):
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
        page = {"schema_version": "jarvis-group-chat-v1", "group": group, "agents": agents,
                "messages": [self._frame(row) for row in rows["messages"]],
                "next_cursor": rows["next_cursor"],
                "runs": [self._view_run(row, schema=False) for row in
                         reversed(self.coordinator.chat_runs(group_id=group_id))]}
        return self._bounded_page(page, [row["row_seq"] for row in rows["messages"]])

    def _peer(self, group_id, parent_message_id):
        from apps.jarvis_api.group_chat_projection import public_reply_text

        rows = (self.coordinator.chat_messages(group_id=group_id)["messages"]
                if parent_message_id is None else
                [self.coordinator.chat_get_message(group_id=group_id,
                                                   message_id=parent_message_id)])
        selected = []
        for row in reversed(rows[-6:]):
            value = self._frame(row)
            try:
                content = (public_reply_text(value["projection"]["result"])
                           if value["projection"] is not None else value["content"])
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

    def start(self, identity, group_id, *, content, recipient_ids, consent,
              parent_message_id, delegation_consent):
        self.analysis._history(identity)
        self.analysis._selection_idle()
        _id(group_id, _GROUP)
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
        self.analysis._conversation_consent(consent, scope="dialogue")
        _, profiles = self._metadata(group_id)
        targets = resolve_recipients(content, recipient_ids, profiles)
        agents = tuple(self.profiles.resolve_agent(identifier) for identifier in targets)
        peer = self._peer(group_id, parent_message_id)
        identifier = "group-run-" + uuid4().hex
        row = self.coordinator.chat_start_run(
            run_id=identifier, host_id=self.host_id, group_id=group_id,
            message_id="chat-message-" + uuid4().hex, content=content, recipient_ids=targets,
            parent_message_id=parent_message_id, delegation_authorized=delegation_consent,
        )
        # Group-only sessions must participate in the same revoke/expiry fence
        # as a private ticket; pairing/metadata reads alone do not register it.
        self.analysis._identities[identity.session_ref] = identity
        # Read while Core is idle, so lost POST acknowledgements can be safely
        # reconciled by GET even while inference later owns the Core slots.
        cache = self.read(identity, group_id)
        job = _Run(identity, row, agents, peer, time.monotonic() + 110, cache)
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
            job.row = self.coordinator.chat_finish_run(run_id=identifier, status="failed",
                                                       error_code="group_chat_unavailable")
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
            return self._view_run(job.row)
        self.analysis._selection_idle()
        row = self.coordinator.chat_get_run(run_id=run_id)
        if row["status"] == "running":
            row = self.coordinator.chat_finish_run(run_id=run_id, status="cancelled")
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
        self.coordinator.chat_validate_run(run_id=job.row["run_id"])

    def _execute(self, job, query):
        from apps.jarvis_api.group_chat_execution import ApplicationBudget, execute_group_turn

        status, error = "completed", None
        try:
            budget = ApplicationBudget(maximum=12)
            for agent in job.agents:
                with self.analysis._lock:
                    self._guard(job)
                result, response = execute_group_turn(
                    self.analysis._core, self.analysis._conversation_profile,
                    run_id=job.row["run_id"], group_id=job.row["group_id"], agent=agent,
                    query=query, peer_context=job.peer_context, cancellation=job.cancelled,
                    readback=self.analysis._readback,
                    remaining_seconds=job.deadline - time.monotonic(), application_budget=budget,
                )
                with self.analysis._lock:
                    self._guard(job)
                    self.coordinator.chat_publish_reply(
                        run_id=job.row["run_id"], agent_id=agent["agent_id"],
                        message_id="chat-message-" + uuid4().hex, response=response,
                    )
                    # Store-backed replay/final page remains authoritative. The
                    # in-flight cache is only a bounded read-only UI snapshot.
                    job.cache["runs"] = [self._view_run(job.row, schema=False)]
        except Exception as failure:
            code = failure.code if isinstance(failure, LocalWebRejected) else None
            error = code if code in _ERRORS else "group_chat_unavailable"
            status = "cancelled" if job.cancelled.is_set() else "failed"
        finally:
            with self.analysis._lock:
                try:
                    job.row = self.coordinator.chat_finish_run(
                        run_id=job.row["run_id"], status=status, error_code=error,
                    )
                except Exception:
                    job.row = {**job.row, "status": "failed",
                               "error_code": "group_chat_unavailable"}
                self.analysis._active = None
                if self.analysis._closed:
                    self.analysis._workspace.close()
