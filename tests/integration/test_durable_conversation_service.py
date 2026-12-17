"""Restart a real canonical Core/store, never replay tickets or invoke a model."""

from unittest.mock import Mock

import pytest
from test_local_dialogue_tools_web import FOLLOW, GREETING, QUERY, configured

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import LocalWebRejected, SessionIdentity
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration


def identity(letter):
    return SessionIdentity("session://web-live/" + letter * 32,
                           "operator://web-live/" + letter * 32,
                           "user://web-live/" + letter * 32)


def open_service(root, *, maximum=6):
    workspace = ConversationWorkspace(root / "workspace", authorized=True)
    unused, profile, peer, _ = configured(root / "profile", maximum=maximum)
    unused.close()
    service = AnalysisService(workspace.runtime_dir, conversation_profile=profile,
                              conversation_workspace=workspace)
    return service, profile, peer


def ask(service, owner, query):
    ticket = service.issue_dialogue_ticket(owner, consent=True)["ticket"]
    service.submit_dialogue(owner, ticket, query, consent=True)
    service._worker.join(5)
    value = service.get_result(owner, ticket)
    assert value["status"] == "completed", value
    return ticket, value["result"]


def test_ticket_poll_checks_fresh_workspace_once_and_fences_switch(tmp_path, monkeypatch):
    service, _, peer = open_service(tmp_path)
    owner = identity("a")
    try:
        workspace = service._workspace
        assert workspace.selected_identity() is None
        ticket, result = ask(service, owner, GREETING)
        validate = Mock(wraps=workspace.validate)
        monkeypatch.setattr(workspace, "validate", validate)
        assert service.get_result(owner, ticket)["result"] == result
        validate.assert_called_once_with()
        service.conversation_create(owner)
        validate.reset_mock()
        with pytest.raises(LocalWebRejected, match="analysis_ticket_refused"):
            service.get_result(owner, ticket)
        validate.assert_called_once_with()
        validate.side_effect = ValueError
        with pytest.raises(LocalWebRejected, match="conversation_history_unavailable"):
            service.get_result(owner, ticket)
        assert len(peer.payloads) == 1
    finally:
        service.close()


def test_restart_preserves_tools_memory_and_archives_without_replaying(tmp_path):
    first, profile, peer = open_service(tmp_path)
    owner = identity("a")
    try:
        greeting_ticket, greeting = ask(first, owner, GREETING)
        conversation = first.conversation_list(owner)["selected_conversation_id"]
        _, report = ask(first, owner, QUERY)
        assert report["dialogue_tools_observation_count"] == 2
        assert profile.application_turns_reserved == len(peer.payloads) == 4
        selected = first._workspace.identity(conversation)
        original = first._core.memory_service.repository.fetch_recent_turns(
            selected.session_ref, 100,
        )
        assert len(original) == 2
        page = first.conversation_turns(owner, conversation)
        assert [row["result"]["query"] for row in page["turns"]] == [GREETING, QUERY]
        assert page["turns"][0]["request_ref"] == greeting_ticket
        assert page["turns"][0]["result"]["response_text"] == greeting["response_text"]
        assert profile.application_turns_reserved == 4
    finally:
        first.close()
    second, next_profile, next_peer = open_service(tmp_path)
    fresh_owner = identity("b")
    try:
        assert second.current_ticket(fresh_owner) is None
        assert second.conversation_list(fresh_owner)["selected_conversation_id"] == conversation
        archive = second.conversation_turns(fresh_owner, conversation)
        assert archive == page
        assert next_profile.application_turns_reserved == 0 and next_peer.payloads == []
        with pytest.raises(LocalWebRejected, match="analysis_ticket_refused"):
            second.get_result(fresh_owner, greeting_ticket)
        _, remembered = ask(second, fresh_owner, FOLLOW)
        assert GREETING in dialogue_tools_narration(remembered)
        assert next_profile.application_turns_reserved == len(next_peer.payloads) == 1
        rows = second._core.memory_service.repository.fetch_recent_turns(selected.session_ref, 100)
        assert rows[:2] == original and len(rows) == 3
    finally:
        second.close()


def test_conversation_selection_isolates_memory_and_denies_issued_ticket_switch(tmp_path):
    service, _, peer = open_service(tmp_path)
    owner = identity("a")
    try:
        ask(service, owner, GREETING)
        first = service.conversation_list(owner)["selected_conversation_id"]
        second = service.conversation_create(owner)["conversation_id"]
        assert second != first
        assert service.conversation_turns(owner, second)["turns"] == []
        _, answer = ask(service, owner, FOLLOW)
        assert "não sei" in dialogue_tools_narration(answer).lower()
        assert peer.payloads[-1]["conversation_recall"]["records"] == []
        service.conversation_select(owner, first)
        ticket = service.issue_dialogue_ticket(owner, consent=True)["ticket"]
        with pytest.raises(LocalWebRejected, match="analysis_busy"):
            service.conversation_select(owner, second)
        with pytest.raises(LocalWebRejected, match="analysis_busy"):
            service.conversation_create(owner)
        service.submit_dialogue(owner, ticket, FOLLOW, consent=True)
        service._worker.join(5)
        assert service.get_result(owner, ticket)["status"] == "completed"
        with pytest.raises(LocalWebRejected, match="conversation_history_refused"):
            service.conversation_turns(owner, second)
    finally:
        service.close()


def test_history_disabled_does_not_reopen_an_arbitrary_store(tmp_path):
    service = AnalysisService(tmp_path / "fresh")
    try:
        assert service.history_enabled is False
        with pytest.raises(LocalWebRejected, match="conversation_history_disabled"):
            service.conversation_list(identity("a"))
        assert not service.runtime_dir.exists()
    finally:
        service.close()


def test_bound_personal_ticket_does_not_rescan_per_affinity_field(tmp_path, monkeypatch):
    service, _, _ = open_service(tmp_path)
    owner = identity("a")
    try:
        current = service.conversation_create(owner)["conversation_id"]
        workspace = service._workspace
        validate = workspace.validate
        checks = []

        def counted():
            checks.append(True)
            return validate()

        monkeypatch.setattr(workspace, "validate", counted)
        issued = service.issue_bound_ticket(owner, "dialogue", expected_conversation_id=current,
                                            consent=True)
        assert 1 <= len(checks) <= 4
        assert service._tickets[issued["ticket"]].canonical_identity == workspace.identity(current)
    finally:
        service.close()


def test_stale_selection_cannot_redirect_a_new_question_after_uncertain_navigation(tmp_path):
    service, profile, peer = open_service(tmp_path)
    owner = identity("a")
    try:
        first = service.conversation_create(owner)["conversation_id"]
        second = service.conversation_create(owner)["conversation_id"]
        # The select committed even if the browser lost the acknowledgement.
        with pytest.raises(LocalWebRejected, match="conversation_history_refused"):
            service.issue_bound_ticket(owner, "dialogue", expected_conversation_id=first,
                                       consent=True)
        assert profile.application_turns_reserved == 0 and peer.payloads == []
        assert service._tickets == {} and service._core is None
        ticket = service.issue_bound_ticket(owner, "dialogue", expected_conversation_id=second,
                                            consent=True)["ticket"]
        with pytest.raises(LocalWebRejected, match="analysis_busy"):
            service.conversation_select(owner, first)
        assert service._tickets[ticket].canonical_identity == service._workspace.identity(second)
    finally:
        service.close()
