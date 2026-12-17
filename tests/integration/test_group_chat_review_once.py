"""Host-only review, native Core and SQLite, scripted provider at its boundary."""

import json
from dataclasses import replace
from threading import Event

import pytest
from operational_service.adapters.local_report_reader import LocalReportReader
from test_durable_conversation_service import identity
from test_local_dialogue_tools_web import QUERY, NativeMixedPeer
from test_web_group_chat_flow import open_service, replies, roster, send

from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.group_chat_projection import public_reply_text

REVIEW = "Quais pontos da resposta anterior precisam de confirmação?"
KEY = "d" * 32


def request(group, parent, reviewer):
    return dict(group_id=group["group_id"], content=REVIEW, recipient_ids=[reviewer["agent_id"]],
                consent=True, parent_message_id=parent["message_id"], delegation_consent=True,
                review_key=KEY)


def finished(service, owner, values):
    run = service.group_send(owner, **values)
    service._worker.join(15)
    assert not service._worker.is_alive()
    return service.group_run(owner, run["run_id"])


def test_review_uses_only_selected_peer_and_replay_is_read_only_even_after_restart(tmp_path):
    root = tmp_path / "owned"
    service, profile, peer = open_service(root, maximum=3)
    owner = identity("a")
    try:
        a, b, group = roster(service, owner)
        _, page = send(service, owner, group, "@Pesquisador olá")
        parent = replies(page)[0]
        send(service, owner, group, "Minha cor favorita é turquesa.", recipients=[a["agent_id"]])
        values = request(group, parent, b)
        run = finished(service, owner, values)
        assert run["status"] == "completed", run
        assert run["recipient_ids"] == [b["agent_id"]]
        proposal = peer.payloads[-1]
        assert proposal["tools"] == [] and proposal["conversation_recall"]["records"] == []
        assert "turquesa" not in json.dumps(proposal)
        assert json.loads(proposal["agent_context"]["peer_context"]) == [
            {"speaker_agent_id": a["agent_id"],
             "content": public_reply_text(parent["projection"]["result"])}
        ]
        before = service.group_chat(owner, group["group_id"])
        assert replies(before)[-1]["parent_message_id"] == parent["message_id"]
        # Even after the last profile slot, the same request asks only for its receipt.
        assert service.group_send(owner, **values) == run
        assert profile.application_turns_reserved == len(peer.payloads) == 3
    finally:
        service.close()
    service, profile, peer = open_service(root)
    owner = identity("b")
    try:
        assert service.group_send(owner, **values) == run
        assert service.group_chat(owner, group["group_id"]) == before
        assert profile.application_turns_reserved == 0 and peer.payloads == []
    finally:
        service.close()


def test_key_requires_consent_and_cannot_follow_a_different_group_parent_or_request(tmp_path):
    service, profile, peer = open_service(tmp_path / "owned")
    owner = identity("a")
    try:
        a, b, group = roster(service, owner)
        other = service.agent_group_create(owner, title="Controle",
                                           agent_ids=[a["agent_id"], b["agent_id"]])
        control = next(item for item in other["groups"] if item["group_id"] != group["group_id"])
        _, page = send(service, owner, group, "@Pesquisador olá")
        values = request(group, replies(page)[0], b)
        _, other_page = send(service, owner, control, "@Pesquisador olá")
        other_values = request(control, replies(other_page)[0], b)
        _, page = send(service, owner, group, "@Pesquisador olá")
        changed_parent = request(group, replies(page)[-1], b)
        assert finished(service, owner, values)["status"] == "completed"
        before = service.group_chat(owner, group["group_id"])
        for change in (
            {"content": "Verifique se há alguma contradição no texto."},
            {"recipient_ids": [a["agent_id"]]}, {"recipient_ids": [a["agent_id"], b["agent_id"]]},
            {"consent": False}, {"delegation_consent": False},
            {"parent_message_id": None, "delegation_consent": False},
            {"review_key": True}, {"review_key": "short"}, other_values, changed_parent,
            {"group_id": control["group_id"], "review_key": "b" * 32},
        ):
            with pytest.raises(LocalWebRejected):
                service.group_send(owner, **(values | change))
        assert service.group_chat(owner, group["group_id"]) == before
        assert service.group_chat(owner, control["group_id"]) == other_page
        assert profile.application_turns_reserved == len(peer.payloads) == 4
    finally:
        service.close()


def test_review_tool_proposal_cannot_read_or_reopen_a_failed_run(tmp_path, monkeypatch):
    attempted = []

    def unexpected_read(*args, **kwargs):
        attempted.append(True)
        pytest.fail("review invoked a tool")

    monkeypatch.setattr(LocalReportReader, "read", unexpected_read)

    def offer_tool(payload, proposal):
        if payload["agent_context"]["peer_context"]:
            proposal.clear()
            proposal.update(kind="tool_call", call_id="rerun", tool="read_local_report",
                            arguments={"resource_id": "documentation"})

    service, profile, peer = open_service(
        tmp_path / "owned", peer=NativeMixedPeer(after=offer_tool),
    )
    owner = identity("a")
    try:
        _, b, group = roster(service, owner)
        _, page = send(service, owner, group, "@Pesquisador olá")
        values = request(group, replies(page)[0], b)
        run = finished(service, owner, values)
        assert run["status"] == "failed"
        assert service.group_send(owner, **values) == run
        assert profile.application_turns_reserved == len(peer.payloads) == 2
        assert attempted == []
        assert replies(service.group_chat(owner, group["group_id"])) == replies(page)
    finally:
        service.close()


def test_cancelled_review_cannot_resume_on_duplicate_submission(tmp_path):
    entered, release = Event(), Event()

    def hold_review(payload, proposal):
        if payload["agent_context"]["peer_context"]:
            entered.set()
            assert release.wait(10)

    service, profile, peer = open_service(
        tmp_path / "owned", peer=NativeMixedPeer(after=hold_review),
    )
    owner = identity("a")
    try:
        _, b, group = roster(service, owner)
        _, page = send(service, owner, group, "@Pesquisador olá")
        values = request(group, replies(page)[0], b)
        run = service.group_send(owner, **values)
        assert entered.wait(10)
        with pytest.raises(LocalWebRejected, match="analysis_busy"):
            service.group_send(owner, **values)
        service.group_cancel(owner, run["run_id"])
        release.set()
        service._worker.join(15)
        assert not service._worker.is_alive()
        assert service.group_send(owner, **values)["status"] == "cancelled"
        assert profile.application_turns_reserved == len(peer.payloads) == 2
        assert replies(service.group_chat(owner, group["group_id"])) == replies(page)
    finally:
        release.set()
        service.close()


def test_review_of_report_attributes_to_peer_without_second_read(tmp_path, monkeypatch):
    class Reviewer(NativeMixedPeer):
        def infer(self, value, *, cancellation=None):
            result = super().infer(value, cancellation=cancellation)
            payload = self.payloads[-1]
            if payload["query"] == REVIEW:
                source, = json.loads(payload["agent_context"]["peer_context"])
                proposal = json.loads(result.text)
                proposal["reply"] = "Segundo o colega, sem nova leitura: " + source["content"]
                return replace(result, text=json.dumps(proposal))
            return result

    reads = []
    read = LocalReportReader.read

    def record(reader, resource, **kwargs):
        reads.append(resource)
        return read(reader, resource, **kwargs)

    monkeypatch.setattr(LocalReportReader, "read", record)
    service, profile, peer = open_service(tmp_path / "owned", peer=Reviewer())
    owner = identity("a")
    try:
        a, b, group = roster(service, owner)
        _, page = send(service, owner, group, QUERY, recipients=[a["agent_id"]])
        assert reads == ["documentation", "observability"]
        values = request(group, replies(page)[0], b)
        assert finished(service, owner, values)["status"] == "completed"
        result = replies(service.group_chat(owner, group["group_id"]))[-1]["projection"]["result"]
        reply = public_reply_text(result)
        assert reply.startswith("Segundo o colega, sem nova leitura:")
        assert "13 reviewed items" in reply and "170ms" in reply
        assert reads == ["documentation", "observability"]
        assert profile.application_turns_reserved == len(peer.payloads) == 4
        assert peer.payloads[-1]["agent_context"]["authority"] == "none"
        assert peer.payloads[-1]["tools"] == []
        assert peer.payloads[-1]["conversation_recall"]["records"] == []
    finally:
        service.close()
