"""Filters must not admit or invalidate a pending conversation."""
import pytest
from test_durable_conversation_service import identity
from test_web_group_chat_flow import open_service, roster

from apps.jarvis_api.contracts import LocalWebRejected


def test_interruption_listing_respects_issued_ticket_and_empty_room(tmp_path):
    service, profile, peer = open_service(tmp_path)
    owner = identity("a")
    try:
        _, _, group = roster(service, owner)
        group_id = group["group_id"]
        before = service.group_chat(owner, group_id)
        assert service.group_interruptions(owner, group_id) == {
            **before, "schema_version": "jarvis-group-interruptions-v1",
        }
        assert service.group_chat(owner, group_id) == before
        service.conversation_create(owner)
        service.issue_dialogue_ticket(owner, consent=True)
        pending = service.current_ticket(owner)
        with pytest.raises(LocalWebRejected, match="analysis_busy"):
            service.group_interruptions(owner, group_id)
        assert pending is not None and service.current_ticket(owner) == pending
        assert profile.application_turns_reserved == 0 and peer.payloads == []
    finally:
        service.close()
