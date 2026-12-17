"""A new host must never reinterpret another account's retained agent alias."""
import json

import pytest
from test_durable_conversation_service import ask, identity
from test_local_dialogue_tools_web import FOLLOW, configured
from test_local_web_http import pair, request
from test_local_web_http import running as running
from test_web_group_chat_flow import roster, send

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.native_conversation_profile import NativeConversationProfile


def host(root, letter):
    unused, base, peer, _ = configured(root / "fixture")
    unused.close()
    exe, profile, runtime, catalog = base._paths
    native = NativeConversationProfile(
        model=base.model, executable=exe, profile_dir=profile, runtime_parent=runtime,
        model_catalog=catalog, account_binding_sha256=letter * 64, authorized=True,
        reports=dict(base._reports), interaction_scope=base.interaction_scope,
        timeout_seconds=base.timeout_seconds, max_application_turns=6,
        include_canonical_history=True, acknowledge_upstream_egress=True,
        acknowledge_native_internal_requests=True, port_factory=lambda: peer,
    )
    store = ConversationWorkspace(root / "roster", authorized=True)
    return AnalysisService(store.runtime_dir, conversation_workspace=store,
                           conversation_profile=native, enable_agent_profiles=True), peer


@pytest.mark.parametrize("channel", ["private", "group"])
def test_route_cannot_follow_changed_account(tmp_path, channel):
    service, _ = host(tmp_path, "a")
    owner = identity("c")
    try:
        first, second, group = roster(service, owner)
        target = first["agent_id"]
        if channel == "private":
            conversation = service.agent_conversation_create(owner, target)["conversation_id"]
            ask(service, owner, "Olá, sou o exemplo K651.")
        else:
            _, page = send(service, owner, group, "@Pesquisador Olá, sou o exemplo K651.")
    finally:
        service.close()
    service, peer = host(tmp_path, "b")
    owner = identity("d")
    try:
        rejected = False
        try:
            if channel == "private":
                ask(service, owner, FOLLOW)
            else:
                send(service, owner, group, FOLLOW, recipients=[second["agent_id"]])
        except LocalWebRejected as exc:
            assert exc.code == "agent_destination_unavailable"
            rejected = True
        assert "K651" not in json.dumps(peer.payloads)
        assert rejected and not peer.payloads
        if channel == "private":
            assert len(service.conversation_turns(owner, conversation)["turns"]) == 1
        else:
            assert service.group_chat(owner, group["group_id"]) == page
    finally:
        service.close()


def test_personal_without_destination_cannot_be_adopted_by_single_engine(tmp_path):
    store = ConversationWorkspace(tmp_path / "roster", authorized=True)
    offline = AnalysisService(store.runtime_dir, conversation_workspace=store)
    owner = identity("a")
    try:
        selected = offline.conversation_create(owner)["conversation_id"]
    finally:
        offline.close()
    service, peer = host(tmp_path, "a")
    try:
        with pytest.raises(LocalWebRejected, match="conversation_unavailable"):
            service.issue_dialogue_ticket(owner, consent=True)
        assert service.conversation_list(owner)["selected_conversation_id"] == selected
        assert not peer.payloads and service._conversation_profile.application_turns_reserved == 0
        assert service.conversation_create(owner)["conversation_id"] != selected
        ask(service, owner, "Olá.")
        assert len(peer.payloads) == 1
    finally:
        service.close()


def test_a_paused_native_member_still_protects_the_group(tmp_path):
    service, _ = host(tmp_path, "a")
    owner = identity("a")
    try:
        previous = service.agent_create(
            owner, name="Antigo", role="Revise.", model_ref="default")["agents"][0]
    finally:
        service.close()
    service, peer = host(tmp_path, "b")
    owner = identity("b")
    try:
        agents = service.agent_create(
            owner, name="Novo", role="Revise.", model_ref="default")["agents"]
        current = next(a for a in agents if a["name"] == "Novo")
        members = [previous["agent_id"], current["agent_id"]]
        group = service.agent_group_create(owner, title="Limite", agent_ids=members)["groups"][0]
        service.agent_status(owner, members[0], status="paused")
        with pytest.raises(LocalWebRejected, match="agent_destination_unavailable"):
            send(service, owner, group, "Olá, equipe.", recipients=members[1:])
        assert service.group_chat(owner, group["group_id"])["messages"] == []
        assert not peer.payloads
        service.agent_conversation_create(owner, members[1])
        ask(service, owner, "Olá.")
        assert len(peer.payloads) == 1
    finally:
        service.close()


def test_unbound_metadata_is_not_adopted_after_restart(tmp_path, monkeypatch):
    def interrupted(*a, **k):
        raise ValueError("simulated interruption between stores")

    service, peer = host(tmp_path, "a")
    owner = identity("a")
    try:
        monkeypatch.setattr(service._workspace, "bind_agent_destination", interrupted)
        with pytest.raises(LocalWebRejected):
            service.agent_create(owner, name="Antigo", role="Revise.", model_ref="default")
        assert not peer.payloads
    finally:
        service.close()
    service, peer = host(tmp_path, "a")
    try:
        row, = service.agent_profiles(owner)["agents"]
        with pytest.raises(LocalWebRejected, match="agent_destination_unavailable"):
            service.agent_conversation_create(owner, row["agent_id"])
        assert not peer.payloads
    finally:
        service.close()


def test_changed_account_returns_public_409_before_any_dispatch(tmp_path, running):
    from test_group_review_http_receipt import review
    from test_web_group_chat_flow import replies

    owner = identity("a")
    service, _ = host(tmp_path, "a")
    try:
        first, second, group = roster(service, owner)
        selected = service.agent_conversation_create(owner, first["agent_id"])["conversation_id"]
        _, page = send(service, owner, group, "@Pesquisador Olá, código K651.")
        parent = replies(page)[-1]["message_id"]
    finally:
        service.close()
    other, peer = host(tmp_path, "b")
    running["server"].analysis_service = other
    try:
        pair(running)
        status, _, raw = request(running, "POST", "/api/dialogue-tickets", {"consent": True})
        assert status == 403 and json.loads(raw) == {"error_code": "conversation_history_refused"}
        for path, data in (
            (f"/api/agents/{first['agent_id']}/conversations", {}),
            ("/api/dialogue-tickets", {"consent": True}),
            (f"/api/groups/{group['group_id']}/messages", review(second["agent_id"], parent)),
        ):
            extra = {"X-Jarvis-Conversation": selected} if path == "/api/dialogue-tickets" else {}
            status, headers, raw = request(running, "POST", path, data, headers=extra)
            assert status == 409, (path, raw)
            assert headers["Cache-Control"] == "no-store"
            assert json.loads(raw) == {"error_code": "agent_destination_unavailable"}
        assert other.group_chat(identity("b"), group["group_id"]) == page
        assert other._conversation_profile.application_turns_reserved == 0
        assert not peer.payloads
    finally:
        other.close()
