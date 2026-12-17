"""Owner-scoped collaboration state in the existing canonical SQLite database.

The host supplies its native repository connection factory. Profiles are data,
not executors or grants. Every mutation and its content-free activity event
commit together. A claim is single-use: interrupted running work is not retried.
Only the native Core may supply a completed response and its canonical request.
This repository checks storage invariants; it does not authenticate that host.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import uuid4

from shared.group_chat import CHAT_MODEL_REFS

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z", re.ASCII)
_REPORT_GAP = "group_chat_report_gap"
_PLAN_DIGEST = re.compile(r"[0-9a-f]{64}", re.ASCII)
_PAUSE_HOST = "group-pause-"


class CollaborationRefused(ValueError):
    """A fixed refusal that does not disclose another owner's records."""

    def __init__(self) -> None:
        super().__init__("collaboration_refused")


def _validate_allowances(allowances, recipients):
    if (type(allowances) is not list or len(allowances) != len(recipients)
            or any(type(value) is not int or not 1 <= value <= 2**31 for value in allowances)):
        raise CollaborationRefused()


def _validate_reports(reports, recipients, parent_message_id):
    if (type(reports) is not tuple or len(reports) > 3
            or any(type(item) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", item)
                   for item in reports)
            or len(set(reports)) != len(reports)
            or reports and (len(recipients) != 1 or parent_message_id is not None)):
        raise CollaborationRefused()


def _identifier(value: object) -> str:
    if type(value) is not str or not _ID.fullmatch(value):
        raise CollaborationRefused()
    return value


def _owner(value: object) -> str:
    if (type(value) is not str or not 1 <= len(value) <= 160
            or any(not 33 <= ord(char) <= 126 for char in value)):
        raise CollaborationRefused()
    return value


def _text(value: object, maximum: int, *, empty: bool = False) -> str:
    if (type(value) is not str or len(value) > maximum
            or (not empty and not value.strip())
            or any((ord(char) < 32 and char not in "\n\r\t")
                   or 127 <= ord(char) <= 159 for char in value)):
        raise CollaborationRefused()
    try:
        value.encode("utf-8", errors="strict")
    except UnicodeError:
        raise CollaborationRefused() from None
    return value


def _request_id(value: object) -> str:
    if (type(value) is not str or not 1 <= len(value) <= 160
            or any(not 33 <= ord(char) <= 126 for char in value)):
        raise CollaborationRefused()
    return value


def _chat_cursor(before):
    if before is None:
        return None
    if (type(before) is not str
            or re.fullmatch(r"[1-9][0-9]{0,19}", before, flags=re.ASCII) is None
            or int(before) > 2**63 - 1):
        raise CollaborationRefused()
    return int(before)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


class CollaborationRepository:
    """SQLite-only additive slice; no separate memory store or model process."""

    def __init__(self, connection_factory: Callable[[], sqlite3.Connection]) -> None:
        if not callable(connection_factory):
            raise CollaborationRefused()
        self._connection_factory = connection_factory
        with self._connection() as connection:
            connection.executescript(_SCHEMA)
            # This additive slice may already have been initialized by an older
            # process from the same round. A missing monotonic revision is not
            # inferred from wall-clock timestamps or silently reset on startup.
            connection.execute("BEGIN IMMEDIATE")
            for table in ("collaboration_agents", "collaboration_grants"):
                columns = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
                if "revision" not in columns:
                    connection.execute(
                        f"ALTER TABLE {table} ADD COLUMN revision INTEGER NOT NULL DEFAULT 0",
                    )

    @contextmanager
    def _connection(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        connection = self._connection_factory()
        if not isinstance(connection, sqlite3.Connection):
            raise CollaborationRefused()
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                if write:
                    connection.execute("BEGIN IMMEDIATE")
                yield connection
        except sqlite3.Error:
            raise CollaborationRefused() from None
        finally:
            connection.close()

    @staticmethod
    def _one(connection, table, owner_ref, column, value):
        # table and column are private literals, never values supplied by callers.
        row = connection.execute(
            f"SELECT * FROM {table} WHERE owner_ref = ? AND {column} = ?",
            (owner_ref, value),
        ).fetchone()
        if row is None:
            raise CollaborationRefused()
        return dict(row)

    @staticmethod
    def _event(connection, owner_ref, event_type, *, group_id=None, **details):
        connection.execute(
            "INSERT INTO collaboration_events(owner_ref,group_id,event_type,details,created_at) "
            "VALUES(?,?,?,?,?)",
            (owner_ref, group_id, event_type, json.dumps(details, sort_keys=True), _now()),
        )

    def _agent(self, connection, owner_ref, agent_id, *, active=False):
        agent = self._one(connection, "collaboration_agents", owner_ref, "agent_id", agent_id)
        if active and agent["status"] != "active":
            raise CollaborationRefused()
        return agent

    def _group(self, connection, owner_ref, group_id):
        group = self._one(connection, "collaboration_groups", owner_ref, "group_id", group_id)
        group["agent_ids"] = json.loads(group["agent_ids"])
        return group

    @staticmethod
    def _task_view(task, *, include_claim=False):
        result = dict(task)
        if not include_claim:
            result.pop("claim_token", None)
        return result

    def _task(self, connection, owner_ref, task_id):
        return self._one(connection, "collaboration_tasks", owner_ref, "task_id", task_id)

    def _edge(self, connection, owner_ref, group_id, source, target):
        if source == target:
            raise CollaborationRefused()
        group = self._group(connection, owner_ref, group_id)
        if source not in group["agent_ids"] or target not in group["agent_ids"]:
            raise CollaborationRefused()
        source_agent = self._agent(connection, owner_ref, source, active=True)
        target_agent = self._agent(connection, owner_ref, target, active=True)
        grant = connection.execute(
            "SELECT allowed,revision FROM collaboration_grants "
            "WHERE owner_ref=? AND from_agent_id=? AND to_agent_id=?",
            (owner_ref, source, target),
        ).fetchone()
        if grant is None or grant["allowed"] != 1:
            raise CollaborationRefused()
        return {
            "from_agent_id": source, "to_agent_id": target,
            "from_revision": source_agent["revision"],
            "to_revision": target_agent["revision"], "grant_revision": grant["revision"],
        }

    def _chain(self, connection, owner_ref, task):
        """Revalidate the live authority chain, not a remembered grant snapshot."""
        seen = set()
        revisions = []
        current = task
        while current is not None:
            if current["task_id"] in seen or len(seen) >= 3:
                raise CollaborationRefused()
            seen.add(current["task_id"])
            if current["status"] == "cancelled" or current["group_id"] != task["group_id"]:
                raise CollaborationRefused()
            edge = self._edge(connection, owner_ref, current["group_id"],
                              current["from_agent_id"], current["to_agent_id"])
            revisions.append({"task_id": current["task_id"], **edge})
            parent = current["parent_task_id"]
            current = self._task(connection, owner_ref, parent) if parent else None
        # The same active/allowed booleans can occur after pause/resume or
        # revoke/regrant. A claim is valid only for the exact authority epoch.
        material = json.dumps({"owner_ref": owner_ref, "group_id": task["group_id"],
                               "chain": revisions}, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(material.encode("ascii")).hexdigest()[:48]

    def create_agent(self, *, owner_ref, agent_id, name, role, model_ref="default"):
        owner_ref, agent_id = _owner(owner_ref), _identifier(agent_id)
        name, role = _text(name, 80), _text(role, 2000)
        model_ref = _request_id(model_ref)
        with self._connection(write=True) as connection:
            row = connection.execute(
                "SELECT * FROM collaboration_agents WHERE owner_ref=? AND agent_id=?",
                (owner_ref, agent_id),
            ).fetchone()
            if row:
                if (row["name"], row["role"], row["model_ref"]) != (name, role, model_ref):
                    raise CollaborationRefused()
                return dict(row)
            stamp = _now()
            connection.execute(
                "INSERT INTO collaboration_agents "
                "(owner_ref,agent_id,name,role,model_ref,status,created_at,updated_at) "
                "VALUES(?,?,?,?,?,'active',?,?)",
                (owner_ref, agent_id, name, role, model_ref, stamp, stamp),
            )
            self._event(connection, owner_ref, "collaboration.agent_created", agent_id=agent_id)
            return self._agent(connection, owner_ref, agent_id)

    def list_agents(self, *, owner_ref):
        owner_ref = _owner(owner_ref)
        with self._connection() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT * FROM collaboration_agents WHERE owner_ref=? ORDER BY rowid",
                (owner_ref,),
            )]

    def set_agent_status(self, *, owner_ref, agent_id, status):
        owner_ref, agent_id = _owner(owner_ref), _identifier(agent_id)
        if type(status) is not str or status not in {"active", "paused"}:
            raise CollaborationRefused()
        with self._connection(write=True) as connection:
            row = self._agent(connection, owner_ref, agent_id)
            if row["status"] == status:
                return row
            connection.execute(
                "UPDATE collaboration_agents SET status=?,revision=revision+1,updated_at=? "
                "WHERE owner_ref=? AND agent_id=?", (status, _now(), owner_ref, agent_id),
            )
            self._event(connection, owner_ref, "collaboration.agent_status_changed",
                        agent_id=agent_id, status=status)
            return self._agent(connection, owner_ref, agent_id)

    def create_group(self, *, owner_ref, group_id, title, agent_ids):
        owner_ref, group_id = _owner(owner_ref), _identifier(group_id)
        title = _text(title, 120)
        if type(agent_ids) is not tuple or not 2 <= len(agent_ids) <= 8:
            raise CollaborationRefused()
        for agent_id in agent_ids:
            _identifier(agent_id)
        if len(set(agent_ids)) != len(agent_ids):
            raise CollaborationRefused()
        encoded = json.dumps(agent_ids, separators=(",", ":"))
        with self._connection(write=True) as connection:
            row = connection.execute(
                "SELECT * FROM collaboration_groups WHERE owner_ref=? AND group_id=?",
                (owner_ref, group_id),
            ).fetchone()
            if row:
                if row["title"] != title or row["agent_ids"] != encoded:
                    raise CollaborationRefused()
                return self._group(connection, owner_ref, group_id)
            for agent_id in agent_ids:
                self._agent(connection, owner_ref, agent_id, active=True)
            connection.execute(
                "INSERT INTO collaboration_groups(owner_ref,group_id,title,agent_ids,created_at) "
                "VALUES(?,?,?,?,?)", (owner_ref, group_id, title, encoded, _now()),
            )
            self._event(connection, owner_ref, "collaboration.group_created", group_id=group_id,
                        agent_ids=list(agent_ids))
            return self._group(connection, owner_ref, group_id)

    def list_groups(self, *, owner_ref):
        owner_ref = _owner(owner_ref)
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT group_id FROM collaboration_groups WHERE owner_ref=? ORDER BY rowid",
                (owner_ref,),
            )
            return [self._group(connection, owner_ref, row["group_id"]) for row in rows]

    def get_group(self, *, owner_ref, group_id):
        owner_ref, group_id = _owner(owner_ref), _identifier(group_id)
        with self._connection() as connection:
            return self._group(connection, owner_ref, group_id)

    def messages(self, *, owner_ref, group_id):
        owner_ref, group_id = _owner(owner_ref), _identifier(group_id)
        with self._connection() as connection:
            self._group(connection, owner_ref, group_id)
            return [dict(row) for row in connection.execute(
                "SELECT * FROM collaboration_messages "
                "WHERE owner_ref=? AND group_id=? ORDER BY rowid",
                (owner_ref, group_id),
            )]

    def post_user_message(self, *, owner_ref, group_id, message_id, content):
        owner_ref, group_id = _owner(owner_ref), _identifier(group_id)
        message_id, content = _identifier(message_id), _text(content, 4000)
        if message_id.startswith("reply-"):
            raise CollaborationRefused()
        with self._connection(write=True) as connection:
            self._group(connection, owner_ref, group_id)
            existing = connection.execute(
                "SELECT * FROM collaboration_messages WHERE owner_ref=? AND message_id=?",
                (owner_ref, message_id),
            ).fetchone()
            if existing:
                if (existing["group_id"] != group_id or existing["content"] != content
                        or existing["speaker_agent_id"] is not None):
                    raise CollaborationRefused()
                return dict(existing)
            connection.execute(
                "INSERT INTO collaboration_messages "
                "(owner_ref,message_id,group_id,content,created_at) VALUES(?,?,?,?,?)",
                (owner_ref, message_id, group_id, content, _now()),
            )
            self._event(connection, owner_ref, "collaboration.message_posted", group_id=group_id,
                        message_id=message_id, speaker_agent_id=None)
            return self._one(connection, "collaboration_messages", owner_ref,
                             "message_id", message_id)

    def set_delegation_grant(self, *, owner_ref, from_agent_id, to_agent_id, allowed):
        owner_ref = _owner(owner_ref)
        source, target = _identifier(from_agent_id), _identifier(to_agent_id)
        if type(allowed) is not bool or source == target:
            raise CollaborationRefused()
        with self._connection(write=True) as connection:
            self._agent(connection, owner_ref, source)
            self._agent(connection, owner_ref, target)
            row = connection.execute(
                "SELECT * FROM collaboration_grants "
                "WHERE owner_ref=? AND from_agent_id=? AND to_agent_id=?",
                (owner_ref, source, target),
            ).fetchone()
            if row is None or bool(row["allowed"]) is not allowed:
                connection.execute(
                    "INSERT INTO collaboration_grants "
                    "(owner_ref,from_agent_id,to_agent_id,allowed,updated_at) VALUES(?,?,?,?,?) "
                    "ON CONFLICT(owner_ref,from_agent_id,to_agent_id) "
                    "DO UPDATE SET allowed=excluded.allowed,revision=revision+1,"
                    "updated_at=excluded.updated_at",
                    (owner_ref, source, target, int(allowed), _now()),
                )
                self._event(connection, owner_ref, "collaboration.delegation_grant_changed",
                            from_agent_id=source, to_agent_id=target, allowed=allowed)
            result = dict(connection.execute(
                "SELECT * FROM collaboration_grants "
                "WHERE owner_ref=? AND from_agent_id=? AND to_agent_id=?",
                (owner_ref, source, target),
            ).fetchone())
            result["allowed"] = bool(result["allowed"])
            return result

    def delegate(self, *, owner_ref, task_id, group_id, from_agent_id, to_agent_id, task,
                 constraints="", expecting="", parent_task_id=None):
        owner_ref, task_id = _owner(owner_ref), _identifier(task_id)
        group_id = _identifier(group_id)
        source, target = _identifier(from_agent_id), _identifier(to_agent_id)
        task, constraints = _text(task, 2000), _text(constraints, 1000, empty=True)
        expecting = _text(expecting, 1000, empty=True)
        if parent_task_id is not None:
            _identifier(parent_task_id)
        fields = {"group_id": group_id, "from_agent_id": source, "to_agent_id": target,
                  "task": task, "constraints": constraints, "expecting": expecting,
                  "parent_task_id": parent_task_id}
        with self._connection(write=True) as connection:
            return self._delegate(connection, owner_ref, task_id, fields)

    def handoff_task(self, *, owner_ref, task_id, parent_task_id, to_agent_id, task,
                     constraints="", expecting=""):
        """Queue a directed successor, inferring its group and sender from a finished parent.

        The Core must independently verify the parent's native receipt before
        offering this work and again before using it as quoted context. This
        store binds references, not a new copy of the parent's answer or grants.
        """
        owner_ref, task_id = _owner(owner_ref), _identifier(task_id)
        parent_task_id, target = _identifier(parent_task_id), _identifier(to_agent_id)
        task, constraints = _text(task, 2000), _text(constraints, 1000, empty=True)
        expecting = _text(expecting, 1000, empty=True)
        with self._connection(write=True) as connection:
            parent = self._task(connection, owner_ref, parent_task_id)
            if parent["status"] != "completed":
                raise CollaborationRefused()
            _text(parent["response_text"], 16000)
            _request_id(parent["response_request_id"])
            _identifier(parent["message_id"])
            reply = self._one(connection, "collaboration_messages", owner_ref,
                              "message_id", parent["message_id"])
            if (reply["group_id"] != parent["group_id"]
                    or reply["task_id"] != parent_task_id
                    or reply["speaker_agent_id"] != parent["to_agent_id"]
                    or reply["request_id"] != parent["response_request_id"]
                    or reply["content"] != parent["response_text"]):
                raise CollaborationRefused()
            fields = {
                "group_id": parent["group_id"], "from_agent_id": parent["to_agent_id"],
                "to_agent_id": target, "task": task, "constraints": constraints,
                "expecting": expecting, "parent_task_id": parent_task_id,
            }
            return self._delegate(connection, owner_ref, task_id, fields)

    def _delegate(self, connection, owner_ref, task_id, fields):
        """A transaction-owned insertion shared by the legacy and completed-parent seams."""
        group_id, source, target = (
            fields["group_id"], fields["from_agent_id"], fields["to_agent_id"],
        )
        task, constraints, expecting = fields["task"], fields["constraints"], fields["expecting"]
        parent_task_id = fields["parent_task_id"]
        existing = connection.execute(
            "SELECT * FROM collaboration_tasks WHERE owner_ref=? AND task_id=?",
            (owner_ref, task_id),
        ).fetchone()
        if existing:
            if any(existing[key] != value for key, value in fields.items()):
                raise CollaborationRefused()
            return self._task_view(existing)
        self._edge(connection, owner_ref, group_id, source, target)
        depth, root_task_id = 1, task_id
        if parent_task_id:
            parent = self._task(connection, owner_ref, parent_task_id)
            self._chain(connection, owner_ref, parent)
            if parent["group_id"] != group_id or parent["to_agent_id"] != source:
                raise CollaborationRefused()
            depth, root_task_id = parent["depth"] + 1, parent["root_task_id"]
            current = parent
            while current:
                if target in (current["from_agent_id"], current["to_agent_id"]):
                    raise CollaborationRefused()
                previous = current["parent_task_id"]
                current = self._task(connection, owner_ref, previous) if previous else None
            siblings = connection.execute(
                "SELECT COUNT(*) FROM collaboration_tasks "
                "WHERE owner_ref=? AND parent_task_id=?",
                (owner_ref, parent_task_id),
            ).fetchone()[0]
            total = connection.execute(
                "SELECT COUNT(*) FROM collaboration_tasks WHERE owner_ref=? AND root_task_id=?",
                (owner_ref, root_task_id),
            ).fetchone()[0]
            if siblings >= 3 or total >= 12:
                raise CollaborationRefused()
        if depth > 3:
            raise CollaborationRefused()
        stamp = _now()
        connection.execute(
            "INSERT INTO collaboration_tasks "
            "(owner_ref,task_id,group_id,from_agent_id,to_agent_id,task,constraints,expecting,"
            "parent_task_id,root_task_id,depth,status,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,'queued',?,?)",
            (owner_ref, task_id, group_id, source, target, task, constraints, expecting,
             parent_task_id, root_task_id, depth, stamp, stamp),
        )
        self._event(connection, owner_ref, "collaboration.task_queued", group_id=group_id,
                    task_id=task_id, from_agent_id=source, to_agent_id=target, depth=depth)
        return self._task_view(self._task(connection, owner_ref, task_id))

    def get_task(self, *, owner_ref, task_id):
        owner_ref, task_id = _owner(owner_ref), _identifier(task_id)
        with self._connection() as connection:
            return self._task_view(self._task(connection, owner_ref, task_id))

    def tasks(self, *, owner_ref, group_id):
        owner_ref, group_id = _owner(owner_ref), _identifier(group_id)
        with self._connection() as connection:
            self._group(connection, owner_ref, group_id)
            return [self._task_view(row) for row in connection.execute(
                "SELECT * FROM collaboration_tasks WHERE owner_ref=? AND group_id=? ORDER BY rowid",
                (owner_ref, group_id),
            )]

    def claim(self, *, owner_ref, task_id):
        owner_ref, task_id = _owner(owner_ref), _identifier(task_id)
        with self._connection(write=True) as connection:
            task = self._task(connection, owner_ref, task_id)
            if task["status"] != "queued":
                raise CollaborationRefused()
            fingerprint = self._chain(connection, owner_ref, task)
            token = uuid4().hex + ":" + fingerprint
            connection.execute(
                "UPDATE collaboration_tasks SET status='running',claim_token=?,updated_at=? "
                "WHERE owner_ref=? AND task_id=?", (token, _now(), owner_ref, task_id),
            )
            self._event(connection, owner_ref, "collaboration.task_claimed",
                        group_id=task["group_id"], task_id=task_id,
                        to_agent_id=task["to_agent_id"])
            return self._task_view(self._task(connection, owner_ref, task_id), include_claim=True)

    def complete(self, *, owner_ref, task_id, claim_token, response_text, response_request_id):
        owner_ref, task_id = _owner(owner_ref), _identifier(task_id)
        claim_token = _identifier(claim_token)
        response_text = _text(response_text, 16000)
        response_request_id = _request_id(response_request_id)
        with self._connection(write=True) as connection:
            task = self._task(connection, owner_ref, task_id)
            if (not task["claim_token"]
                    or not hmac.compare_digest(task["claim_token"], claim_token)):
                raise CollaborationRefused()
            if task["status"] == "completed":
                if (task["response_text"], task["response_request_id"]) != (
                    response_text, response_request_id,
                ):
                    raise CollaborationRefused()
                return self._task_view(task)
            if task["status"] != "running":
                raise CollaborationRefused()
            fingerprint = self._chain(connection, owner_ref, task)
            if not hmac.compare_digest(claim_token.rsplit(":", 1)[-1], fingerprint):
                raise CollaborationRefused()
            message_id = "reply-" + hashlib.sha256(
                (owner_ref + "\0" + task_id).encode("ascii"),
            ).hexdigest()[:48]
            stamp = _now()
            connection.execute(
                "INSERT INTO collaboration_messages "
                "(owner_ref,message_id,group_id,speaker_agent_id,content,task_id,request_id,"
                "created_at) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (owner_ref, message_id, task["group_id"], task["to_agent_id"], response_text,
                 task_id, response_request_id, stamp),
            )
            connection.execute(
                "UPDATE collaboration_tasks SET status='completed',response_text=?,"
                "response_request_id=?,message_id=?,updated_at=? WHERE owner_ref=? AND task_id=?",
                (response_text, response_request_id, message_id, stamp, owner_ref, task_id),
            )
            self._event(connection, owner_ref, "collaboration.task_completed",
                        group_id=task["group_id"], task_id=task_id, message_id=message_id,
                        to_agent_id=task["to_agent_id"], request_id=response_request_id)
            return self._task_view(self._task(connection, owner_ref, task_id))

    def cancel(self, *, owner_ref, task_id):
        owner_ref, task_id = _owner(owner_ref), _identifier(task_id)
        with self._connection(write=True) as connection:
            task = self._task(connection, owner_ref, task_id)
            if task["status"] == "completed":
                raise CollaborationRefused()
            if task["status"] == "cancelled":
                return self._task_view(task)
            # A cancelled ancestor cannot leave runnable descendants behind.
            rows = [dict(row) for row in connection.execute(
                "SELECT * FROM collaboration_tasks WHERE owner_ref=? AND root_task_id=?",
                (owner_ref, task["root_task_id"]),
            )]
            cancelled = {task_id}
            for _ in range(3):
                cancelled.update(row["task_id"] for row in rows
                                 if row["parent_task_id"] in cancelled)
            for row in rows:
                if row["task_id"] in cancelled and row["status"] in {"queued", "running"}:
                    connection.execute(
                        "UPDATE collaboration_tasks SET status='cancelled',updated_at=? "
                        "WHERE owner_ref=? AND task_id=?", (_now(), owner_ref, row["task_id"]),
                    )
                    self._event(connection, owner_ref, "collaboration.task_cancelled",
                                group_id=row["group_id"], task_id=row["task_id"])
            return self._task_view(self._task(connection, owner_ref, task_id))

    def _chat_run(self, connection, owner_ref, run_id):
        record = connection.execute(
            "SELECT r.*,c.required_reports,s.run_id AS staged_run FROM collaboration_chat_runs r "
            "LEFT JOIN collaboration_chat_reports c ON c.owner_ref=r.owner_ref "
            "AND c.run_id=r.run_id LEFT JOIN collaboration_chat_stages s "
            "ON s.owner_ref=r.owner_ref AND s.run_id=r.run_id "
            "WHERE r.owner_ref=? AND r.run_id=?", (owner_ref, run_id),
        ).fetchone()
        if record is None:
            raise CollaborationRefused()
        row = dict(record)
        encoded = row.pop("required_reports")
        staged = row.pop("staged_run") is not None
        try:
            row["recipient_ids"] = json.loads(row["recipient_ids"])
            row["recipient_revisions"] = json.loads(row["recipient_revisions"])
            recipients, revisions = row["recipient_ids"], row["recipient_revisions"]
            if (type(recipients) is not list or not 1 <= len(recipients) <= 3
                    or type(revisions) is not dict):
                raise CollaborationRefused()
            for agent_id in [*recipients, *revisions]:
                _identifier(agent_id)
            if (len(set(recipients)) != len(recipients)
                    or not set(recipients) <= set(revisions)
                    or any(type(value) is not int or not 0 <= value <= 2**63 - 1
                           for value in revisions.values())
                    or (row["parent_message_id"] is None
                        and (row["depth"] != 0 or set(recipients) != set(revisions)))
                    or (row["parent_message_id"] is not None
                        and (not 1 <= row["depth"] <= 3 or len(recipients) != 1
                             or len(revisions) != 2))):
                raise CollaborationRefused()
            if staged:
                if len(recipients) < 2 or row["parent_message_id"] is not None:
                    raise CollaborationRefused()
                row["staged"] = True
                row["paused"] = (row["status"] == "running"
                                 and _identifier(row["host_id"]).startswith(_PAUSE_HOST))
            if encoded is not None:
                reports = json.loads(encoded)
                if type(reports) is not list or not reports:
                    raise CollaborationRefused()
                row["required_reports"] = tuple(reports)
                _validate_reports(row["required_reports"], recipients, row["parent_message_id"])
            if row["error_code"] == _REPORT_GAP and (
                    row["status"] != "failed" or encoded is None or not connection.execute(
                        "SELECT 1 FROM collaboration_chat_replies WHERE owner_ref=? "
                        "AND run_id=? AND agent_id=? AND parent_message_id IS NULL",
                        (owner_ref, run_id, recipients[0]),
                    ).fetchone()):
                raise CollaborationRefused()
        except (TypeError, ValueError):
            raise CollaborationRefused() from None
        return row

    def _chat_message(self, connection, owner_ref, group_id, message_id):
        self._group(connection, owner_ref, group_id)
        row = connection.execute(
            "SELECT m.*,m.rowid AS row_seq,COALESCE(r.run_id,p.run_id) AS run_id,"
            "COALESCE(r.parent_message_id,p.parent_message_id) AS parent_message_id,"
            "p.agent_id AS linked_agent_id "
            "FROM collaboration_messages m LEFT JOIN collaboration_chat_runs r "
            "ON r.owner_ref=m.owner_ref AND r.message_id=m.message_id "
            "LEFT JOIN collaboration_chat_replies p "
            "ON p.owner_ref=m.owner_ref AND p.message_id=m.message_id "
            "WHERE m.owner_ref=? AND m.group_id=? AND m.message_id=?",
            (owner_ref, group_id, message_id),
        ).fetchone()
        if row is None:
            raise CollaborationRefused()
        result = dict(row)
        result["row_seq"] = str(result["row_seq"])
        linked_agent = result.pop("linked_agent_id")
        if result["run_id"] is not None:
            run = self._chat_run(connection, owner_ref, result["run_id"])
            if (run["group_id"] != group_id
                    or run["parent_message_id"] != result["parent_message_id"]
                    or result["task_id"] is not None):
                raise CollaborationRefused()
            if linked_agent is None:
                if result["speaker_agent_id"] is not None or result["request_id"] is not None:
                    raise CollaborationRefused()
            else:
                from shared.group_chat import group_request_id

                if (result["speaker_agent_id"] != linked_agent
                        or result["request_id"] != group_request_id(run["run_id"], linked_agent)):
                    raise CollaborationRefused()
                if run.get("required_reports"):
                    result["required_reports"] = run["required_reports"]
                    result["report_gap"] = run["error_code"] == _REPORT_GAP
        return result

    @staticmethod
    def _chat_review_kind(connection, owner_ref, run_id):
        row = connection.execute(
            "SELECT kind FROM collaboration_chat_reviews WHERE owner_ref=? AND run_id=?",
            (owner_ref, run_id),
        ).fetchone()
        return row["kind"] if row else None

    def _chat_handoff(self, connection, owner_ref, message):
        """An advisory hint on read; checked again under BEGIN IMMEDIATE at admission."""
        reviewer = message["speaker_agent_id"]
        if reviewer is None or message["run_id"] is None:
            return {}
        kind = self._chat_review_kind(connection, owner_ref, message["run_id"])
        if kind == "return":
            return {"handoff_closed": True}
        if kind != "review":
            return {}
        review = self._chat_run(connection, owner_ref, message["run_id"])
        if (review["status"] != "completed" or review["depth"] != 1
                or review["recipient_ids"] != [reviewer]
                or connection.execute(
                    "SELECT 1 FROM collaboration_chat_reviews WHERE owner_ref=? AND return_of=?",
                    (owner_ref, message["message_id"]),
                ).fetchone()):
            return {}
        group_id = message["group_id"]
        root = self._chat_message(connection, owner_ref, group_id, review["parent_message_id"])
        author = root["speaker_agent_id"]
        if author is None or root["run_id"] is None or author == reviewer:
            return {}
        original = self._chat_run(connection, owner_ref, root["run_id"])
        if (original["status"] != "completed" or original["depth"] != 0
                or author not in original["recipient_ids"]
                or review["recipient_revisions"].get(author)
                != original["recipient_revisions"][author]):
            return {}
        group = self._group(connection, owner_ref, group_id)
        for agent_id in (author, reviewer):
            profile = self._agent(connection, owner_ref, agent_id)
            if (agent_id not in group["agent_ids"] or profile["status"] != "active"
                    or profile["model_ref"] not in CHAT_MODEL_REFS
                    or profile["revision"] != review["recipient_revisions"].get(agent_id)):
                return {}
        return {"return_to_agent_id": author}

    def _validate_handoff(self, connection, owner_ref, parent, target, kind):
        handoff = self._chat_handoff(connection, owner_ref, parent)
        if (handoff.get("handoff_closed")
                or (kind == "return" and target != handoff.get("return_to_agent_id"))):
            raise CollaborationRefused()

    def _chat_live(self, connection, owner_ref, run):
        group = self._group(connection, owner_ref, run["group_id"])
        if run["status"] != "running":
            raise CollaborationRefused()
        if run["parent_message_id"] is not None:
            parent = self._chat_message(connection, owner_ref, run["group_id"],
                                        run["parent_message_id"])
            if (parent["speaker_agent_id"] is None
                    or set(run["recipient_revisions"]) != set(run["recipient_ids"]) | {
                        parent["speaker_agent_id"]}):
                raise CollaborationRefused()
        for agent_id, revision in run["recipient_revisions"].items():
            agent = self._agent(connection, owner_ref, agent_id, active=True)
            if (agent_id not in group["agent_ids"] or agent["model_ref"] not in CHAT_MODEL_REFS
                    or type(revision) is not int or not 0 <= revision <= 2**63 - 1
                    or agent["revision"] != revision):
                raise CollaborationRefused()

    def _chat_checkpoint(self, connection, owner_ref, run):
        """Only a published prefix may be resumed. A final NULL usage means in doubt."""
        key = (owner_ref, run["run_id"])
        plan = connection.execute(
            "SELECT plan_digest,allowances FROM collaboration_chat_checkpoints "
            "WHERE owner_ref=? AND run_id=?", key,
        ).fetchone()
        if plan is None:
            if run.get("staged"):
                raise CollaborationRefused()
            return None
        digest, recipients = plan["plan_digest"], run["recipient_ids"]
        if (type(digest) is not str or not _PLAN_DIGEST.fullmatch(digest)
                or run["parent_message_id"] is not None or len(recipients) < 2):
            raise CollaborationRefused()
        try:
            allowances = json.loads(plan["allowances"])
        except (TypeError, ValueError):
            raise CollaborationRefused() from None
        _validate_allowances(allowances, recipients)
        attempts = connection.execute(
            "SELECT agent_id,host_id,used FROM collaboration_chat_attempts "
            "WHERE owner_ref=? AND run_id=? ORDER BY rowid LIMIT 4", key,
        ).fetchall()
        started = [item["agent_id"] for item in attempts]
        replies = {item["agent_id"]: item["message_id"] for item in connection.execute(
            "SELECT agent_id,message_id FROM collaboration_chat_replies "
            "WHERE owner_ref=? AND run_id=? ORDER BY rowid LIMIT 4", key,
        )}
        if (started != recipients[:len(started)] or list(replies) != started[:len(replies)]
                or len(started) - len(replies) not in (0, 1)
                or run.get("paused") and (not replies or len(started) != len(replies))
                or (run["status"] == "completed") != (len(replies) == len(recipients))):
            raise CollaborationRefused()
        used, charges = 0, []
        for attempt in attempts:
            agent, total = attempt["agent_id"], attempt["used"]
            if agent not in replies:
                if total is not None or attempt["host_id"] != run["host_id"]:
                    raise CollaborationRefused()
                continue
            reply = self._chat_message(connection, owner_ref, run["group_id"], replies[agent])
            if (reply["run_id"] != run["run_id"] or reply["speaker_agent_id"] != agent
                    or type(total) is not int or not used < total <= 12
                    or total - used > allowances[len(charges)]):
                raise CollaborationRefused()
            charges.append(total - used)
            used = total
        # Missing rows are not proof that dispatch never began. Cross-check
        # the separately written, bounded audit trail before offering more work.
        events = connection.execute(
            "SELECT event_type,details FROM collaboration_events "
            "WHERE owner_ref=? AND group_id=? AND event_type IN "
            "('collaboration.chat_recipient_started','collaboration.chat_reply_published') "
            "AND instr(details,?)>0 ORDER BY event_id LIMIT 7",
            (owner_ref, run["group_id"], run["run_id"]),
        )
        expected = []
        for attempt in attempts:
            agent = attempt["agent_id"]
            expected.append(("collaboration.chat_recipient_started", agent,
                             attempt["host_id"], None, None))
            if agent in replies:
                expected.append(("collaboration.chat_reply_published", agent,
                                 None, replies[agent], attempt["used"]))
        recorded = []
        for entry in events:
            try:
                details = json.loads(entry["details"])
            except (TypeError, ValueError):
                raise CollaborationRefused() from None
            if (type(details) is not dict or details.get("run_id") != run["run_id"]
                    or "used" in details and type(details["used"]) is not int):
                raise CollaborationRefused()
            recorded.append((entry["event_type"], details.get("agent_id"), details.get("host_id"),
                             details.get("message_id"), details.get("used")))
        if recorded != expected:
            raise CollaborationRefused()
        return {"plan_digest": digest, "started_ids": started, "reply_ids": replies,
                "used": used, "allowances": allowances, "charges": charges}

    def chat_checkpoint(self, *, owner_ref, run_id):
        owner_ref, run_id = _owner(owner_ref), _identifier(run_id)
        with self._connection() as connection:
            connection.execute("BEGIN")
            run = self._chat_run(connection, owner_ref, run_id)
            return self._chat_checkpoint(connection, owner_ref, run)

    def _chat_next(self, connection, owner_ref, run_id, host_id, plan_digest):
        run = self._chat_run(connection, owner_ref, run_id)
        self._chat_live(connection, owner_ref, run)
        state = self._chat_checkpoint(connection, owner_ref, run)
        if (state is None or _identifier(host_id) != run["host_id"]
                or type(plan_digest) is not str or state["plan_digest"] != plan_digest
                or state["started_ids"] != list(state["reply_ids"])
                or len(state["started_ids"]) == len(run["recipient_ids"]) or state["used"] >= 12):
            raise CollaborationRefused()
        return run, state

    def chat_begin_recipient(self, *, owner_ref, run_id, host_id, agent_id, plan_digest):
        owner_ref, run_id = _owner(owner_ref), _identifier(run_id)
        with self._connection(write=True) as connection:
            run, state = self._chat_next(connection, owner_ref, run_id, host_id, plan_digest)
            if (run.get("paused")
                    or _identifier(agent_id) != run["recipient_ids"][len(state["started_ids"])]):
                raise CollaborationRefused()
            connection.execute(
                "INSERT INTO collaboration_chat_attempts "
                "(owner_ref,run_id,agent_id,host_id) VALUES(?,?,?,?)",
                (owner_ref, run_id, agent_id, host_id),
            )
            self._event(connection, owner_ref, "collaboration.chat_recipient_started",
                        group_id=run["group_id"], run_id=run_id, agent_id=agent_id,
                        host_id=host_id)
            state["started_ids"].append(agent_id)
            return state

    def chat_takeover(self, *, owner_ref, run_id, host_id, previous_host, plan_digest,
                      expected_replies, used):
        owner_ref, run_id = _owner(owner_ref), _identifier(run_id)
        if (_identifier(host_id) == _identifier(previous_host)
                or type(expected_replies) is not dict or type(used) is not int):
            raise CollaborationRefused()
        with self._connection(write=True) as connection:
            run, state = self._chat_next(connection, owner_ref, run_id, previous_host, plan_digest)
            if (state["reply_ids"] != expected_replies or state["used"] != used
                    or run.get("staged") and host_id.startswith(_PAUSE_HOST)):
                raise CollaborationRefused()
            claimed = connection.execute(
                "UPDATE collaboration_chat_runs SET host_id=?,updated_at=? "
                "WHERE owner_ref=? AND run_id=? AND host_id=? AND status='running' "
                "AND rowid=(SELECT MAX(rowid) FROM collaboration_chat_runs "
                "WHERE owner_ref=? AND group_id=?)",
                (host_id, _now(), owner_ref, run_id, previous_host, owner_ref, run["group_id"]),
            )
            if claimed.rowcount != 1:
                raise CollaborationRefused()
            self._event(connection, owner_ref, "collaboration.chat_run_resumed",
                        group_id=run["group_id"], run_id=run_id, host_id=host_id,
                        previous_host=previous_host, published=len(expected_replies), used=used)
            return self._chat_run(connection, owner_ref, run_id)

    def chat_start_run(self, *, owner_ref, run_id, host_id, group_id, message_id, content,
                       recipient_ids, parent_message_id=None, delegation_authorized=False,
                       review_kind=None, required_reports=(), checkpoint=None, allowances=None,
                       staged=False):
        """Atomically admit a human-directed delivery; no durable grant is created."""
        from shared.group_chat import group_identity_values, group_request_id

        owner_ref, run_id = _owner(owner_ref), _identifier(run_id)
        host_id, group_id = _identifier(host_id), _identifier(group_id)
        message_id, content = _identifier(message_id), _text(content, 4000)
        if (type(recipient_ids) not in {tuple, list} or not 1 <= len(recipient_ids) <= 3
                or type(delegation_authorized) is not bool or message_id.startswith("reply-")):
            raise CollaborationRefused()
        recipients = [_identifier(value) for value in recipient_ids]
        if len(set(recipients)) != len(recipients):
            raise CollaborationRefused()
        try:
            for target in recipients:
                group_identity_values(group_id, target)
                group_request_id(run_id, target)
        except (TypeError, ValueError):
            raise CollaborationRefused() from None
        _validate_reports(required_reports, recipients, parent_message_id)
        if (type(staged) is not bool
                or staged and (checkpoint is None or host_id.startswith(_PAUSE_HOST))):
            raise CollaborationRefused()
        if checkpoint is not None and (
                type(checkpoint) is not str or not _PLAN_DIGEST.fullmatch(checkpoint)
                or parent_message_id is not None or len(recipients) < 2):
            raise CollaborationRefused()
        if checkpoint is not None:
            _validate_allowances(allowances, recipients)
            allowances = allowances.copy()
        elif allowances is not None:
            raise CollaborationRefused()
        if review_kind is not None and (
                type(review_kind) is not str or review_kind not in ("review", "return")
                or parent_message_id is None):
            raise CollaborationRefused()
        if parent_message_id is not None:
            _identifier(parent_message_id)
        elif delegation_authorized:
            raise CollaborationRefused()
        fields = {"host_id": host_id, "group_id": group_id, "message_id": message_id,
                  "recipient_ids": recipients, "parent_message_id": parent_message_id}
        with self._connection(write=True) as connection:
            existing = connection.execute(
                "SELECT 1 FROM collaboration_chat_runs WHERE owner_ref=? AND run_id=?",
                (owner_ref, run_id),
            ).fetchone()
            if existing:
                prior = self._chat_run(connection, owner_ref, run_id)
                original = self._chat_message(connection, owner_ref, group_id, message_id)
                saved = self._chat_checkpoint(connection, owner_ref, prior)
                if (any(prior[key] != value for key, value in fields.items())
                        or prior.get("staged", False) != staged
                        or (saved and saved["plan_digest"]) != checkpoint
                        or (saved and saved["allowances"]) != allowances
                        or prior.get("required_reports", ()) != required_reports
                        or self._chat_review_kind(connection, owner_ref, run_id) != review_kind
                        or original["content"] != content
                        or (parent_message_id is not None and not delegation_authorized)):
                    raise CollaborationRefused()
                return prior
            group = self._group(connection, owner_ref, group_id)
            revisions, depth, source = {}, 0, None
            for target in recipients:
                profile = self._agent(connection, owner_ref, target, active=True)
                if target not in group["agent_ids"] or profile["model_ref"] not in CHAT_MODEL_REFS:
                    raise CollaborationRefused()
                revisions[target] = profile["revision"]
            if parent_message_id is not None:
                if delegation_authorized is not True or len(recipients) != 1:
                    raise CollaborationRefused()
                parent = self._chat_message(connection, owner_ref, group_id, parent_message_id)
                if parent["speaker_agent_id"] is None or parent["run_id"] is None:
                    raise CollaborationRefused()
                previous = self._chat_run(connection, owner_ref, parent["run_id"])
                source = parent["speaker_agent_id"]
                profile = self._agent(connection, owner_ref, source, active=True)
                if (previous["status"] != "completed" or previous["group_id"] != group_id
                        or source not in group["agent_ids"]
                        or profile["model_ref"] not in CHAT_MODEL_REFS):
                    raise CollaborationRefused()
                revisions[source] = profile["revision"]
                self._validate_handoff(connection, owner_ref, parent, recipients[0], review_kind)
                depth, visited = previous["depth"] + 1, set()
                while True:
                    if previous["run_id"] in visited or len(visited) > 3:
                        raise CollaborationRefused()
                    visited.add(previous["run_id"])
                    if (recipients[0] == parent["speaker_agent_id"]
                            and not (review_kind == "return" and previous["depth"] == 0)):
                        raise CollaborationRefused()
                    if previous["parent_message_id"] is None:
                        break
                    parent = self._chat_message(connection, owner_ref, group_id,
                                                previous["parent_message_id"])
                    previous = self._chat_run(connection, owner_ref, parent["run_id"])
                    if previous["status"] != "completed" or previous["group_id"] != group_id:
                        raise CollaborationRefused()
                if depth > 3:
                    raise CollaborationRefused()
            stamp = _now()
            connection.execute(
                "INSERT INTO collaboration_messages "
                "(owner_ref,message_id,group_id,content,created_at) VALUES(?,?,?,?,?)",
                (owner_ref, message_id, group_id, content, stamp),
            )
            connection.execute(
                "INSERT INTO collaboration_chat_runs "
                "(owner_ref,run_id,host_id,group_id,message_id,recipient_ids,recipient_revisions,"
                "parent_message_id,depth,status,error_code,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,'running',NULL,?,?)",
                (owner_ref, run_id, host_id, group_id, message_id,
                 json.dumps(recipients), json.dumps(revisions, sort_keys=True),
                 parent_message_id, depth, stamp, stamp),
            )
            if required_reports:
                connection.execute(
                    "INSERT INTO collaboration_chat_reports "
                    "(owner_ref,run_id,required_reports) VALUES(?,?,?)",
                    (owner_ref, run_id, json.dumps(required_reports)),
                )
            if checkpoint is not None:
                connection.execute(
                    "INSERT INTO collaboration_chat_checkpoints "
                    "(owner_ref,run_id,plan_digest,allowances) VALUES(?,?,?,?)",
                    (owner_ref, run_id, checkpoint, json.dumps(allowances)),
                )
            if staged:
                connection.execute(
                    "INSERT INTO collaboration_chat_stages(owner_ref,run_id) VALUES(?,?)",
                    (owner_ref, run_id),
                )
            if review_kind is not None:
                connection.execute(
                    "INSERT INTO collaboration_chat_reviews "
                    "(owner_ref,run_id,kind,return_of) VALUES(?,?,?,?)",
                    (owner_ref, run_id, review_kind,
                     parent_message_id if review_kind == "return" else None),
                )
            self._event(connection, owner_ref, "collaboration.chat_run_started", group_id=group_id,
                        run_id=run_id, recipient_ids=recipients,
                        parent_message_id=parent_message_id, source_agent_id=source,
                        delegation_authority="single_human_request" if source else "none",
                        **({"checkpoint": True} if checkpoint else {}),
                        **({"staged": True} if staged else {}),
                        **({"review_kind": review_kind} if review_kind else {}))
            return self._chat_run(connection, owner_ref, run_id)

    def chat_find_send(self, *, owner_ref, run_id, group_id, recipient_ids, content,
                       all_reports=False, staged=False):
        """Read a matching human dispatch receipt without reauthorizing delivery."""
        owner_ref, run_id = _owner(owner_ref), _identifier(run_id)
        group_id, content = _identifier(group_id), _text(content, 4000)
        if (type(recipient_ids) is not list or not 1 <= len(recipient_ids) <= 3
                or type(staged) is not bool or staged and len(recipient_ids) < 2
                or type(all_reports) is not bool or all_reports and len(recipient_ids) != 1):
            raise CollaborationRefused()
        recipients = [_identifier(value) for value in recipient_ids]
        if len(set(recipients)) != len(recipients):
            raise CollaborationRefused()
        with self._connection() as connection:
            if staged:
                connection.execute("BEGIN")
            if connection.execute(
                "SELECT 1 FROM collaboration_chat_runs WHERE owner_ref=? AND run_id=?",
                (owner_ref, run_id),
            ).fetchone() is None:
                return None
            row = self._chat_run(connection, owner_ref, run_id)
            if (row["group_id"] != group_id or row["parent_message_id"] is not None
                    or row["recipient_ids"] != recipients
                    or row.get("staged", False) != staged
                    or bool(row.get("required_reports")) != all_reports
                    or self._chat_review_kind(connection, owner_ref, run_id) is not None):
                raise CollaborationRefused()
            if staged:
                self._chat_checkpoint(connection, owner_ref, row)
            message = self._chat_message(connection, owner_ref, group_id, row["message_id"])
            if (message["run_id"] != run_id or message["speaker_agent_id"] is not None
                    or message["content"] != content):
                raise CollaborationRefused()
            return row

    def chat_find_review(self, *, owner_ref, run_id, group_id, parent_message_id, target, content,
                         review_kind="review"):
        """Recover a receipt or preflight a fresh review before model budget checks."""
        owner_ref, run_id = _owner(owner_ref), _identifier(run_id)
        if type(review_kind) is not str or review_kind not in ("review", "return"):
            raise CollaborationRefused()
        with self._connection() as connection:
            if connection.execute(
                "SELECT 1 FROM collaboration_chat_runs WHERE owner_ref=? AND run_id=?",
                (owner_ref, run_id),
            ).fetchone() is None:
                parent = self._chat_message(connection, owner_ref, _identifier(group_id),
                                            _identifier(parent_message_id))
                # Fail closed even on a depleted profile. Admission checks again
                # in its write transaction; this read never authorizes a turn.
                self._validate_handoff(connection, owner_ref, parent, _identifier(target),
                                       review_kind)
                return None
            row = self._chat_run(connection, owner_ref, run_id)
            # Old keyed reviews had no marker; their receipt is still readable
            # but it never confers eligibility for a return.
            kind = self._chat_review_kind(connection, owner_ref, run_id)
            if ((kind or "review") != review_kind or row["group_id"] != _identifier(group_id)
                    or row["parent_message_id"] != _identifier(parent_message_id)
                    or row["recipient_ids"] != [_identifier(target)]):
                raise CollaborationRefused()
            message = self._chat_message(connection, owner_ref, group_id, row["message_id"])
            if (message["run_id"] != run_id or message["speaker_agent_id"] is not None
                    or message["content"] != _text(content, 4000)):
                raise CollaborationRefused()
            return row

    def chat_get_run(self, *, owner_ref, run_id):
        owner_ref, run_id = _owner(owner_ref), _identifier(run_id)
        with self._connection() as connection:
            return self._chat_run(connection, owner_ref, run_id)

    def chat_validate_run(self, *, owner_ref, run_id):
        owner_ref, run_id = _owner(owner_ref), _identifier(run_id)
        with self._connection() as connection:
            run = self._chat_run(connection, owner_ref, run_id)
            self._chat_live(connection, owner_ref, run)
            return run

    def chat_runs(self, *, owner_ref, group_id):
        owner_ref, group_id = _owner(owner_ref), _identifier(group_id)
        with self._connection() as connection:
            self._group(connection, owner_ref, group_id)
            rows = connection.execute(
                "SELECT run_id FROM collaboration_chat_runs WHERE owner_ref=? AND group_id=? "
                "ORDER BY rowid DESC LIMIT 20", (owner_ref, group_id),
            ).fetchall()
            return [self._chat_run(connection, owner_ref, row["run_id"]) for row in rows]

    def chat_get_message(self, *, owner_ref, group_id, message_id):
        owner_ref, group_id = _owner(owner_ref), _identifier(group_id)
        message_id = _identifier(message_id)
        with self._connection() as connection:
            return self._chat_message(connection, owner_ref, group_id, message_id)

    def chat_messages(self, *, owner_ref, group_id, before=None):
        owner_ref, group_id = _owner(owner_ref), _identifier(group_id)
        cursor = _chat_cursor(before)
        with self._connection() as connection:
            self._group(connection, owner_ref, group_id)
            rows = connection.execute(
                "SELECT message_id,rowid FROM collaboration_messages "
                "WHERE owner_ref=? AND group_id=? AND (? IS NULL OR rowid<?) "
                "ORDER BY rowid DESC LIMIT 21",
                (owner_ref, group_id, cursor, cursor),
            ).fetchall()
            messages = [self._chat_message(connection, owner_ref, group_id, row["message_id"])
                        for row in reversed(rows[:20])]
            for message in messages:
                message.update(self._chat_handoff(connection, owner_ref, message))
            return {"messages": messages,
                    "next_cursor": str(rows[19]["rowid"]) if len(rows) > 20 else None}

    def chat_unfinished(self, *, owner_ref, group_id, before=None):
        """One snapshot of open admissions. Not a grant to resume or resend."""
        owner_ref, group_id = _owner(owner_ref), _identifier(group_id)
        cursor = _chat_cursor(before)
        with self._connection() as connection:
            # Keep the page and the human-message checks on the same read snapshot.
            if not connection.in_transaction:
                connection.execute("BEGIN")
            group = self._group(connection, owner_ref, group_id)
            rows = connection.execute(
                "SELECT run_id,rowid FROM collaboration_chat_runs "
                "WHERE owner_ref=? AND group_id=? AND status='running' "
                "AND (? IS NULL OR rowid<?) ORDER BY rowid DESC LIMIT 21",
                (owner_ref, group_id, cursor, cursor),
            ).fetchall()
            messages, runs = [], []
            for row in reversed(rows[:20]):
                run = self._chat_run(connection, owner_ref, _identifier(row["run_id"]))
                message = self._chat_message(connection, owner_ref, group_id,
                                             _identifier(run["message_id"]))
                parent_id = run["parent_message_id"]
                if (run["group_id"] != group_id or run["status"] != "running"
                        or not set(run["recipient_revisions"]).issubset(group["agent_ids"])
                        or message["run_id"] != run["run_id"]
                        or message["speaker_agent_id"] is not None
                        or message["parent_message_id"] != parent_id):
                    raise CollaborationRefused()
                _text(message["content"], 4000)
                if parent_id is not None:
                    parent = self._chat_message(connection, owner_ref, group_id,
                                                _identifier(parent_id))
                    source = parent["speaker_agent_id"]
                    participants = set(run["recipient_ids"]) | {source}
                    if (source is None or parent["run_id"] is None
                            or set(run["recipient_revisions"]) != participants):
                        raise CollaborationRefused()
                    previous = self._chat_run(connection, owner_ref, parent["run_id"])
                    if (previous["status"] != "completed" or source not in previous["recipient_ids"]
                            or previous["depth"] + 1 != run["depth"]):
                        raise CollaborationRefused()
                messages.append(message)
                runs.append(run)
            return {"messages": messages, "runs": runs,
                    "next_cursor": str(rows[19]["rowid"]) if len(rows) > 20 else None}

    def chat_canonical_turn(self, *, owner_ref, run_id, agent_id, request_id, record_timestamp):
        """Governed read of the existing interaction row, never a transcript cache."""
        from shared.group_chat import group_identity_values, group_request_id

        owner_ref, run_id = _owner(owner_ref), _identifier(run_id)
        agent_id, request_id = _identifier(agent_id), _request_id(request_id)
        _text(record_timestamp, 64)
        if owner_ref != "operator://local-workspace":
            raise CollaborationRefused()
        with self._connection() as connection:
            run = self._chat_run(connection, owner_ref, run_id)
            if (agent_id not in run["recipient_ids"]
                    or group_request_id(run_id, agent_id) != request_id):
                raise CollaborationRefused()
            session, _, user = group_identity_values(run["group_id"], agent_id)
            human = self._chat_message(connection, owner_ref, run["group_id"], run["message_id"])
            rows = connection.execute(
                "SELECT session_id,user_id,mission_id,intent,timestamp,request_content,"
                "response_text FROM interaction_turns WHERE session_id=? AND timestamp=? LIMIT 2",
                (session, record_timestamp),
            ).fetchall()
            if (len(rows) != 1 or rows[0]["user_id"] != user or rows[0]["mission_id"] is not None
                    or rows[0]["request_content"] != human["content"]):
                raise CollaborationRefused()
            _text(rows[0]["response_text"], 131072)
            return dict(rows[0])

    def chat_publish_reply(self, *, owner_ref, run_id, agent_id, message_id, response_text,
                           response_request_id, record_timestamp, partial=False, used=None,
                           host_id=None):
        """Store a Core-verified publication receipt, with epoch fencing in transaction."""
        from shared.group_chat import group_identity_values, group_request_id

        owner_ref, run_id = _owner(owner_ref), _identifier(run_id)
        agent_id, message_id = _identifier(agent_id), _identifier(message_id)
        _text(response_text, 131072)
        _request_id(response_request_id)
        _text(record_timestamp, 64)
        if owner_ref != "operator://local-workspace":
            raise CollaborationRefused()
        with self._connection(write=True) as connection:
            run = self._chat_run(connection, owner_ref, run_id)
            if (agent_id not in run["recipient_ids"]
                    or type(partial) is not bool or partial and not run.get("required_reports")
                    or group_request_id(run_id, agent_id) != response_request_id):
                raise CollaborationRefused()
            session, _, user = group_identity_values(run["group_id"], agent_id)
            human = self._chat_message(connection, owner_ref, run["group_id"], run["message_id"])
            rows = connection.execute(
                "SELECT user_id,mission_id,request_content,response_text FROM interaction_turns "
                "WHERE session_id=? AND timestamp=? LIMIT 2", (session, record_timestamp),
            ).fetchall()
            if (len(rows) != 1 or rows[0]["user_id"] != user or rows[0]["mission_id"] is not None
                    or rows[0]["request_content"] != human["content"]
                    or rows[0]["response_text"] != response_text):
                raise CollaborationRefused()
            previous = connection.execute(
                "SELECT message_id FROM collaboration_chat_replies "
                "WHERE owner_ref=? AND run_id=? AND agent_id=?", (owner_ref, run_id, agent_id),
            ).fetchone()
            state = self._chat_checkpoint(connection, owner_ref, run)
            if state is not None:
                if (_identifier(host_id) != run["host_id"] or type(used) is not int
                        or not 1 <= used <= 12
                        or agent_id not in state["started_ids"]):
                    raise CollaborationRefused()
                if previous:
                    if not connection.execute(
                        "SELECT 1 FROM collaboration_chat_attempts WHERE owner_ref=? "
                        "AND run_id=? AND agent_id=? AND host_id=? AND used=?",
                        (owner_ref, run_id, agent_id, host_id, used),
                    ).fetchone():
                        raise CollaborationRefused()
                elif not 0 < used - state["used"] <= state["allowances"][len(state["charges"])]:
                    raise CollaborationRefused()
            elif used is not None or host_id is not None:
                raise CollaborationRefused()
            if previous:
                reply = self._chat_message(connection, owner_ref, run["group_id"],
                                           previous["message_id"])
                if (reply["message_id"] != message_id or reply["content"] != response_text
                        or (run["error_code"] == _REPORT_GAP) != partial
                        or reply["request_id"] != response_request_id):
                    raise CollaborationRefused()
                return reply
            self._chat_live(connection, owner_ref, run)
            if state is not None:
                changed = connection.execute(
                    "UPDATE collaboration_chat_attempts SET used=? WHERE owner_ref=? "
                    "AND run_id=? AND agent_id=? AND host_id=? AND used IS NULL",
                    (used, owner_ref, run_id, agent_id, host_id),
                )
                if changed.rowcount != 1:
                    raise CollaborationRefused()
            stamp = _now()
            connection.execute(
                "INSERT INTO collaboration_messages "
                "(owner_ref,message_id,group_id,speaker_agent_id,content,request_id,created_at) "
                "VALUES(?,?,?,?,?,?,?)",
                (owner_ref, message_id, run["group_id"], agent_id, response_text,
                 response_request_id, stamp),
            )
            connection.execute(
                "INSERT INTO collaboration_chat_replies "
                "(owner_ref,message_id,run_id,agent_id,parent_message_id) VALUES(?,?,?,?,?)",
                (owner_ref, message_id, run_id, agent_id, run["parent_message_id"]),
            )
            self._event(connection, owner_ref, "collaboration.chat_reply_published",
                        group_id=run["group_id"], run_id=run_id, message_id=message_id,
                        agent_id=agent_id, request_id=response_request_id,
                        **({"used": used} if state is not None else {}))
            if partial:
                self._finish_chat(connection, owner_ref, run, "failed", _REPORT_GAP)
            elif state is not None and len(state["started_ids"]) == len(run["recipient_ids"]):
                self._finish_chat(connection, owner_ref, run, "completed", None)
            elif run.get("staged"):
                # The pause nonce is the CAS predecessor, never an executable host.
                # Rotating it also distinguishes successive pauses on a single process.
                paused = connection.execute(
                    "UPDATE collaboration_chat_runs SET host_id=?,updated_at=? "
                    "WHERE owner_ref=? AND run_id=? AND host_id=? AND status='running'",
                    (_PAUSE_HOST + uuid4().hex, _now(), owner_ref, run_id, host_id),
                )
                if paused.rowcount != 1:
                    raise CollaborationRefused()
                self._event(connection, owner_ref, "collaboration.chat_run_paused",
                            group_id=run["group_id"], run_id=run_id,
                            published=len(state["started_ids"]), used=used)
            return self._chat_message(connection, owner_ref, run["group_id"], message_id)

    def chat_finish_run(self, *, owner_ref, run_id, status, error_code=None, host_id=None):
        owner_ref, run_id = _owner(owner_ref), _identifier(run_id)
        if (type(status) is not str or status not in {"completed", "failed", "cancelled"}
                or error_code is not None and (type(error_code) is not str
                    or re.fullmatch(r"group_chat_[a-z_]{1,60}", error_code, flags=re.ASCII) is None)
                or status == "completed" and error_code is not None):
            raise CollaborationRefused()
        with self._connection(write=True) as connection:
            run = self._chat_run(connection, owner_ref, run_id)
            if run["status"] != "running":
                if (run["status"], run["error_code"]) == (status, error_code):
                    return run
                raise CollaborationRefused()
            if error_code == _REPORT_GAP:
                # Only the publication transaction can attest a partial delivery.
                raise CollaborationRefused()
            if self._chat_checkpoint(connection, owner_ref, run) is not None:
                if status == "completed" or _identifier(host_id) != run["host_id"]:
                    raise CollaborationRefused()
            if status == "completed":
                self._chat_live(connection, owner_ref, run)
                replies = connection.execute(
                    "SELECT agent_id FROM collaboration_chat_replies "
                    "WHERE owner_ref=? AND run_id=?",
                    (owner_ref, run_id),
                ).fetchall()
                if {row["agent_id"] for row in replies} != set(run["recipient_ids"]):
                    raise CollaborationRefused()
            self._finish_chat(connection, owner_ref, run, status, error_code)
            return self._chat_run(connection, owner_ref, run_id)

    def _finish_chat(self, connection, owner_ref, run, status, error_code):
        connection.execute(
            "UPDATE collaboration_chat_runs SET status=?,error_code=?,updated_at=? "
            "WHERE owner_ref=? AND run_id=?",
            (status, error_code, _now(), owner_ref, run["run_id"]),
        )
        self._event(connection, owner_ref, "collaboration.chat_run_finished",
                    group_id=run["group_id"], run_id=run["run_id"], status=status,
                    error_code=error_code)

    def browser_review(self, *, owner_ref, binding, consent=False, receipt_sha256=None):
        """Atomic one-mission consent and content-free receipt. No generic task or chat."""
        owner_ref = _owner(owner_ref)
        if (type(binding) is not dict or set(binding) != {
            "mission_id", "order_id", "group_id", "reader_id", "reviewer_id",
            "reader_revision", "reviewer_revision",
        } or type(consent) is not bool or consent and receipt_sha256 is not None
                or receipt_sha256 is not None and (
                    type(receipt_sha256) is not str or not _PLAN_DIGEST.fullmatch(receipt_sha256)
                )):
            raise CollaborationRefused()
        mission = _identifier(binding["mission_id"])
        group = _identifier(binding["group_id"])
        source = _identifier(binding["reader_id"])
        target = _identifier(binding["reviewer_id"])
        if (not re.fullmatch("browser-[0-9a-f]{32}", mission) or source == target
                or _identifier(binding["order_id"]) not in ("P-101", "P-202", "P-303")):
            raise CollaborationRefused()
        write = consent or receipt_sha256 is not None
        with self._connection(write=write) as connection:
            if not write:
                connection.execute("BEGIN")
            members = self._group(connection, owner_ref, group)["agent_ids"]
            for agent, epoch in ((source, "reader_revision"), (target, "reviewer_revision")):
                row = self._agent(connection, owner_ref, agent, active=True)
                if (agent not in members or type(binding[epoch]) is not int
                        or binding[epoch] != row["revision"]):
                    raise CollaborationRefused()
            # A scoped consent does not undo an explicit denial. A changed edge
            # (including revoke + grant) invalidates an outstanding mandate.
            grant = connection.execute(
                "SELECT allowed,revision FROM collaboration_grants "
                "WHERE owner_ref=? AND from_agent_id=? AND to_agent_id=?",
                (owner_ref, source, target),
            ).fetchone()
            if grant is not None and grant["allowed"] != 1:
                raise CollaborationRefused()
            revision = None if grant is None else grant["revision"]
            material = ["orders-v1", owner_ref, binding, revision]
            digest = hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()
            scope = dict(mission_id=mission, scope_sha256=digest,
                         from_agent_id=source, to_agent_id=target)
            bound = "collaboration.browser_review_bound"
            done = "collaboration.browser_review_recorded"
            events = connection.execute(
                "SELECT group_id,event_type,details FROM collaboration_events WHERE owner_ref=? "
                "AND event_type IN (?,?) AND json_extract(details,'$.mission_id')=? "
                "ORDER BY event_id LIMIT 3", (owner_ref, bound, done, mission),
            ).fetchall()
            if not events:
                if not consent:
                    raise CollaborationRefused()
                self._event(connection, owner_ref, bound, group_id=group, **scope)
                return None
            if (len(events) > 2 or any(e["group_id"] != group for e in events)
                    or events[0]["event_type"] != bound
                    or json.loads(events[0]["details"]) != scope):
                raise CollaborationRefused()
            if len(events) == 2:
                stored = json.loads(events[1]["details"])
                saved = stored.pop("receipt_sha256", None)
                if (events[1]["event_type"] != done or stored != scope or type(saved) is not str
                        or not _PLAN_DIGEST.fullmatch(saved)
                        or receipt_sha256 is not None and receipt_sha256 != saved):
                    raise CollaborationRefused()
                return saved
            if receipt_sha256 is not None:
                self._event(connection, owner_ref, done, group_id=group,
                            receipt_sha256=receipt_sha256, **scope)
            return receipt_sha256

    def events(self, *, owner_ref, group_id=None):
        owner_ref = _owner(owner_ref)
        if group_id is not None:
            _identifier(group_id)
        with self._connection() as connection:
            if group_id is not None:
                self._group(connection, owner_ref, group_id)
            rows = connection.execute(
                "SELECT * FROM collaboration_events WHERE owner_ref=? "
                + ("AND group_id=? " if group_id is not None else "") + "ORDER BY event_id",
                (owner_ref, group_id) if group_id is not None else (owner_ref,),
            )
            result = []
            for row in rows:
                item = dict(row)
                item["details"] = json.loads(item["details"])
                result.append(item)
            return result


_SCHEMA = """
CREATE TABLE IF NOT EXISTS collaboration_agents (
    owner_ref TEXT NOT NULL, agent_id TEXT NOT NULL, name TEXT NOT NULL,
    role TEXT NOT NULL, model_ref TEXT NOT NULL, status TEXT NOT NULL,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(owner_ref,agent_id), CHECK(status IN ('active','paused'))
);
CREATE TABLE IF NOT EXISTS collaboration_groups (
    owner_ref TEXT NOT NULL, group_id TEXT NOT NULL, title TEXT NOT NULL,
    agent_ids TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY(owner_ref,group_id)
);
CREATE TABLE IF NOT EXISTS collaboration_grants (
    owner_ref TEXT NOT NULL, from_agent_id TEXT NOT NULL, to_agent_id TEXT NOT NULL,
    allowed INTEGER NOT NULL, updated_at TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(owner_ref,from_agent_id,to_agent_id), CHECK(allowed IN (0,1)),
    FOREIGN KEY(owner_ref,from_agent_id) REFERENCES collaboration_agents(owner_ref,agent_id),
    FOREIGN KEY(owner_ref,to_agent_id) REFERENCES collaboration_agents(owner_ref,agent_id)
);
CREATE TABLE IF NOT EXISTS collaboration_messages (
    owner_ref TEXT NOT NULL, message_id TEXT NOT NULL, group_id TEXT NOT NULL,
    speaker_agent_id TEXT, content TEXT NOT NULL, task_id TEXT, request_id TEXT,
    created_at TEXT NOT NULL, PRIMARY KEY(owner_ref,message_id),
    FOREIGN KEY(owner_ref,group_id) REFERENCES collaboration_groups(owner_ref,group_id),
    FOREIGN KEY(owner_ref,speaker_agent_id) REFERENCES collaboration_agents(owner_ref,agent_id)
);
CREATE TABLE IF NOT EXISTS collaboration_tasks (
    owner_ref TEXT NOT NULL, task_id TEXT NOT NULL, group_id TEXT NOT NULL,
    from_agent_id TEXT NOT NULL, to_agent_id TEXT NOT NULL, task TEXT NOT NULL,
    constraints TEXT NOT NULL, expecting TEXT NOT NULL, parent_task_id TEXT,
    root_task_id TEXT NOT NULL, depth INTEGER NOT NULL, status TEXT NOT NULL,
    claim_token TEXT, response_text TEXT, response_request_id TEXT, message_id TEXT,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    PRIMARY KEY(owner_ref,task_id), UNIQUE(owner_ref,response_request_id),
    CHECK(status IN ('queued','running','completed','cancelled')), CHECK(depth BETWEEN 1 AND 3),
    FOREIGN KEY(owner_ref,group_id) REFERENCES collaboration_groups(owner_ref,group_id),
    FOREIGN KEY(owner_ref,from_agent_id) REFERENCES collaboration_agents(owner_ref,agent_id),
    FOREIGN KEY(owner_ref,to_agent_id) REFERENCES collaboration_agents(owner_ref,agent_id),
    FOREIGN KEY(owner_ref,parent_task_id) REFERENCES collaboration_tasks(owner_ref,task_id)
);
CREATE TABLE IF NOT EXISTS collaboration_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT, owner_ref TEXT NOT NULL, group_id TEXT,
    event_type TEXT NOT NULL, details TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS collaboration_messages_group
    ON collaboration_messages(owner_ref,group_id);
CREATE INDEX IF NOT EXISTS collaboration_tasks_group
    ON collaboration_tasks(owner_ref,group_id);
CREATE INDEX IF NOT EXISTS collaboration_tasks_root
    ON collaboration_tasks(owner_ref,root_task_id);
CREATE INDEX IF NOT EXISTS collaboration_events_owner
    ON collaboration_events(owner_ref,group_id,event_id);
CREATE TABLE IF NOT EXISTS collaboration_chat_runs (
    owner_ref TEXT NOT NULL, run_id TEXT NOT NULL, host_id TEXT NOT NULL,
    group_id TEXT NOT NULL, message_id TEXT NOT NULL, recipient_ids TEXT NOT NULL,
    recipient_revisions TEXT NOT NULL, parent_message_id TEXT, depth INTEGER NOT NULL,
    status TEXT NOT NULL, error_code TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    PRIMARY KEY(owner_ref,run_id), UNIQUE(owner_ref,message_id),
    CHECK(status IN ('running','completed','failed','cancelled')), CHECK(depth BETWEEN 0 AND 3),
    FOREIGN KEY(owner_ref,group_id) REFERENCES collaboration_groups(owner_ref,group_id),
    FOREIGN KEY(owner_ref,message_id) REFERENCES collaboration_messages(owner_ref,message_id),
    FOREIGN KEY(owner_ref,parent_message_id) REFERENCES collaboration_messages(owner_ref,message_id)
);
CREATE TABLE IF NOT EXISTS collaboration_chat_replies (
    owner_ref TEXT NOT NULL, message_id TEXT NOT NULL, run_id TEXT NOT NULL,
    agent_id TEXT NOT NULL, parent_message_id TEXT,
    PRIMARY KEY(owner_ref,message_id), UNIQUE(owner_ref,run_id,agent_id),
    FOREIGN KEY(owner_ref,message_id) REFERENCES collaboration_messages(owner_ref,message_id),
    FOREIGN KEY(owner_ref,run_id) REFERENCES collaboration_chat_runs(owner_ref,run_id),
    FOREIGN KEY(owner_ref,agent_id) REFERENCES collaboration_agents(owner_ref,agent_id),
    FOREIGN KEY(owner_ref,parent_message_id) REFERENCES collaboration_messages(owner_ref,message_id)
);
CREATE TABLE IF NOT EXISTS collaboration_chat_checkpoints (
    owner_ref TEXT NOT NULL, run_id TEXT NOT NULL, plan_digest TEXT NOT NULL,
    allowances TEXT NOT NULL,
    PRIMARY KEY(owner_ref,run_id),
    FOREIGN KEY(owner_ref,run_id) REFERENCES collaboration_chat_runs(owner_ref,run_id)
);
CREATE TABLE IF NOT EXISTS collaboration_chat_stages (
    owner_ref TEXT NOT NULL, run_id TEXT NOT NULL,
    PRIMARY KEY(owner_ref,run_id),
    FOREIGN KEY(owner_ref,run_id) REFERENCES collaboration_chat_checkpoints(owner_ref,run_id)
);
CREATE TABLE IF NOT EXISTS collaboration_chat_attempts (
    owner_ref TEXT NOT NULL, run_id TEXT NOT NULL, agent_id TEXT NOT NULL, host_id TEXT NOT NULL,
    used INTEGER CHECK(used BETWEEN 1 AND 12),
    PRIMARY KEY(owner_ref,run_id,agent_id),
    FOREIGN KEY(owner_ref,run_id) REFERENCES collaboration_chat_checkpoints(owner_ref,run_id),
    FOREIGN KEY(owner_ref,agent_id) REFERENCES collaboration_agents(owner_ref,agent_id)
);
CREATE TABLE IF NOT EXISTS collaboration_chat_reports (
    owner_ref TEXT NOT NULL, run_id TEXT NOT NULL, required_reports TEXT NOT NULL,
    PRIMARY KEY(owner_ref,run_id),
    FOREIGN KEY(owner_ref,run_id) REFERENCES collaboration_chat_runs(owner_ref,run_id)
);
CREATE TABLE IF NOT EXISTS collaboration_chat_reviews (
    owner_ref TEXT NOT NULL, run_id TEXT NOT NULL, kind TEXT NOT NULL, return_of TEXT,
    PRIMARY KEY(owner_ref,run_id), UNIQUE(owner_ref,return_of),
    CHECK((kind='review' AND return_of IS NULL) OR (kind='return' AND return_of IS NOT NULL)),
    FOREIGN KEY(owner_ref,run_id) REFERENCES collaboration_chat_runs(owner_ref,run_id),
    FOREIGN KEY(owner_ref,return_of) REFERENCES collaboration_chat_replies(owner_ref,message_id)
);
-- Earlier hosts know only the depth/cycle check. A rollback must not allow
-- them to relay a terminal answer to a third agent in an existing room.
CREATE TRIGGER IF NOT EXISTS collaboration_terminal_review
BEFORE INSERT ON collaboration_chat_runs
WHEN NEW.parent_message_id IS NOT NULL AND EXISTS (
    SELECT 1 FROM collaboration_chat_replies p
    JOIN collaboration_chat_reviews m ON m.owner_ref=p.owner_ref AND m.run_id=p.run_id
    WHERE p.owner_ref=NEW.owner_ref AND p.message_id=NEW.parent_message_id AND m.kind='return'
)
BEGIN
    SELECT RAISE(ABORT, 'review_closed');
END;
CREATE INDEX IF NOT EXISTS collaboration_chat_runs_group
    ON collaboration_chat_runs(owner_ref,group_id);
"""
