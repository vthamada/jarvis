"""Exercise schema startup against real SQLite, including interrupted initialization."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier, Event

import memory_service.repository as memory_repository
import pytest
from memory_service.repository import SqliteMemoryRepository

from shared.sqlite_connection import ClosingSqliteConnection


def _connect(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path, factory=ClosingSqliteConnection)


def _catalog(path: Path) -> list[tuple[str, str, str]]:
    with _connect(path) as connection:
        return connection.execute(
            "SELECT type, name, sql FROM sqlite_master ORDER BY type, name"
        ).fetchall()


def _legacy_database(path: Path) -> None:
    with _connect(path) as connection:
        connection.execute(
            """
            CREATE TABLE interaction_turns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                mission_id TEXT,
                user_id TEXT,
                request_content TEXT NOT NULL,
                intent TEXT NOT NULL,
                response_text TEXT NOT NULL,
                timestamp TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """INSERT INTO interaction_turns
            (session_id, request_content, intent, response_text, timestamp)
            VALUES (?, ?, ?, ?, ?)""",
            ("synthetic-session", "Keep my context", "test", "Context kept", "2026-01-01"),
        )


@pytest.mark.parametrize("denied_table", ["continuity_checkpoints", "mission_states"])
def test_failed_schema_creation_rolls_back_and_can_restart(tmp_path, monkeypatch, denied_table):
    path = tmp_path / "memory.db"
    native_connect = memory_repository.sqlite_connect

    def deny_table(*args, **kwargs):
        connection = native_connect(*args, **kwargs)

        def authorize(action, name, _detail, _database, _source):
            if action == sqlite3.SQLITE_CREATE_TABLE and name == denied_table:
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        connection.set_authorizer(authorize)
        return connection

    with monkeypatch.context() as patch:
        patch.setattr(memory_repository, "sqlite_connect", deny_table)
        with pytest.raises(sqlite3.DatabaseError, match="not authorized"):
            SqliteMemoryRepository(path)

    assert _catalog(path) == []
    SqliteMemoryRepository(path)
    with _connect(path) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert connection.execute("SELECT count(*) FROM mission_states").fetchone() == (0,)


def test_failed_legacy_migration_preserves_schema_and_history(tmp_path, monkeypatch):
    path = tmp_path / "memory.db"
    _legacy_database(path)
    original_catalog = _catalog(path)
    with _connect(path) as connection:
        original_rows = connection.execute("SELECT * FROM interaction_turns").fetchall()
    native_ensure_column = SqliteMemoryRepository._ensure_column

    def fail_after_migration(self, connection, table, column, definition):
        native_ensure_column(self, connection, table, column, definition)
        if table == "interaction_turns" and column == "plan_summary":
            assert "plan_summary" in {
                row[1] for row in connection.execute("PRAGMA table_info(interaction_turns)")
            }
            raise RuntimeError("injected failure after real ALTER TABLE")

    with monkeypatch.context() as patch:
        patch.setattr(SqliteMemoryRepository, "_ensure_column", fail_after_migration)
        with pytest.raises(RuntimeError, match="injected failure"):
            SqliteMemoryRepository(path)

    assert _catalog(path) == original_catalog
    with _connect(path) as connection:
        assert connection.execute("SELECT * FROM interaction_turns").fetchall() == original_rows

    SqliteMemoryRepository(path)
    first_catalog = _catalog(path)
    SqliteMemoryRepository(path)
    assert _catalog(path) == first_catalog
    with _connect(path) as connection:
        assert connection.execute(
            "SELECT session_id, request_content, response_text, plan_summary FROM interaction_turns"
        ).fetchall() == [("synthetic-session", "Keep my context", "Context kept", None)]


def test_schema_uses_one_transaction_and_preserves_append_only_guards(tmp_path, monkeypatch):
    path = tmp_path / "memory.db"
    native_connect = memory_repository.sqlite_connect
    statements = []

    def trace_connect(*args, **kwargs):
        connection = native_connect(*args, **kwargs)
        connection.set_trace_callback(
            lambda sql: statements.append((sql.strip().upper(), connection.in_transaction))
        )
        return connection

    monkeypatch.setattr(memory_repository, "sqlite_connect", trace_connect)
    SqliteMemoryRepository(path)

    ddl = [(sql, active) for sql, active in statements if sql.startswith(("CREATE ", "ALTER "))]
    assert ddl
    assert all(active for _sql, active in ddl)
    assert sum(sql.startswith("BEGIN") for sql, _active in statements) == 1
    assert sum(sql == "COMMIT" for sql, _active in statements) == 1
    with _connect(path) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        connection.execute(
            "INSERT INTO runtime_request_claims VALUES (?, ?, ?)",
            ("synthetic-request", "synthetic-session", "2026-01-01"),
        )
    for mutation in (
        "UPDATE runtime_request_claims SET session_id = 'other'",
        "DELETE FROM runtime_request_claims",
    ):
        with _connect(path) as connection:
            with pytest.raises(sqlite3.IntegrityError, match="append-only"):
                connection.execute(mutation)
    with _connect(path) as connection:
        assert connection.execute("SELECT count(*) FROM runtime_request_claims").fetchone() == (1,)


def test_reader_cannot_observe_partially_created_schema(tmp_path, monkeypatch):
    path = tmp_path / "memory.db"
    native_connect = memory_repository.sqlite_connect
    first_table_created = Event()
    release_initializer = Event()

    def paused_connect(*args, **kwargs):
        connection = native_connect(*args, **kwargs)

        def authorize(action, name, _detail, _database, _source):
            if action == sqlite3.SQLITE_CREATE_INDEX and name == (
                "idx_interaction_turns_session_timestamp"
            ):
                first_table_created.set()
                if not release_initializer.wait(timeout=10):
                    return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        connection.set_authorizer(authorize)
        return connection

    monkeypatch.setattr(memory_repository, "sqlite_connect", paused_connect)
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(SqliteMemoryRepository, path)
        try:
            assert first_table_created.wait(timeout=10)
            assert _catalog(path) == []
        finally:
            release_initializer.set()
        future.result(timeout=10)
    assert any(name == "mission_states" for _kind, name, _sql in _catalog(path))


def test_concurrent_initializers_finish_with_the_same_complete_schema(tmp_path):
    path = tmp_path / "memory.db"
    start = Barrier(2, timeout=10)

    def initialize():
        start.wait()
        return SqliteMemoryRepository(path)

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(initialize) for _ in range(2)]
        repositories = [future.result(timeout=15) for future in futures]
    assert all(repository.database_path == path for repository in repositories)
    with _connect(path) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert connection.execute("SELECT count(*) FROM mission_states").fetchone() == (0,)


def test_busy_writer_fails_without_touching_existing_history(tmp_path, monkeypatch):
    path = tmp_path / "memory.db"
    _legacy_database(path)
    original_catalog = _catalog(path)
    native_connect = memory_repository.sqlite_connect

    def no_wait_connect(*args, **kwargs):
        # Test-only contention bound; production retains SQLite's normal timeout.
        return native_connect(*args, **kwargs, timeout=0)

    monkeypatch.setattr(memory_repository, "sqlite_connect", no_wait_connect)
    with _connect(path) as writer:
        writer.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            SqliteMemoryRepository(path)
        assert _catalog(path) == original_catalog
    with _connect(path) as connection:
        assert connection.execute("SELECT request_content FROM interaction_turns").fetchall() == [
            ("Keep my context",)
        ]
