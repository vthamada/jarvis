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

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z", re.ASCII)


class CollaborationRefused(ValueError):
    """A fixed refusal that does not disclose another owner's records."""

    def __init__(self) -> None:
        super().__init__("collaboration_refused")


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
        row = self._one(connection, "collaboration_chat_runs", owner_ref, "run_id", run_id)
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
        return result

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
            if (agent_id not in group["agent_ids"] or agent["model_ref"] != "default"
                    or type(revision) is not int or not 0 <= revision <= 2**63 - 1
                    or agent["revision"] != revision):
                raise CollaborationRefused()

    def chat_start_run(self, *, owner_ref, run_id, host_id, group_id, message_id, content,
                       recipient_ids, parent_message_id=None, delegation_authorized=False):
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
                if (any(prior[key] != value for key, value in fields.items())
                        or original["content"] != content
                        or (parent_message_id is not None and not delegation_authorized)):
                    raise CollaborationRefused()
                return prior
            group = self._group(connection, owner_ref, group_id)
            revisions, depth, source = {}, 0, None
            for target in recipients:
                profile = self._agent(connection, owner_ref, target, active=True)
                if target not in group["agent_ids"] or profile["model_ref"] != "default":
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
                        or profile["model_ref"] != "default"):
                    raise CollaborationRefused()
                revisions[source] = profile["revision"]
                depth, visited = previous["depth"] + 1, set()
                while True:
                    if previous["run_id"] in visited or len(visited) > 3:
                        raise CollaborationRefused()
                    visited.add(previous["run_id"])
                    if recipients[0] == parent["speaker_agent_id"]:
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
            self._event(connection, owner_ref, "collaboration.chat_run_started", group_id=group_id,
                        run_id=run_id, recipient_ids=recipients,
                        parent_message_id=parent_message_id, source_agent_id=source,
                        delegation_authority="single_human_request" if source else "none")
            return self._chat_run(connection, owner_ref, run_id)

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
        if before is not None and (type(before) is not str
                or re.fullmatch(r"[1-9][0-9]{0,19}", before, flags=re.ASCII) is None
                or int(before) > 2**63 - 1):
            raise CollaborationRefused()
        with self._connection() as connection:
            self._group(connection, owner_ref, group_id)
            rows = connection.execute(
                "SELECT message_id,rowid FROM collaboration_messages "
                "WHERE owner_ref=? AND group_id=? AND (? IS NULL OR rowid<?) "
                "ORDER BY rowid DESC LIMIT 21",
                (owner_ref, group_id, before, int(before) if before is not None else None),
            ).fetchall()
            return {"messages": [self._chat_message(connection, owner_ref, group_id,
                                                     row["message_id"])
                                 for row in reversed(rows[:20])],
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
                           response_request_id, record_timestamp):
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
            if previous:
                reply = self._chat_message(connection, owner_ref, run["group_id"],
                                           previous["message_id"])
                if (reply["message_id"] != message_id or reply["content"] != response_text
                        or reply["request_id"] != response_request_id):
                    raise CollaborationRefused()
                return reply
            self._chat_live(connection, owner_ref, run)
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
                        agent_id=agent_id, request_id=response_request_id)
            return self._chat_message(connection, owner_ref, run["group_id"], message_id)

    def chat_finish_run(self, *, owner_ref, run_id, status, error_code=None):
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
            if status == "completed":
                self._chat_live(connection, owner_ref, run)
                replies = connection.execute(
                    "SELECT agent_id FROM collaboration_chat_replies "
                    "WHERE owner_ref=? AND run_id=?",
                    (owner_ref, run_id),
                ).fetchall()
                if {row["agent_id"] for row in replies} != set(run["recipient_ids"]):
                    raise CollaborationRefused()
            connection.execute(
                "UPDATE collaboration_chat_runs SET status=?,error_code=?,updated_at=? "
                "WHERE owner_ref=? AND run_id=?", (status, error_code, _now(), owner_ref, run_id),
            )
            self._event(connection, owner_ref, "collaboration.chat_run_finished",
                        group_id=run["group_id"], run_id=run_id, status=status,
                        error_code=error_code)
            return self._chat_run(connection, owner_ref, run_id)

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
CREATE INDEX IF NOT EXISTS collaboration_chat_runs_group
    ON collaboration_chat_runs(owner_ref,group_id);
"""
