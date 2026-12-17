"""Owned metadata registry, restart binding and OS lifetime lock invariants."""

import json
import os
import sqlite3
import subprocess
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path
from types import SimpleNamespace

import pytest

from apps.jarvis_api.conversation_workspace import ConversationWorkspace


def open_workspace(path):
    return ConversationWorkspace(path, authorized=True)


def initialize_stores(workspace):
    for name in ("memory.db", "events.db"):
        connection = sqlite3.connect(workspace.runtime_dir / name)
        try:
            connection.execute("CREATE TABLE synthetic (value TEXT)")
            connection.execute("INSERT INTO synthetic VALUES ('preserve canonical bytes')")
            connection.commit()
        finally:
            connection.close()


def test_restart_preserves_selection_identity_and_does_not_store_messages(tmp_path):
    path = tmp_path / "owned"
    first = open_workspace(path)
    a, b = first.create(), first.create()
    identities = [first.identity(a), first.identity(b)]
    first.select(a)
    first.validate()
    assert first.selected_id() == a
    assert first.runtime_dir == path / "core"
    first.close()
    first.close()
    second = open_workspace(path)
    try:
        assert second.selected_id() == a
        assert [second.identity(a), second.identity(b)] == identities
        page = second.list_page()
        assert set(page) == {"schema_version", "selected_conversation_id", "conversations",
                             "next_cursor"}
        assert page["schema_version"] == "jarvis-local-conversation-list-v1"
        assert [row["conversation_id"] for row in page["conversations"]] == [b, a]
        assert all(set(row) == {"conversation_id", "created_at"}
                   for row in page["conversations"])
        assert page["next_cursor"] is None
        with pytest.raises(FrozenInstanceError):
            identities[0].session_ref = identities[1].session_ref
        db = next(path.glob("*.sqlite3"))
        with sqlite3.connect(db) as connection:
            names = [row[1] for row in connection.execute("PRAGMA table_info(conversations)")]
        assert not set(names) & {"query", "response_text", "token", "csrf", "profile", "history"}
    finally:
        second.close()


def test_all_conversations_remain_navigable_across_pages_and_restart(tmp_path):
    path = tmp_path / "owned"
    workspace = open_workspace(path)
    created = [workspace.create() for _ in range(45)]
    workspace.close()
    workspace = open_workspace(path)
    try:
        found, cursor, sizes = [], None, []
        while True:
            page = workspace.list_page(before=cursor)
            rows = page["conversations"]
            found.extend(row["conversation_id"] for row in rows)
            sizes.append(len(rows))
            cursor = page["next_cursor"]
            if cursor is None:
                break
        assert sizes == [20, 20, 5]
        assert found == list(reversed(created))
        assert workspace.identity(created[0]).session_ref.endswith(created[0][-32:])
    finally:
        workspace.close()


@pytest.mark.parametrize("authorized", [False, None, 1, "true"])
def test_missing_authority_never_creates_workspace(tmp_path, authorized):
    target = tmp_path / "missing"
    with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
        ConversationWorkspace(target, authorized=authorized)
    assert not target.exists()


def test_foreign_nonempty_directory_is_never_adopted_or_changed(tmp_path):
    path = tmp_path / "legacy"
    path.mkdir()
    original = path / "memory.db"
    original.write_bytes(b"legacy private bytes")
    with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
        open_workspace(path)
    assert list(path.iterdir()) == [original]
    assert original.read_bytes() == b"legacy private bytes"


def test_second_owner_is_refused_and_close_releases_lock(tmp_path):
    path = tmp_path / "owned"
    first = open_workspace(path)
    try:
        with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
            open_workspace(path)
    finally:
        first.close()
    reopened = open_workspace(path)
    reopened.close()


def test_crashed_process_releases_os_lock_without_deleting_registry(tmp_path):
    path = tmp_path / "owned"
    root = Path(__file__).resolve().parents[2]
    script = (
        "import os,sys; from pathlib import Path; "
        "from apps.jarvis_api.conversation_workspace import ConversationWorkspace; "
        "w=ConversationWorkspace(Path(sys.argv[1]), authorized=True); "
        "print(w.create(),flush=True); sys.stdin.readline(); os._exit(7)"
    )
    child = subprocess.Popen([sys.executable, "-B", "-u", "-c", script, str(path)],
                             cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True)
    try:
        identifier = child.stdout.readline().strip()
        assert identifier.startswith("conversation-")
        with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
            open_workspace(path)
        child.communicate("exit\n", timeout=10)
        assert child.returncode == 7
        reopened = open_workspace(path)
        try:
            assert reopened.selected_id() == identifier
        finally:
            reopened.close()
    finally:
        if child.poll() is None:
            child.kill()
        child.communicate(timeout=10)


@pytest.mark.parametrize("identifier", [None, "", "../core", "conversation-" + "A" * 32,
                                       "conversation-" + "a" * 31, ["x"]])
def test_forged_identity_or_selection_is_refused(tmp_path, identifier):
    workspace = open_workspace(tmp_path / "owned")
    try:
        selected = workspace.create()
        for operation in (workspace.identity, workspace.select):
            with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
                operation(identifier)
        assert workspace.selected_id() == selected
    finally:
        workspace.close()


@pytest.mark.parametrize("cursor", [0, "0", "-1", "+1", "01", "1.0", "1\n", "",
                                   "9" * 21, "18446744073709551615", ["1"]])
def test_invalid_pagination_cursor_is_refused(tmp_path, cursor):
    workspace = open_workspace(tmp_path / "owned")
    try:
        with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
            workspace.list_page(before=cursor)
    finally:
        workspace.close()


@pytest.mark.parametrize("mutation", ["identity", "selected", "schema", "version", "bytes"])
def test_corrupted_registry_is_refused_without_replacing_it(tmp_path, mutation):
    path = tmp_path / "owned"
    workspace = open_workspace(path)
    workspace.create()
    workspace.close()
    db = next(path.glob("*.sqlite3"))
    if mutation == "bytes":
        db.write_bytes(b"not a registry")
    else:
        with sqlite3.connect(db) as connection:
            if mutation == "identity":
                connection.execute("UPDATE conversations SET session_ref=?",
                                   ("session://web-live/" + "a" * 32,))
            elif mutation == "selected":
                connection.execute("UPDATE workspace_state SET selected_conversation_id=?",
                                   ("conversation-" + "b" * 32,))
            elif mutation == "schema":
                connection.execute("CREATE TABLE injected (value TEXT)")
            else:
                connection.execute("PRAGMA user_version=2")
    before = db.read_bytes()
    with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
        open_workspace(path)
    assert db.read_bytes() == before


def test_registry_hardlink_is_not_opened(tmp_path):
    path = tmp_path / "owned"
    workspace = open_workspace(path)
    workspace.close()
    db = next(path.glob("*.sqlite3"))
    alias = tmp_path / "alias"
    try:
        os.link(db, alias)
    except OSError as error:
        pytest.skip(f"hardlinks unavailable: {type(error).__name__}")
    with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
        open_workspace(path)


def test_marker_schema_is_exact_and_unknown_metadata_is_not_adopted(tmp_path):
    path = tmp_path / "owned"
    workspace = open_workspace(path)
    workspace.close()
    marker = next(path.glob("*.json"))
    payload = json.loads(marker.read_text(encoding="utf-8"))
    payload["operator_authenticated"] = True
    marker.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
        open_workspace(path)


def test_validate_refuses_observed_runtime_substitution_and_preserves_original(tmp_path):
    path = tmp_path / "owned"
    workspace = open_workspace(path)
    original = workspace.runtime_dir / "memory.db"
    initialize_stores(workspace)
    before = original.read_bytes()
    workspace.validate()
    retained = tmp_path / "original-kept.db"
    original.rename(retained)
    original.write_bytes(b"replacement")
    try:
        with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
            workspace.validate()
        assert retained.read_bytes() == before
    finally:
        workspace.close()


@pytest.mark.parametrize("missing", [("memory.db",), ("events.db",), ("memory.db", "events.db")])
def test_restart_refuses_missing_initialized_stores_without_recreating_them(tmp_path, missing):
    path = tmp_path / "owned"
    workspace = open_workspace(path)
    identifier = workspace.create()
    initialize_stores(workspace)
    workspace.validate()
    workspace.close()
    # Move to a retained backup rather than destroy even synthetic history.
    for name in missing:
        (path / "core" / name).rename(tmp_path / (name + ".kept"))
    before = {name.name: name.read_bytes() for name in (path / "core").iterdir()}
    with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
        open_workspace(path)
    assert {name.name: name.read_bytes() for name in (path / "core").iterdir()} == before
    for name in missing:
        (tmp_path / (name + ".kept")).rename(path / "core" / name)
    restored = open_workspace(path)
    try:
        assert restored.selected_id() == identifier
    finally:
        restored.close()


def test_interrupted_first_core_initialization_is_refused_not_completed_silently(tmp_path):
    path = tmp_path / "owned"
    workspace = open_workspace(path)
    connection = sqlite3.connect(workspace.runtime_dir / "memory.db")
    connection.execute("CREATE TABLE synthetic (value TEXT)")
    connection.close()
    workspace.close()
    with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
        open_workspace(path)
    assert not (path / "core" / "events.db").exists()


@pytest.mark.parametrize("replaced", [("memory.db",), ("events.db",),
                                     ("memory.db", "events.db")])
def test_restart_refuses_even_valid_sqlite_substitutions_and_retains_original_files(
    tmp_path, replaced,
):
    path = tmp_path / "owned"
    workspace = open_workspace(path)
    selected = workspace.create()
    initialize_stores(workspace)
    workspace.validate()
    workspace.close()
    for name in replaced:
        (path / "core" / name).rename(tmp_path / (name + ".kept"))
        connection = sqlite3.connect(path / "core" / name)
        try:
            connection.execute("CREATE TABLE unrelated (value TEXT)")
            connection.commit()
        finally:
            connection.close()
    before = {name.name: name.read_bytes() for name in (path / "core").iterdir()}
    with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
        open_workspace(path)
    assert {name.name: name.read_bytes() for name in (path / "core").iterdir()} == before
    for name in replaced:
        (path / "core" / name).rename(tmp_path / (name + ".substitution-kept"))
        (tmp_path / (name + ".kept")).rename(path / "core" / name)
    restored = open_workspace(path)
    try:
        assert restored.selected_id() == selected
    finally:
        restored.close()


def test_closed_workspace_cannot_read_create_select_or_validate(tmp_path):
    workspace = open_workspace(tmp_path / "owned")
    identifier = workspace.create()
    workspace.close()
    for call in (workspace.validate, workspace.create, workspace.selected_id, workspace.list_page,
                 lambda: workspace.identity(identifier), lambda: workspace.select(identifier)):
        with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
            call()


@pytest.mark.parametrize("suffix", ["-journal", "-wal", "-shm"])
def test_canonical_sidecar_disappearing_during_scan_does_not_refuse_workspace(
    tmp_path, monkeypatch, suffix,
):
    workspace = open_workspace(tmp_path / "owned")
    initialize_stores(workspace)
    workspace.validate()
    sidecar = workspace.runtime_dir / ("memory.db" + suffix)
    sidecar.write_bytes(b"synthetic sidecar")
    native_stat = Path.lstat

    def vanished(path, *args, **kwargs):
        if path == sidecar:
            raise FileNotFoundError("synthetic commit unlinked sidecar")
        return native_stat(path, *args, **kwargs)

    try:
        monkeypatch.setattr(Path, "lstat", vanished)
        workspace.validate()
        assert workspace.selected_id() is None
    finally:
        workspace.close()


@pytest.mark.parametrize("filename", ["core/memory.db-journal", "core/events.db-wal",
                                     "core/events.db-shm", "conversations.sqlite3-journal"])
@pytest.mark.parametrize("links", [0, 2])
def test_only_known_unlinking_sqlite_sidecars_may_report_zero_links(
    tmp_path, monkeypatch, filename, links,
):
    workspace = open_workspace(tmp_path / "owned")
    initialize_stores(workspace)
    workspace.validate()
    sidecar = tmp_path / "owned" / filename
    sidecar.write_bytes(b"")
    native_stat = Path.lstat

    def changed_links(path, *args, **kwargs):
        info = native_stat(path, *args, **kwargs)
        if path == sidecar:
            return SimpleNamespace(st_mode=info.st_mode, st_nlink=links, st_dev=info.st_dev,
                                   st_ino=info.st_ino,
                                   st_file_attributes=getattr(info, "st_file_attributes", 0))
        return info

    try:
        monkeypatch.setattr(Path, "lstat", changed_links)
        if links == 0:
            workspace.validate()
        else:
            with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
                workspace.validate()
    finally:
        workspace.close()


def test_metadata_sidecar_disappearing_during_scan_is_not_a_corrupt_workspace(
    tmp_path, monkeypatch,
):
    workspace = open_workspace(tmp_path / "owned")
    sidecar = tmp_path / "owned" / "conversations.sqlite3-journal"
    sidecar.write_bytes(b"")
    native_stat = Path.lstat

    def vanished(path, *args, **kwargs):
        if path == sidecar:
            raise FileNotFoundError("synthetic metadata commit unlinked sidecar")
        return native_stat(path, *args, **kwargs)

    try:
        monkeypatch.setattr(Path, "lstat", vanished)
        workspace.validate()
    finally:
        workspace.close()


def test_journal_suffix_does_not_exempt_an_arbitrary_artifact_from_path_fences(
    tmp_path, monkeypatch,
):
    workspace = open_workspace(tmp_path / "owned")
    artifact = workspace.runtime_dir / "permanent-journal"
    artifact.write_bytes(b"not a SQLite sidecar")
    native_stat = Path.lstat

    def unlinked(path, *args, **kwargs):
        info = native_stat(path, *args, **kwargs)
        if path == artifact:
            return SimpleNamespace(st_mode=info.st_mode, st_nlink=0, st_dev=info.st_dev,
                                   st_ino=info.st_ino,
                                   st_file_attributes=getattr(info, "st_file_attributes", 0))
        return info

    try:
        monkeypatch.setattr(Path, "lstat", unlinked)
        with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
            workspace.validate()
    finally:
        workspace.close()


@pytest.mark.parametrize("unsafe", ["directory", "reparse"])
def test_zero_link_sidecar_exception_never_allows_directory_or_reparse(
    tmp_path, monkeypatch, unsafe,
):
    workspace = open_workspace(tmp_path / "owned")
    sidecar = workspace.runtime_dir / "events.db-journal"
    if unsafe == "directory":
        sidecar.mkdir()
    else:
        sidecar.write_bytes(b"")
    native_stat = Path.lstat

    def unsafe_info(path, *args, **kwargs):
        info = native_stat(path, *args, **kwargs)
        if path == sidecar:
            attributes = (getattr(info, "st_file_attributes", 0)
                          | (0x400 if unsafe == "reparse" else 0))
            return SimpleNamespace(st_mode=info.st_mode, st_nlink=0, st_dev=info.st_dev,
                                   st_ino=info.st_ino, st_file_attributes=attributes)
        return info

    try:
        monkeypatch.setattr(Path, "lstat", unsafe_info)
        with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
            workspace.validate()
    finally:
        workspace.close()


def test_core_junction_is_refused_without_touching_target(tmp_path):
    if os.name != "nt":
        pytest.skip("Windows junction boundary")
    target = tmp_path / "private-target"
    target.mkdir()
    protected = target / "keep.txt"
    protected.write_text("protected", encoding="utf-8")
    path = tmp_path / "owned"
    workspace = open_workspace(path)
    workspace.close()
    core = path / "core"
    core.rmdir()
    made = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(core), str(target)],
                          capture_output=True, text=True, timeout=5, check=False)
    if made.returncode:
        pytest.skip("junction creation unavailable")
    try:
        with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
            open_workspace(path)
        assert protected.read_text(encoding="utf-8") == "protected"
    finally:
        os.rmdir(core)
