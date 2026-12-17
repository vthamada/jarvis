"""Metadata-only destination pins. No Core, credentials or inference."""

import hashlib
import sqlite3
from contextlib import closing

import pytest

from apps.jarvis_api.conversation_workspace import ConversationWorkspace

AGENT = "agent-" + "a" * 32
SECOND = "agent-" + "b" * 32
ROUTE = "codex-native:" + "12345678" * 8
OTHER = "codex-native:" + "87654321" * 8
REFUSED = "conversation_workspace_refused"


def test_insert_only_per_agent_pins_survive_restart_without_account_text(tmp_path):
    path = tmp_path / "owned"
    with closing(ConversationWorkspace(path, authorized=True)) as workspace:
        workspace.bind_agent_destination(AGENT, ROUTE)
        for destination in (ROUTE, OTHER, "ollama-qwen"):
            with pytest.raises(ValueError, match=REFUSED):
                workspace.bind_agent_destination(AGENT, destination)
        assert not workspace.agent_destination_matches(SECOND, ROUTE)
        workspace.bind_agent_destination(SECOND, ROUTE)
        assert workspace.selected_id() is None
        conversation = workspace.create(agent_id=AGENT)
    with pytest.raises(ValueError, match=REFUSED):
        workspace.agent_destination_matches(AGENT, ROUTE)
    db = path / "conversations.sqlite3"
    assert ROUTE.split(":")[1].encode() not in db.read_bytes()
    with closing(sqlite3.connect(db)) as connection:
        rows = dict(connection.execute("SELECT agent_id,destination FROM agent_routes"))
        assert rows == {key: hashlib.sha256(f"{key}:{ROUTE}".encode("ascii")).hexdigest()
                        for key in (AGENT, SECOND)}
    with closing(ConversationWorkspace(path, authorized=True)) as reopened:
        assert reopened.agent_destination_matches(AGENT, ROUTE)
        assert not reopened.agent_destination_matches(AGENT, OTHER)
        assert not reopened.agent_destination_matches(AGENT, "ollama-qwen")
        assert reopened.agent_destination_matches(SECOND, ROUTE)
        assert reopened.selected_id() == conversation


def test_legacy_conversation_neither_adopted_nor_backfilled(tmp_path):
    path = tmp_path / "owned"
    db = path / "conversations.sqlite3"
    with closing(ConversationWorkspace(path, authorized=True)) as workspace:
        legacy = workspace.create(agent_id=AGENT, destination=ROUTE)
    before = db.read_bytes()
    with closing(ConversationWorkspace(path, authorized=True)) as workspace:
        assert workspace.matches_destination(legacy, ROUTE)
        assert not workspace.agent_destination_matches(AGENT, ROUTE)
        with pytest.raises(ValueError, match=REFUSED):
            workspace.bind_agent_destination(AGENT, ROUTE)
        assert before == db.read_bytes()
        workspace.bind_agent_destination(SECOND, "ollama-qwen")
        assert workspace.agent_destination_matches(SECOND, "ollama-qwen")
        assert not workspace.agent_destination_matches(AGENT, ROUTE)
        assert workspace.agent_id(legacy) == AGENT
        assert workspace.selected_id() == legacy


@pytest.mark.parametrize(("agent", "route"), [
    (None, ROUTE), ("agent-" + "A" * 32, ROUTE), (AGENT + "\n", ROUTE), (AGENT[:-1], ROUTE),
    (AGENT, None), (AGENT, False), (AGENT, ""), (AGENT, " x"), (AGENT, "\x00"),
    (AGENT, "á"), (AGENT, "a" * 161),
])
def test_invalid_binding_never_changes_workspace(tmp_path, agent, route):
    path = tmp_path / "owned"
    db = path / "conversations.sqlite3"
    with closing(ConversationWorkspace(path, authorized=True)) as workspace:
        before = db.read_bytes()
        for method in (workspace.bind_agent_destination, workspace.agent_destination_matches):
            with pytest.raises(ValueError, match=REFUSED):
                method(agent, route)
        assert before == db.read_bytes()


@pytest.mark.parametrize("mutation", [
    "UPDATE agent_routes SET agent_id='other'",
    "UPDATE agent_routes SET destination='plain'",
    "ALTER TABLE agent_routes ADD COLUMN foreign_data TEXT",
])
def test_reject_corrupt_optional_catalog_without_repair(tmp_path, mutation):
    path = tmp_path / "owned"
    with closing(ConversationWorkspace(path, authorized=True)) as workspace:
        workspace.bind_agent_destination(AGENT, ROUTE)
    db = path / "conversations.sqlite3"
    with closing(sqlite3.connect(db)) as connection, connection:
        connection.execute(mutation)
    before = db.read_bytes()
    with pytest.raises(ValueError, match=REFUSED):
        ConversationWorkspace(path, authorized=True)
    assert before == db.read_bytes()
