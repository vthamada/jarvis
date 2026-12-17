"""Root group messages: one admission across lost confirmations, even on restart."""

from hashlib import sha256

import pytest
from test_durable_conversation_service import identity
from test_group_chat_review_once import finished
from test_web_group_chat_flow import open_service, replies, roster

from apps.jarvis_api.contracts import LocalWebRejected

KEY = "1c" * 16


def root_message(group, recipients):
    return dict(group_id=group["group_id"], content="Proponha uma prioridade.",
                recipient_ids=recipients, consent=True, parent_message_id=None,
                delegation_consent=False, send_key=KEY)


def test_group_send_receipt_covers_all_recipients_and_budget(tmp_path):
    root = tmp_path / "team"
    service, profile, peer = open_service(root, maximum=2)
    owner = identity("a")
    try:
        first, second, group = roster(service, owner)
        targets = [first["agent_id"], second["agent_id"]]
        others = service.agent_group_create(owner, title="Outra equipe", agent_ids=targets)
        other = next(g for g in others["groups"] if g["group_id"] != group["group_id"])
        values = root_message(group, targets)
        result = finished(service, owner, values)
        expected = sha256(("jarvis-group-send-v1:" + KEY).encode("ascii")).hexdigest()
        assert result["run_id"] == "group-run-" + expected[:32]
        assert result["recipient_ids"] == targets and result["status"] == "completed"
        assert service.group_send(owner, **values) == result
        page = service.group_chat(owner, group["group_id"])
        assert len(replies(page)) == 2 and len(page["messages"]) == 3
        assert len(peer.payloads) == profile.application_turns_reserved == 2
    finally:
        service.close()
    service, profile, peer = open_service(root)
    owner = identity("b")
    try:
        assert service.group_send(owner, **values) == result
        for change in ({"content": "Outra coisa."}, {"recipient_ids": targets[::-1]},
                       {"group_id": other["group_id"]}, {"recipient_ids": targets[:1]},
                       {"consent": False}, {"review_key": KEY}, {"return_review": True},
                       {"send_key": "KEY"}):
            with pytest.raises(LocalWebRejected):
                service.group_send(owner, **{**values, **change})
        assert service.group_chat(owner, group["group_id"]) == page
        assert profile.application_turns_reserved == 0 and peer.payloads == []
        new = finished(service, owner, {**values, "send_key": "b" * 32})
        assert new["run_id"] != result["run_id"]
        assert new["status"] == "completed" and len(peer.payloads) == 2
    finally:
        service.close()


def test_orphan_after_admission_can_be_cancelled_but_is_not_redispatched(tmp_path):
    root = tmp_path / "team"
    owner = identity("a")
    service, profile, peer = open_service(root)
    run_id = "group-run-" + sha256(("jarvis-group-send-v1:" + KEY).encode()).hexdigest()[:32]
    try:
        first, _, group = roster(service, owner)
        values = {**root_message(group, []), "content": "@Pesquisador, qual a prioridade?"}
        # Persist only admission, the boundary left behind when the host goes away.
        service._group_chat(owner).coordinator.chat_start_run(
            run_id=run_id, host_id="group-host-" + "f" * 32, group_id=group["group_id"],
            message_id="chat-message-" + "a" * 32, content=values["content"],
            recipient_ids=[first["agent_id"]],
        )
        assert not peer.payloads and not profile.application_turns_reserved
    finally:
        service.close()

    service, profile, peer = open_service(root)
    owner = identity("b")
    try:
        stored = service.group_run(owner, run_id)
        assert stored["status"] == "unknown" and stored["recipient_ids"] == [first["agent_id"]]
        assert service.group_send(owner, **values) == stored
        terminal = service.group_cancel(owner, run_id)
        assert terminal["status"] == "cancelled"
        assert service.group_send(owner, **values) == terminal
        assert not peer.payloads and not profile.application_turns_reserved
        assert not replies(service.group_chat(owner, group["group_id"]))
    finally:
        service.close()
