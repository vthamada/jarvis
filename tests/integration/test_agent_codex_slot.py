"""Two opt-in Codex routes, real Core and SQLite, scripted inference ports only."""

import json

import pytest
from test_agent_provider_routes import create
from test_durable_conversation_service import ask, identity
from test_group_chat_review_once import finished, request
from test_local_dialogue_tools_web import FOLLOW, QUERY, NativeMixedPeer
from test_studio_destinations import local
from test_web_group_chat_flow import replies, send
from test_web_local_conversation import LocalPeer, _respond

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration
from apps.jarvis_api.group_chat_projection import public_reply_text
from apps.jarvis_api.native_conversation_profile import MODEL, NativeConversationProfile

SLOT = "codex-agent"


def native(root, peer, *, agent=False, account="a", maximum=4, history=True):
    folder = root / ("agent" if agent else "personal")
    folder.mkdir(exist_ok=True)
    report = folder / "documentation.txt"
    report.write_text("Reviewed record B247." if agent else "Reviewed record A136.", "utf-8")
    return NativeConversationProfile(
        authorized=True, model=MODEL, executable=root / "unopened-codex.exe",
        profile_dir=folder / "profile", runtime_parent=folder / "runs",
        model_catalog=folder / "models.json", account_binding_sha256=account * 64,
        reports={"documentation": report}, interaction_scope="dialogue_tools",
        timeout_seconds=15, max_application_turns=maximum,
        include_canonical_history=history, include_lexical_history=history,
        acknowledge_upstream_egress=True, acknowledge_native_internal_requests=True,
        port_factory=lambda: peer, **({"native_slot": "agent"} if agent else {}),
    )


def start(root, *, account="b", maximum=4, qwen=False, history=True):
    first = LocalPeer(after=_respond) if qwen else NativeMixedPeer()
    second = NativeMixedPeer()
    host = local(root, None, first) if qwen else native(root, first)
    agent = (native(root, second, agent=True, account=account, maximum=maximum, history=history)
             if account is not None else None)
    workspace = ConversationWorkspace(root / "workspace", authorized=True)
    service = AnalysisService(
        workspace.runtime_dir, conversation_workspace=workspace, enable_agent_profiles=True,
        conversation_profile=host, native_agent_profile=agent,
        adaptive_dialogue=qwen, local_agent_profile=host if qwen else None,
    )
    return service, first, second


def destinations(service, owner):
    data = service.agent_profiles(owner, include_destinations=True)
    return {row["model_ref"]: row for row in data["destinations"]}


@pytest.mark.parametrize("qwen", [False, True])
def test_personal_and_agent_keep_private_histories_after_restart(tmp_path, qwen):
    service, first, second = start(tmp_path, qwen=qwen)
    owner = identity("a")
    host_ref = "ollama-qwen" if qwen else "default"
    try:
        models = service.agent_profiles(owner)["models"]
        assert {row["model_ref"] for row in models} == {host_ref, SLOT}
        assert {"model_ref": SLOT, "label": "Codex · ChatGPT remoto · perfil do agente"} in models
        assert destinations(service, owner)[SLOT] == dict(
            model_ref=SLOT, kind="codex_native", state="configured", remaining=4,
            test_transport=True,
        )
        assert not first.payloads and not second.payloads
        personal = service.conversation_create(owner)["conversation_id"]
        ask(service, owner, "Olá, meu código pessoal é A759.")
        create(service, owner, SLOT)
        with pytest.raises(LocalWebRejected):
            service.issue_dialogue_ticket(owner, consent=False)
        ask(service, owner, "Olá, meu código de trabalho é B951.")
        assert len(first.payloads) == len(second.payloads) == 1
        assert "A759" not in json.dumps(second.payloads)
    finally:
        service.close()

    owner = identity("c")
    service, first, second = start(tmp_path, qwen=qwen, maximum=1)
    try:
        _, result = ask(service, owner, FOLLOW)
        assert "B951" in dialogue_tools_narration(result)
        assert "A759" not in json.dumps(second.payloads)
        assert destinations(service, owner)[SLOT]["remaining"] == 0
        with pytest.raises(LocalWebRejected):
            service.issue_dialogue_ticket(owner, consent=True)
        assert not first.payloads
        service.conversation_select(owner, personal)
        ask(service, owner, FOLLOW)
        assert len(first.payloads) == len(second.payloads) == 1
        assert "A759" in json.dumps(first.payloads[0]["conversation_recall"]["records"])
        assert "B951" not in json.dumps(first.payloads)
    finally:
        service.close()


def roster(service, owner):
    create(service, owner, "default")
    create(service, owner, SLOT)
    by_ref = {row["model_ref"]: row for row in service.agent_profiles(owner)["agents"]}
    primary, agent = by_ref["default"], by_ref[SLOT]
    group, = service.agent_group_create(
        owner, title="Equipe", agent_ids=[primary["agent_id"], agent["agent_id"]],
    )["groups"]
    return primary, agent, group


@pytest.mark.parametrize("next_account", ["c", None])
def test_changed_or_missing_login_cannot_adopt_private_or_group_history(tmp_path, next_account):
    service, _, second = start(tmp_path)
    owner = identity("a")
    try:
        primary, agent, group = roster(service, owner)
        selected = service.agent_context(owner)["conversation_id"]
        ask(service, owner, "Olá, meu código é B331.")
        _, page = send(service, owner, group, "Olá, equipe B442.", recipients=[agent["agent_id"]])
        assert len(second.payloads) == 2
    finally:
        service.close()

    service, first, second = start(tmp_path, account=next_account)
    owner = identity("d")
    try:
        before = destinations(service, owner)
        assert (SLOT in before) == (next_account is not None)
        with pytest.raises(LocalWebRejected):
            service.issue_dialogue_ticket(owner, consent=True)
        with pytest.raises(LocalWebRejected):
            send(service, owner, group, FOLLOW, recipients=[agent["agent_id"]])
        assert service.group_chat(owner, group["group_id"]) == page
        turns = service.conversation_turns(owner, selected)["turns"]
        assert "B331" in turns[0]["result"]["query"]
        assert destinations(service, owner) == before
        assert not first.payloads and not second.payloads
        send(service, owner, group, FOLLOW, recipients=[primary["agent_id"]])
        assert len(first.payloads) == 1 and not second.payloads
        assert "B442" not in json.dumps(first.payloads)
    finally:
        service.close()


def test_two_codex_routes_share_only_a_consented_public_answer(tmp_path):
    service, first, second = start(tmp_path, maximum=3)
    owner = identity("a")
    try:
        primary, agent, group = roster(service, owner)
        target_a, target_b = [primary["agent_id"]], [agent["agent_id"]]
        with pytest.raises(LocalWebRejected):
            send(service, owner, group, "@default Olá")
        assert not first.payloads and not second.payloads
        send(service, owner, group, "Olá, referência A804.", recipients=target_a)
        _, page = send(service, owner, group, QUERY, recipients=target_a)
        parent = replies(page)[-1]
        text = public_reply_text(parent["projection"]["result"])
        assert "A136" in text and "B247" not in text
        assert len(first.payloads) == 3 and not second.payloads

        _, page = send(service, owner, group, QUERY, recipients=target_b)
        assert "B247" in public_reply_text(replies(page)[-1]["projection"]["result"])
        assert len(second.payloads) == 2
        for payload in second.payloads:
            assert not payload["conversation_recall"]["records"]
            assert not payload["agent_context"]["peer_context"]
            assert "A804" not in json.dumps(payload) and "A136" not in json.dumps(payload)

        review = request(group, parent, agent)
        with pytest.raises(LocalWebRejected):
            service.group_send(owner, **dict(review, delegation_consent=False))
        assert service.group_chat(owner, group["group_id"]) == page
        receipt = finished(service, owner, review)
        assert receipt["status"] == "completed"
        assert service.group_send(owner, **review) == receipt
        assert len(second.payloads) == 3
        proposal = second.payloads[-1]
        assert not proposal["tools"] and not proposal["conversation_recall"]["records"]
        assert "A804" not in json.dumps(proposal) and "B247" not in json.dumps(proposal)
        assert json.loads(proposal["agent_context"]["peer_context"]) == [
            {"speaker_agent_id": primary["agent_id"], "content": text}
        ]
        budget = destinations(service, owner)
        assert budget[SLOT]["remaining"] == 0 and budget["default"]["remaining"] == 1
        send(service, owner, group, FOLLOW, recipients=target_a)
        assert len(first.payloads) == 4 and "B247" not in json.dumps(first.payloads)
    finally:
        service.close()


@pytest.mark.parametrize("history", [False, True])
def test_same_slot_group_history_requires_host_opt_in(tmp_path, history):
    service, first, second = start(tmp_path, history=history)
    owner = identity("a")
    try:
        author = create(service, owner, SLOT)
        agents = service.agent_create(owner, name="Revisor", role="Revise.", model_ref=SLOT)
        reviewer = next(row for row in agents["agents"] if row["agent_id"] != author)
        group, = service.agent_group_create(
            owner, title="Equipe", agent_ids=[author, reviewer["agent_id"]],
        )["groups"]
        greeting = "Olá, minha referência é R839."
        _, page = send(service, owner, group, greeting, recipients=[author])
        parent = replies(page)[0]
        text = public_reply_text(parent["projection"]["result"])
        _, page = send(service, owner, group, QUERY, recipients=[reviewer["agent_id"]])
        assert "B247" in public_reply_text(replies(page)[-1]["projection"]["result"])
        assert len(second.payloads) == 3
        for payload in second.payloads[1:]:
            records = payload["conversation_recall"]["records"]
            peer = payload["agent_context"]["peer_context"]
            if history:
                assert any(row["content"] == greeting for row in records)
                assert "R839" in peer
            else:
                assert not records
                assert "R839" not in json.dumps(payload)
                assert not peer

        # Even without ambient history a consented review gets the selected answer only.
        receipt = finished(service, owner, request(group, parent, reviewer))
        assert receipt["status"] == "completed"
        assert not first.payloads and len(second.payloads) == 4
        review = second.payloads[-1]
        assert not review["tools"] and not review["conversation_recall"]["records"]
        assert "R839" not in json.dumps(review) and "B247" not in json.dumps(review)
        assert json.loads(review["agent_context"]["peer_context"]) == [
            {"speaker_agent_id": author, "content": text}
        ]
    finally:
        service.close()
