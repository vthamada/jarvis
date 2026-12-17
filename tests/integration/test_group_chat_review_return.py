"""One approved response to a review, never an implicit delegation loop."""
import json
from hashlib import sha256

import pytest
from test_durable_conversation_service import identity
from test_group_chat_review_once import finished, request
from test_web_group_chat_flow import open_service, replies, roster, send

from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.group_chat_projection import public_reply_text


def _prepare(service, owner):
    author, critic, group = roster(service, owner)
    _, page = send(service, owner, group, "@Pesquisador sugira uma pauta sobre turquesa.")
    original = replies(page)[0]
    review = request(group, original, critic)
    assert finished(service, owner, review)["status"] == "completed"
    result = replies(service.group_chat(owner, group["group_id"]))[-1]
    values = dict(request(group, result, author), content="Responda às sugestões recebidas.",
                  return_review=True, review_key="c" * 32)
    return author, critic, result, values


def test_single_review_return_is_explicit_private_terminal_and_durable(tmp_path):
    root = tmp_path / "owned"
    service, profile, peer = open_service(root)
    try:
        author, critic, result, values = _prepare(service, identity("a"))
        assert result.get("return_to_agent_id") == author["agent_id"]
        assert profile.application_turns_reserved == len(peer.payloads) == 2
    finally:
        service.close()

    service, profile, peer = open_service(root, maximum=1)
    owner = identity("b")
    try:
        receipt = finished(service, owner, values)
        assert receipt["status"] == "completed"
        digest = sha256(b"jarvis-review-return-v1:" + b"c" * 32).hexdigest()[:32]
        assert receipt["run_id"] == "group-run-" + digest
        assert service.group_send(owner, **values) == receipt
        assert profile.application_turns_reserved == len(peer.payloads) == 1
        with pytest.raises(LocalWebRejected, match="group_chat_refused"):
            service.group_send(owner, **dict(values, review_key="a" * 32))
        payload, = peer.payloads
        assert "responda" in payload["agent_context"]["expecting"].casefold()
        assert "rascunho" in payload["agent_context"]["expecting"].casefold()
        assert payload["tools"] == [] and payload["conversation_recall"]["records"] == []
        assert payload["agent_context"]["authority"] == "none"
        assert json.loads(payload["agent_context"]["peer_context"]) == [
            {"speaker_agent_id": critic["agent_id"],
             "content": public_reply_text(result["projection"]["result"])}
        ]
        page = service.group_chat(owner, values["group_id"])
        original, reviewed, answer = replies(page)
        assert "return_to_agent_id" not in reviewed
        assert "handoff_closed" not in original and "handoff_closed" not in reviewed
        assert answer["handoff_closed"] is True and "return_to_agent_id" not in answer
        assert answer["speaker_agent_id"] == author["agent_id"]
        assert answer["parent_message_id"] == reviewed["message_id"]
    finally:
        service.close()

    service, profile, peer = open_service(root)
    owner = identity("c")
    try:
        assert service.group_chat(owner, values["group_id"]) == page
        assert service.group_send(owner, **values) == receipt
        for change in ({"content": "Outro pedido."}, {"review_key": "b" * 32},
                       {"recipient_ids": [critic["agent_id"]]}):
            with pytest.raises(LocalWebRejected):
                service.group_send(owner, **(values | change))
        assert profile.application_turns_reserved == 0 and not peer.payloads
        assert service.group_chat(owner, values["group_id"]) == page
    finally:
        service.close()


def test_no_return_by_mention_missing_approval_wrong_target_or_generic_cycle(tmp_path):
    service, profile, peer = open_service(tmp_path / "owned")
    owner = identity("b")
    try:
        author, critic, _, values = _prepare(service, owner)
        page = service.group_chat(owner, values["group_id"])
        for change in ({"content": "@Pesquisador olá", "recipient_ids": []},
                       {"review_key": None}, {"return_review": 1}, {"consent": False},
                       {"return_review": False}, {"delegation_consent": False},
                       {"recipient_ids": [critic["agent_id"]]},
                       {"parent_message_id": replies(page)[0]["message_id"]}):
            with pytest.raises(LocalWebRejected):
                service.group_send(owner, **(values | change))
        assert service.group_chat(owner, values["group_id"]) == page
        service.agent_status(owner, author["agent_id"], status="paused")
        service.agent_status(owner, author["agent_id"], status="active")
        with pytest.raises(LocalWebRejected):
            service.group_send(owner, **values)
        assert profile.application_turns_reserved == len(peer.payloads) == 2
    finally:
        service.close()


def test_return_requires_original_canonical_evidence(tmp_path, monkeypatch):
    service, profile, peer = open_service(tmp_path / "owned")
    owner = identity("b")
    try:
        _, _, _, values = _prepare(service, owner)
        first = replies(service.group_chat(owner, values["group_id"]))[0]
        events = service._core.observability_service.repository
        read = events.list_events
        missing = []

        def omit_original(*args, **kwargs):
            if kwargs.get("request_id") == first["request_id"]:
                missing.append(first["request_id"])
                return []
            return read(*args, **kwargs)

        monkeypatch.setattr(events, "list_events", omit_original)
        with pytest.raises(LocalWebRejected):
            service.group_send(owner, **values)
        assert missing and profile.application_turns_reserved == len(peer.payloads) == 2
    finally:
        service.close()
