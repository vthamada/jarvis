"""Agent affinity is metadata, not a duplicate transcript or provider registry."""

import sqlite3

import pytest

from apps.jarvis_api.conversation_workspace import ConversationWorkspace

AGENT = "agent-" + "a" * 32


def test_agent_binding_is_atomic_persistent_and_preserves_legacy_rows(tmp_path):
    path = tmp_path / "workspace"
    first = ConversationWorkspace(path, authorized=True)
    old = first.create()
    previous = first.list_page()
    chat = first.create(agent_id=AGENT)
    assert first.agent_id(old) is None
    assert first.agent_id(chat) == AGENT
    first.close()
    second = ConversationWorkspace(path, authorized=True)
    try:
        assert second.selected_id() == chat
        assert second.agent_id(chat) == AGENT
        assert second.agent_id(old) is None
        assert second.list_page()["conversations"][1:] == previous["conversations"]
        with sqlite3.connect(path / "conversations.sqlite3") as connection:
            rows = connection.execute("SELECT * FROM conversation_agents").fetchall()
        assert rows == [(chat, AGENT)]
    finally:
        second.close()


@pytest.mark.parametrize("invalid", ["", "default", "../agent", 1, True, "agent-" + "A" * 32])
def test_invalid_agent_never_changes_selected_conversation(tmp_path, invalid):
    workspace = ConversationWorkspace(tmp_path / "workspace", authorized=True)
    try:
        selected = workspace.create()
        with pytest.raises(ValueError, match="conversation_workspace_refused"):
            workspace.create(agent_id=invalid)
        assert workspace.selected_id() == selected
        assert len(workspace.list_page()["conversations"]) == 1
    finally:
        workspace.close()
