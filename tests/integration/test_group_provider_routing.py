"""Cross-provider group routing on real Core/storage with scripted inference ports."""

import json

import pytest
from test_durable_conversation_service import identity
from test_group_chat_review_once import finished, request
from test_local_dialogue_tools_web import FOLLOW, QUERY, configured
from test_web_group_chat_flow import open_service, replies, send
from test_web_local_conversation import LocalPeer

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.group_chat_projection import public_reply_text
from apps.jarvis_api.local_conversation_profile import LocalConversationProfile

LOCAL = "ollama-qwen"


def mixed(root, *, local_limit=8, native_limit=8):
    unused, native, remote, _ = configured(root / "profile", maximum=native_limit, lexical=True)
    unused.close()
    path = root / "private.txt"
    path.write_text("Local-only marker MX413.", encoding="utf-8")
    peer = LocalPeer()
    local = LocalConversationProfile(
        authorized=True, reports={"documentation": path}, timeout_seconds=15,
        max_application_turns=local_limit, include_canonical_history=True,
        acknowledge_upstream_egress=True, port_factory=lambda: peer,
    )
    workspace = ConversationWorkspace(root / "workspace", authorized=True)
    service = AnalysisService(workspace.runtime_dir, conversation_workspace=workspace,
                              conversation_profile=native, local_agent_profile=local,
                              enable_agent_profiles=True)
    return service, native, remote, local, peer


def roster(service, owner):
    local = service.agent_create(owner, name="Local", role="Inspect local reports.",
                                 model_ref=LOCAL)["agents"][0]
    snapshot = service.agent_create(owner, name="Remote", role="Review the evidence.",
                                    model_ref="default")
    remote = next(row for row in snapshot["agents"] if row["model_ref"] == "default")
    group = service.agent_group_create(
        owner, title="Mixed", agent_ids=[local["agent_id"], remote["agent_id"]],
    )["groups"][0]
    return local, remote, group


def test_mixed_group_keeps_tool_and_both_history_paths_local_until_selected_review(tmp_path):
    service, native, remote, local, peer = mixed(tmp_path)
    owner = identity("a")
    try:
        a, b, group = roster(service, owner)
        send(service, owner, group, "@Local Olá, eu sou L902.", recipients=[a["agent_id"]])
        _, page = send(service, owner, group, QUERY, recipients=[a["agent_id"]])
        report = replies(page)[-1]
        text = public_reply_text(report["projection"]["result"])
        assert "MX413" in text and "170ms" not in text
        assert local.application_turns_reserved == len(peer.payloads) == 3
        assert peer.payloads[-1]["agent_context"]["role"] == a["role"]
        assert remote.payloads == [] and native.application_turns_reserved == 0

        send(service, owner, group, FOLLOW, recipients=[b["agent_id"]])
        send(service, owner, group, QUERY, recipients=[b["agent_id"]])
        assert len(remote.payloads) == 4
        for payload in remote.payloads:
            assert payload["agent_context"]["role"] == b["role"]
            assert not payload["agent_context"]["peer_context"]
            assert not payload["conversation_recall"]["records"]
            assert "MX413" not in json.dumps(payload) and "L902" not in json.dumps(payload)

        review = request(group, report, b)
        with pytest.raises(LocalWebRejected):
            service.group_send(owner, **dict(review, delegation_consent=False))
        receipt = finished(service, owner, review)
        assert receipt["status"] == "completed"
        assert service.group_send(owner, **review) == receipt
        assert len(remote.payloads) == native.application_turns_reserved == 5
        proposal = remote.payloads[-1]
        assert not proposal["tools"] and "L902" not in json.dumps(proposal)
        assert json.loads(proposal["agent_context"]["peer_context"]) == [
            {"speaker_agent_id": a["agent_id"], "content": text}
        ]
    finally:
        service.close()


def dispatch(group, recipients, content="Olá, JARVIS!"):
    return dict(group_id=group["group_id"], content=content, recipient_ids=recipients,
                consent=True, delegation_consent=False, parent_message_id=None)


def test_mixed_group_checks_every_target_before_storage_and_keeps_independent_budgets(tmp_path):
    service, native, remote, local, peer = mixed(tmp_path, native_limit=1, local_limit=2)
    owner = identity("a")
    try:
        a, b, group = roster(service, owner)
        ids = [a["agent_id"], b["agent_id"]]
        for content, selected in (("@Remote olá", []), ("@Remote olá", ids[:1]),
                                  ("@Local @Remote olá", ids[1:])):
            with pytest.raises(LocalWebRejected):
                service.group_send(owner, **dispatch(group, selected, content))
        assert service.group_chat(owner, group["group_id"])["messages"] == []
        assert remote.payloads == peer.payloads == []
        _, page = send(service, owner, group, "@Local @Remote olá", recipients=ids)
        assert [row["speaker_agent_id"] for row in replies(page)] == ids
        assert native.application_turns_reserved == local.application_turns_reserved == 1
        with pytest.raises(LocalWebRejected):
            service.group_send(owner, **dispatch(group, ids))
        assert service.group_chat(owner, group["group_id"]) == page
        assert len(peer.payloads) == 1
        send(service, owner, group, "Olá!", recipients=ids[:1])
        assert native.application_turns_reserved == len(remote.payloads) == 1
        assert local.application_turns_reserved == len(peer.payloads) == 2
    finally:
        service.close()


def test_unavailable_local_after_restart_never_falls_back_or_reveals_history(tmp_path):
    root = tmp_path / "owned"
    service, _, _, _, _ = mixed(root)
    owner = identity("a")
    try:
        a, b, group = roster(service, owner)
        _, page = send(service, owner, group, "@Local Olá, eu sou P459.",
                       recipients=[a["agent_id"]])
    finally:
        service.close()
    restored, native, remote = open_service(root)
    owner = identity("b")
    try:
        assert restored.group_chat(owner, group["group_id"]) == page
        with pytest.raises(LocalWebRejected):
            restored.group_send(owner, **dispatch(group, [b["agent_id"], a["agent_id"]]))
        assert restored.group_chat(owner, group["group_id"]) == page
        assert not remote.payloads and not native.application_turns_reserved
        send(restored, owner, group, FOLLOW, recipients=[b["agent_id"]])
        assert len(remote.payloads) == 1 and "P459" not in json.dumps(remote.payloads)
    finally:
        restored.close()


def test_route_removed_during_local_tool_proposal_cannot_continue_or_switch(tmp_path):
    service, native, remote, local, peer = mixed(tmp_path)
    owner = identity("a")
    try:
        a, _, group = roster(service, owner)

        def detach_route(payload, proposal):
            service._local_agent_route = None

        peer.after = detach_route
        run = finished(service, owner, dispatch(group, [a["agent_id"]], content=QUERY))
        assert run["status"] == "failed"
        assert local.application_turns_reserved == len(peer.payloads) == 1
        assert not native.application_turns_reserved and not remote.payloads
        assert not replies(service.group_chat(owner, group["group_id"]))
    finally:
        service.close()


def test_local_team_keeps_authorized_shared_user_history_without_remote(tmp_path):
    service, native, remote, local, peer = mixed(tmp_path)
    owner = identity("a")
    try:
        first = service.agent_create(owner, name="One", role="Research.",
                                     model_ref=LOCAL)["agents"][0]
        roster = service.agent_create(owner, name="Two", role="Review.", model_ref=LOCAL)
        ids = [first["agent_id"], next(row["agent_id"] for row in roster["agents"]
                                       if row["name"] == "Two")]
        group = service.agent_group_create(owner, title="Local", agent_ids=ids)["groups"][0]
        greeting = "@One Olá, JARVIS!"
        send(service, owner, group, greeting, recipients=ids[:1])
        send(service, owner, group, FOLLOW, recipients=ids[1:])
        records = peer.payloads[-1]["conversation_recall"]["records"]
        assert any(row["speaker"] == "user" and row["content"] == greeting for row in records)
        assert local.application_turns_reserved == len(peer.payloads) == 2
        assert not native.application_turns_reserved and not remote.payloads
    finally:
        service.close()
