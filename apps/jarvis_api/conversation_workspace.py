"""Explicit host-owned conversation bindings; canonical transcripts stay in Core.

Pairing a newly launched server grants access to this selected workspace, not a
human identity. No cookie, CSRF token, model profile or message is persisted here.
An OS lifetime lock prevents two workspace servers; a crash releases the lock.
Existing unrecognized directories are never scanned, imported or overwritten.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import stat
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from uuid import uuid4

from apps.jarvis_api.contracts import SessionIdentity
from shared.sqlite_connection import ClosingSqliteConnection

_MARKER = ".jarvis-conversation-workspace.json"
_DATABASE = "conversations.sqlite3"
_LOCK = ".workspace.lock"
_MARKER_VALUE = {"schema_version": "jarvis-conversation-workspace-v1"}
_APPLICATION_ID = 0x4A435731
_CONVERSATION = re.compile(r"conversation-[0-9a-f]{32}\Z", re.ASCII)
_AGENT = re.compile(r"agent-[0-9a-f]{32}\Z", re.ASCII)
_CURSOR = re.compile(r"[1-9][0-9]{0,19}\Z", re.ASCII)
_TRANSIENT = ("-journal", "-wal", "-shm")
_TABLES = {
    "conversations": """CREATE TABLE conversations (
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        conversation_id TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL,
        session_ref TEXT NOT NULL,
        principal_ref TEXT NOT NULL,
        canonical_user_ref TEXT NOT NULL
    )""",
    "workspace_state": """CREATE TABLE workspace_state (
        singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
        selected_conversation_id TEXT REFERENCES conversations(conversation_id),
        core_initialized INTEGER NOT NULL CHECK (core_initialized IN (0, 1)),
        core_file_identities TEXT
    )""",
}
_AGENT_TABLE = """CREATE TABLE conversation_agents (
        conversation_id TEXT PRIMARY KEY REFERENCES conversations(conversation_id),
        agent_id TEXT NOT NULL
    )"""
_ROUTE_TABLE = """CREATE TABLE conversation_routes (
        conversation_id TEXT PRIMARY KEY REFERENCES conversations(conversation_id),
        destination TEXT NOT NULL
    )"""
_AGENT_ROUTE_TABLE = """CREATE TABLE agent_routes (
        agent_id TEXT NOT NULL PRIMARY KEY,
        destination TEXT NOT NULL
    )"""


def _route_key(identifier, destination):
    # Never store the account binding or any credential in the workspace.
    if type(destination) is not str or not 1 <= len(destination) <= 160:
        _refuse()
    return hashlib.sha256((identifier + ":" + destination).encode("ascii")).hexdigest()


def _agent_route_key(agent_id, destination):
    if (type(agent_id) is not str or not _AGENT.fullmatch(agent_id)
            or type(destination) is not str or not re.fullmatch(r"[!-~]{1,160}", destination)):
        _refuse()
    return _route_key(agent_id, destination)


def _refuse():
    raise ValueError("conversation_workspace_refused")


def _kind(path, *, directory, allow_unlinked=False):
    info = path.lstat()
    if (stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400
            or (directory and not stat.S_ISDIR(info.st_mode))
            or (not directory and (not stat.S_ISREG(info.st_mode)
                or (info.st_nlink != 1 and not (allow_unlinked and info.st_nlink == 0))))):
        _refuse()
    return info.st_dev, info.st_ino


def _ancestors(path):
    for part in reversed((path, *path.parents)):
        if part.exists() or part.is_symlink():
            _kind(part, directory=True)


def _identifier(value):
    if type(value) is not str or not _CONVERSATION.fullmatch(value):
        _refuse()
    return value


def _identity(identifier):
    suffix = _identifier(identifier)[-32:]
    return SessionIdentity("session://web-live/" + suffix, "operator://web-live/" + suffix,
                           "user://web-live/" + suffix)


def _valid_row(row):
    if type(row["seq"]) is not int or not 0 < row["seq"] <= 2**63 - 1:
        _refuse()
    identity = _identity(row["conversation_id"])
    if (identity != SessionIdentity(row["session_ref"], row["principal_ref"],
                                    row["canonical_user_ref"])
            or type(row["created_at"]) is not str):
        _refuse()
    stamp = datetime.fromisoformat(row["created_at"])
    if stamp.tzinfo != UTC or stamp.isoformat() != row["created_at"]:
        _refuse()
    return identity


class ConversationWorkspace:
    """Metadata-only ownership boundary for one explicitly selected local store."""

    def __init__(self, path: Path, *, authorized: bool):
        self._mutex, self._handle, self._closed = RLock(), None, True
        self._persistent, self._files = {}, {}
        try:
            if (authorized is not True or not isinstance(path, Path) or not path.is_absolute()
                    or ".." in path.parts or path == Path(path.anchor)
                    or path.drive.startswith("\\\\")):
                _refuse()
            self._path = path
            _ancestors(path)
            if not path.exists():
                path.mkdir(parents=True, exist_ok=False)
            new = not any(path.iterdir())
            if not new:
                self._marker()
                for name in (_DATABASE, _LOCK):
                    _kind(path / name, directory=False)
                _kind(self.runtime_dir, directory=True)
            self._acquire(new=new)
            self._closed = False
            if new:
                self.runtime_dir.mkdir(exist_ok=False)
                with self._connection(create=True) as connection:
                    for schema in _TABLES.values():
                        connection.execute(schema)
                    connection.execute("INSERT INTO workspace_state VALUES (1, NULL, 0, NULL)")
                    connection.execute(f"PRAGMA application_id={_APPLICATION_ID}")
                    connection.execute("PRAGMA user_version=1")
                with (path / _MARKER).open("x", encoding="utf-8") as stream:
                    json.dump(_MARKER_VALUE, stream, ensure_ascii=True)
                    stream.flush()
                    os.fsync(stream.fileno())
            self._root_id = _kind(path, directory=True)
            self._files = {name: _kind(path / name, directory=False)
                           for name in (_MARKER, _DATABASE, _LOCK)}
            self.validate()
        except Exception:
            self.close()
            _refuse()

    @property
    def runtime_dir(self) -> Path:
        return self._path / "core"

    def _acquire(self, *, new):
        target = self._path / _LOCK
        if new:
            with target.open("xb") as stream:
                stream.write(b"\0")
                stream.flush()
                os.fsync(stream.fileno())
        _kind(target, directory=False)
        handle = target.open("r+b", buffering=0)
        try:
            if handle.read(2) != b"\0":
                _refuse()
            handle.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._handle = handle
        except Exception:
            handle.close()
            raise

    def _marker(self):
        marker = self._path / _MARKER
        _kind(marker, directory=False)
        if marker.stat().st_size > 1024:
            _refuse()
        # The marker is immutable and has one exact spelling. This also refuses
        # duplicate JSON keys, hidden flags, BOMs or an unrelated app's marker.
        expected = json.dumps(_MARKER_VALUE, ensure_ascii=True).encode("utf-8")
        if marker.read_bytes() != expected:
            _refuse()

    def _runtime(self):
        found, pending = {}, [self.runtime_dir]
        sidecars = {name + suffix for name in ("memory.db", "events.db") for suffix in _TRANSIENT}
        while pending:
            path = pending.pop()
            identity = _kind(path, directory=True)
            found[path.relative_to(self._path).as_posix()] = identity
            for child in path.iterdir():
                if path == self.runtime_dir and child.name in sidecars:
                    try:
                        # Windows can report a normal SQLite journal with
                        # st_nlink=0 between unlink and disappearance. Never
                        # open/follow it or retain its identity as permanent.
                        _kind(child, directory=False, allow_unlinked=True)
                    except FileNotFoundError:
                        pass
                    continue
                info = child.lstat()
                directory = stat.S_ISDIR(info.st_mode)
                identity = _kind(child, directory=directory)
                if directory:
                    pending.append(child)
                else:
                    found[child.relative_to(self._path).as_posix()] = identity
        if any(found.get(name) != identity for name, identity in self._persistent.items()):
            _refuse()
        self._persistent = found

    def _connection(self, *, create=False):
        target = self._path / _DATABASE
        if not create:
            _kind(target, directory=False)
        connection = sqlite3.connect(target.as_uri() + ("?mode=rwc" if create else "?mode=rw"),
                                     uri=True, timeout=0.1, factory=ClosingSqliteConnection)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA trusted_schema=OFF")
        except Exception:
            connection.close()
            raise
        return connection

    def _catalog(self, connection):
        if (connection.execute("PRAGMA application_id").fetchone()[0] != _APPLICATION_ID
                or connection.execute("PRAGMA user_version").fetchone()[0] != 1):
            _refuse()
        catalog = {row["name"]: (row["type"], row["sql"])
                   for row in connection.execute("SELECT name,type,sql FROM sqlite_master")}
        expected = {name: ("table", sql) for name, sql in _TABLES.items()}
        expected.update({"sqlite_autoindex_conversations_1": ("index", None),
                         "sqlite_sequence": ("table", "CREATE TABLE sqlite_sequence(name,seq)")})
        # Optional additive metadata, created atomically with the first agent
        # conversation. Existing workspaces/rows are not rewritten or backfilled.
        if "conversation_agents" in catalog:
            expected.update({"conversation_agents": ("table", _AGENT_TABLE),
                             "sqlite_autoindex_conversation_agents_1": ("index", None)})
        if "conversation_routes" in catalog:
            expected.update({"conversation_routes": ("table", _ROUTE_TABLE),
                             "sqlite_autoindex_conversation_routes_1": ("index", None)})
        if "agent_routes" in catalog:
            expected.update({"agent_routes": ("table", _AGENT_ROUTE_TABLE),
                             "sqlite_autoindex_agent_routes_1": ("index", None)})
        if catalog != expected:
            _refuse()
        if (connection.execute("PRAGMA quick_check(1)").fetchall()[0][0] != "ok"
                or connection.execute("PRAGMA foreign_key_check").fetchone() is not None):
            _refuse()
        state = connection.execute("SELECT * FROM workspace_state").fetchall()
        if len(state) != 1 or state[0]["singleton"] != 1:
            _refuse()
        selected = state[0]["selected_conversation_id"]
        if selected is not None:
            _identifier(selected)
        for row in connection.execute("SELECT * FROM conversations"):
            _valid_row(row)
        if "conversation_agents" in catalog:
            for row in connection.execute("SELECT * FROM conversation_agents"):
                _identifier(row["conversation_id"])
                if type(row["agent_id"]) is not str or not _AGENT.fullmatch(row["agent_id"]):
                    _refuse()
        if "conversation_routes" in catalog:
            for row in connection.execute("SELECT * FROM conversation_routes"):
                _identifier(row["conversation_id"])
                if (type(row["destination"]) is not str
                        or not re.fullmatch("[0-9a-f]{64}", row["destination"])):
                    _refuse()
        if "agent_routes" in catalog:
            for row in connection.execute("SELECT * FROM agent_routes"):
                if (type(row["agent_id"]) is not str or not _AGENT.fullmatch(row["agent_id"])
                        or type(row["destination"]) is not str
                        or not re.fullmatch("[0-9a-f]{64}", row["destination"])):
                    _refuse()
        initialized = state[0]["core_initialized"]
        retained_identities = state[0]["core_file_identities"]
        if (type(initialized) is not int or initialized not in {0, 1}
                or (not initialized and retained_identities is not None)
                or (initialized and type(retained_identities) is not str)):
            _refuse()
        # Observe the normal Core factory only after both canonical stores have
        # been initialized. Persist just that fact, never records or their text.
        # Thereafter a stopped process cannot silently replace missing history
        # with empty databases on the next launch.
        stores = [self.runtime_dir / name for name in ("memory.db", "events.db")]
        present = [path.exists() for path in stores]
        if (any(present) and not all(present)) or (initialized and not all(present)):
            _refuse()
        if all(present):
            identities = []
            for path in stores:
                # Decimal strings preserve Windows' potentially 128-bit file
                # IDs without narrowing them to SQLite signed integer width.
                identities.append([str(value) for value in _kind(path, directory=False)])
                with path.open("rb") as stream:
                    if stream.read(16) != b"SQLite format 3\0":
                        _refuse()
            encoded = json.dumps(identities, ensure_ascii=True, separators=(",", ":"))
            if initialized and retained_identities != encoded:
                _refuse()
            if not initialized:
                connection.execute("UPDATE workspace_state SET core_initialized=1, "
                                   "core_file_identities=? WHERE singleton=1", (encoded,))

    def validate(self) -> None:
        """Fence paths, marking first complete Core initialization without reading messages."""
        with self._mutex:
            try:
                if self._closed or self._handle is None:
                    _refuse()
                _ancestors(self._path)
                if _kind(self._path, directory=True) != self._root_id:
                    _refuse()
                allowed = {_MARKER, _DATABASE, _LOCK, "core"}
                for child in self._path.iterdir():
                    if child.name not in allowed:
                        if child.name not in {_DATABASE + suffix for suffix in _TRANSIENT}:
                            _refuse()
                        try:
                            _kind(child, directory=False, allow_unlinked=True)
                        except FileNotFoundError:
                            pass
                for name, identity in self._files.items():
                    if _kind(self._path / name, directory=False) != identity:
                        _refuse()
                self._marker()
                self._runtime()
                with self._connection() as connection:
                    self._catalog(connection)
            except Exception:
                _refuse()

    def create(self, *, agent_id: str | None = None, destination: str | None = None) -> str:
        with self._mutex:
            try:
                if agent_id is not None and (type(agent_id) is not str
                                              or not _AGENT.fullmatch(agent_id)):
                    _refuse()
                self.validate()
                identifier = "conversation-" + uuid4().hex
                identity = _identity(identifier)
                stamp = datetime.now(UTC).isoformat()
                with self._connection() as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    connection.execute(
                        "INSERT INTO conversations (conversation_id,created_at,session_ref,"
                        "principal_ref,canonical_user_ref) VALUES (?,?,?,?,?)",
                        (identifier, stamp, identity.session_ref, identity.principal_ref,
                         identity.canonical_user_ref),
                    )
                    if destination is not None:
                        if not self._has_routes(connection):
                            connection.execute(_ROUTE_TABLE)
                        connection.execute("INSERT INTO conversation_routes VALUES (?,?)",
                                           (identifier, _route_key(identifier, destination)))
                    if agent_id is not None:
                        if connection.execute("SELECT 1 FROM sqlite_master WHERE "
                                              "name='conversation_agents'").fetchone() is None:
                            connection.execute(_AGENT_TABLE)
                        connection.execute("INSERT INTO conversation_agents VALUES (?,?)",
                                           (identifier, agent_id))
                    connection.execute("UPDATE workspace_state SET selected_conversation_id=? "
                                       "WHERE singleton=1", (identifier,))
                return identifier
            except Exception:
                _refuse()

    @staticmethod
    def _has_routes(connection):
        return connection.execute("SELECT 1 FROM sqlite_master WHERE "
                                  "name='conversation_routes'").fetchone() is not None

    def matches_destination(self, conversation_id, destination, *, allow_legacy=False):
        """Chat profiles cannot adopt histories with no proven destination."""
        with self._mutex:
            self.identity(conversation_id)
            with self._connection() as connection:
                row = None
                if self._has_routes(connection):
                    row = connection.execute(
                        "SELECT destination FROM conversation_routes WHERE conversation_id=?",
                        (conversation_id,),
                    ).fetchone()
                if row is None:
                    return allow_legacy is True
                return row[0] == _route_key(conversation_id, destination)

    @staticmethod
    def _has_agent_routes(connection):
        return connection.execute("SELECT 1 FROM sqlite_master WHERE "
                                  "name='agent_routes'").fetchone() is not None

    def bind_agent_destination(self, agent_id: str, destination: str) -> None:
        """Pin once at agent creation, never adopt an existing conversation."""
        with self._mutex:
            try:
                key = _agent_route_key(agent_id, destination)
                self.validate()
                with self._connection() as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    if (connection.execute("SELECT 1 FROM sqlite_master WHERE "
                                           "name='conversation_agents'").fetchone() is not None
                            and connection.execute("SELECT 1 FROM conversation_agents "
                                                   "WHERE agent_id=?", (agent_id,)).fetchone()):
                        _refuse()
                    if not self._has_agent_routes(connection):
                        connection.execute(_AGENT_ROUTE_TABLE)
                    connection.execute("INSERT INTO agent_routes VALUES (?,?)", (agent_id, key))
            except Exception:
                _refuse()

    def agent_destination_matches(self, agent_id: str, destination: str) -> bool:
        """Missing pins never authorize a destination or acquire one on read."""
        with self._mutex:
            try:
                key = _agent_route_key(agent_id, destination)
                self.validate()
                with self._connection() as connection:
                    if not self._has_agent_routes(connection):
                        return False
                    row = connection.execute("SELECT destination FROM agent_routes "
                                             "WHERE agent_id=?", (agent_id,)).fetchone()
                    return row is not None and row[0] == key
            except Exception:
                _refuse()

    def agent_id(self, conversation_id: str) -> str | None:
        """Return only affinity; the canonical agent registry resolves authority."""
        with self._mutex:
            try:
                self.identity(conversation_id)
                with self._connection() as connection:
                    if connection.execute("SELECT 1 FROM sqlite_master WHERE "
                                          "name='conversation_agents'").fetchone() is None:
                        return None
                    row = connection.execute("SELECT agent_id FROM conversation_agents "
                                             "WHERE conversation_id=?",
                                             (conversation_id,)).fetchone()
                    return row[0] if row is not None else None
            except Exception:
                _refuse()

    def select(self, conversation_id: str) -> None:
        with self._mutex:
            try:
                self.identity(conversation_id)
                with self._connection() as connection:
                    connection.execute("UPDATE workspace_state SET selected_conversation_id=? "
                                       "WHERE singleton=1", (conversation_id,))
            except Exception:
                _refuse()

    def selected_id(self) -> str | None:
        with self._mutex:
            try:
                self.validate()
                with self._connection() as connection:
                    return connection.execute("SELECT selected_conversation_id FROM "
                                              "workspace_state WHERE singleton=1").fetchone()[0]
            except Exception:
                _refuse()

    def selected_identity(self) -> SessionIdentity | None:
        """One fresh workspace check and one selection snapshot per ticket poll."""
        return self.selected_binding()[1]

    def selected_binding(self):
        """Read selection, canonical identity and optional affinity in one fresh snapshot."""
        with self._mutex:
            try:
                self.validate()
                with self._connection() as connection:
                    connection.execute("BEGIN")
                    row = connection.execute(
                        "SELECT s.selected_conversation_id, c.* FROM workspace_state s "
                        "LEFT JOIN conversations c ON c.conversation_id=s.selected_conversation_id "
                        "WHERE s.singleton=1"
                    ).fetchone()
                    if row["selected_conversation_id"] is None:
                        return None, None, None
                    selected = row["selected_conversation_id"]
                    canonical = _valid_row(row)
                    agent = None
                    if connection.execute("SELECT 1 FROM sqlite_master WHERE "
                                          "name='conversation_agents'").fetchone():
                        agent = connection.execute(
                            "SELECT agent_id FROM conversation_agents WHERE conversation_id=?",
                            (selected,),
                        ).fetchone()
                    return selected, canonical, agent[0] if agent else None
            except Exception:
                _refuse()

    def identity(self, conversation_id: str) -> SessionIdentity:
        with self._mutex:
            try:
                _identifier(conversation_id)
                self.validate()
                with self._connection() as connection:
                    row = connection.execute("SELECT * FROM conversations WHERE conversation_id=?",
                                             (conversation_id,)).fetchone()
                    if row is None:
                        _refuse()
                    return _valid_row(row)
            except Exception:
                _refuse()

    def list_page(self, before: str | None = None) -> dict:
        with self._mutex:
            try:
                if before is not None and (type(before) is not str
                        or not _CURSOR.fullmatch(before) or int(before) > 2**63 - 1):
                    _refuse()
                self.validate()
                with self._connection() as connection:
                    selected = connection.execute("SELECT selected_conversation_id FROM "
                                                  "workspace_state WHERE singleton=1").fetchone()[0]
                    rows = connection.execute(
                        "SELECT * FROM conversations WHERE (? IS NULL OR seq < ?) "
                        "ORDER BY seq DESC LIMIT 21", (before, int(before) if before else None),
                    ).fetchall()
                for row in rows:
                    _valid_row(row)
                return {"schema_version": "jarvis-local-conversation-list-v1",
                        "selected_conversation_id": selected,
                        "conversations": [{"conversation_id": row["conversation_id"],
                                           "created_at": row["created_at"]} for row in rows[:20]],
                        "next_cursor": str(rows[19]["seq"]) if len(rows) == 21 else None}
            except Exception:
                _refuse()

    def close(self) -> None:
        with self._mutex:
            self._closed = True
            handle, self._handle = self._handle, None
            if handle is None:
                return
            # Closing the descriptor also releases the OS lock, including after
            # process termination. The harmless lock file itself is retained.
            handle.close()
