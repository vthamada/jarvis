"""Real native Core and SQLite; scripted inference only at its public port."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from threading import Event

import pytest
from test_durable_conversation_service import ask, identity
from test_local_dialogue_tools_web import FOLLOW, NativeMixedPeer, configured

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.group_chat_projection import public_reply_text


def open_service(root, maximum=32, peer=None):
    workspace = ConversationWorkspace(root / "workspace", authorized=True)
    unused, profile, peer, _ = configured(root / "profile", maximum=maximum, lexical=True,
                                         peer=peer)
    unused.close()
    service = AnalysisService(workspace.runtime_dir, conversation_workspace=workspace,
                              conversation_profile=profile, enable_agent_profiles=True)
    return service, profile, peer


def roster(service, owner):
    first = service.agent_create(owner, name="Pesquisador", role="Compare evidências.",
                                 model_ref="default")["agents"][0]
    rows = service.agent_create(owner, name="Revisor técnico", role="Revise as conclusões.",
                                model_ref="default")["agents"]
    second = next(row for row in rows if row["agent_id"] != first["agent_id"])
    groups = service.agent_group_create(owner, title="Equipe de teste",
                                        agent_ids=[first["agent_id"], second["agent_id"]])
    return first, second, groups["groups"][0]


def send(service, owner, group, content, *, recipients=None, parent=None, delegated=False):
    run = service.group_send(owner, group["group_id"], content=content,
                             recipient_ids=recipients or [], consent=True,
                             parent_message_id=parent, delegation_consent=delegated)
    service._worker.join(15)
    assert not service._worker.is_alive()
    final = service.group_run(owner, run["run_id"])
    assert final["status"] == "completed", final
    return final, service.group_chat(owner, group["group_id"])


def replies(page):
    return [row for row in page["messages"] if row["speaker_agent_id"] is not None]


def test_mentions_tools_explicit_handoff_shared_memory_restart_and_other_group_control(tmp_path):
    root = tmp_path / "owned"
    service, profile, peer = open_service(root)
    owner = identity("a")
    try:
        a, b, group = roster(service, owner)
        assert service.group_chat(owner, group["group_id"])["messages"] == []
        assert profile.application_turns_reserved == 0 and peer.payloads == []
        greeting = "@Pesquisador Olá, JARVIS!"
        send(service, owner, group, greeting)
        _, page = send(service, owner, group,
                       "@Pesquisador Compare documentation and observability pilot reports.")
        report = replies(page)[-1]
        assert report["speaker_agent_id"] == a["agent_id"]
        report_result = report["projection"]["result"]
        # Read-side history normalizes a completed report union to its native
        # conversation child; it does not rewrite the canonical final.
        assert report_result.get("dialogue_tools_observation_count",
                                 report_result.get("conversation_observation_count")) == 2
        assert profile.application_turns_reserved == 4
        _, page = send(service, owner, group, FOLLOW, recipients=[b["agent_id"]],
                       parent=report["message_id"], delegated=True)
        review = replies(page)[-1]
        assert review["speaker_agent_id"] == b["agent_id"]
        assert review["parent_message_id"] == report["message_id"]
        assert greeting in public_reply_text(review["projection"]["result"])
        assert peer.payloads[-1]["agent_context"]["role"] == b["role"]
        assert peer.payloads[-1]["agent_context"]["peer_context"]
        assert profile.application_turns_reserved == 5
        original = page["messages"]
    finally:
        service.close()
    restored, fresh_profile, fresh_peer = open_service(root)
    fresh = identity("b")
    try:
        assert restored.group_chat(fresh, group["group_id"])["messages"] == original
        assert fresh_profile.application_turns_reserved == 0 and fresh_peer.payloads == []
        _, continued = send(restored, fresh, group, FOLLOW, recipients=[b["agent_id"]])
        assert greeting in public_reply_text(replies(continued)[-1]["projection"]["result"])
        fresh_group = restored.agent_group_create(fresh, title="Controle separado",
                                                  agent_ids=[a["agent_id"], b["agent_id"]])
        control_group = next(row for row in fresh_group["groups"]
                             if row["group_id"] != group["group_id"])
        _, control = send(restored, fresh, control_group, FOLLOW, recipients=[b["agent_id"]])
        assert "não sei" in public_reply_text(replies(control)[-1]["projection"]["result"]).lower()
        restored.agent_conversation_create(fresh, b["agent_id"])
        _, private = ask(restored, fresh, FOLLOW)
        assert "não sei" in public_reply_text(private).lower()
        assert fresh_profile.application_turns_reserved == 3
    finally:
        restored.close()


def test_page_opens_one_pair_and_rechecks_second_reply_after_tamper(tmp_path, monkeypatch):
    from apps.jarvis_api import group_chat_projection

    service, profile, _ = open_service(tmp_path / "owned")
    owner = identity("a")
    opened = []
    original = group_chat_projection._open

    def track(path, stack, deadline):
        opened.append(path.name)
        return original(path, stack, deadline)

    try:
        _, _, group = roster(service, owner)
        monkeypatch.setattr(group_chat_projection, "_open", track)
        assert service.group_chat(owner, group["group_id"])["messages"] == []
        assert opened == []
        _, page = send(service, owner, group, '@Pesquisador @"Revisor técnico" olá.')
        _, second = replies(page)
        opened.clear()
        assert service.group_chat(owner, group["group_id"]) == page
        assert opened == ["memory.db", "events.db"]
        with closing(sqlite3.connect(service.runtime_dir / "events.db")) as db, db:
            assert db.execute(
                "DELETE FROM internal_events WHERE request_id=? AND event_name='memory_recorded'",
                (second["request_id"],),
            ).rowcount == 1
        with pytest.raises(LocalWebRejected, match="group_chat_unavailable"):
            service.group_chat(owner, group["group_id"])
        assert opened == ["memory.db", "events.db"] * 2
        assert profile.application_turns_reserved == 2
    finally:
        service.close()


def test_direct_multiple_mentions_only_targets_and_no_implicit_broadcast(tmp_path):
    service, profile, peer = open_service(tmp_path / "owned")
    owner = identity("a")
    try:
        a, b, group = roster(service, owner)
        before = service.group_chat(owner, group["group_id"])
        for query in ["Olá sem destinatário", "@Desconhecido olá"]:
            with pytest.raises(LocalWebRejected):
                service.group_send(owner, group["group_id"], content=query, recipient_ids=[],
                                   consent=True, parent_message_id=None, delegation_consent=False)
        assert service.group_chat(owner, group["group_id"]) == before
        assert peer.payloads == []
        _, page = send(service, owner, group, '@Pesquisador @"Revisor técnico" olá.')
        assert [row["speaker_agent_id"] for row in replies(page)] == [a["agent_id"], b["agent_id"]]
        assert profile.application_turns_reserved == 2
    finally:
        service.close()


def test_delegation_needs_separate_consent_and_rejects_self_before_model(tmp_path):
    service, profile, peer = open_service(tmp_path / "owned")
    owner = identity("a")
    try:
        a, b, group = roster(service, owner)
        _, page = send(service, owner, group, "@Pesquisador olá")
        parent = replies(page)[-1]["message_id"]
        calls = profile.application_turns_reserved
        for target, consent in [(b["agent_id"], False), (a["agent_id"], True)]:
            with pytest.raises(LocalWebRejected):
                service.group_send(owner, group["group_id"], content="Revise a resposta.",
                                   recipient_ids=[target], consent=True,
                                   parent_message_id=parent, delegation_consent=consent)
        assert profile.application_turns_reserved == calls == len(peer.payloads)
        assert service.group_chat(owner, group["group_id"])["messages"] == page["messages"]
    finally:
        service.close()


def test_prepared_review_reaches_existing_core_route_as_an_attributed_handoff(tmp_path):
    # Exercise the exact preset in the shipped UI, not a second copy.
    asset = (Path(__file__).resolve().parents[2] / "apps" / "jarvis_web"
             / "live-group-chat.mjs").read_text(encoding="utf-8")
    preset = json.loads(next(line for line in asset.splitlines()
                             if line.startswith("const reviewTask = ")).split(" = ", 1)[1][:-1])
    service, profile, peer = open_service(tmp_path / "owned")
    owner = identity("a")
    try:
        a, b, group = roster(service, owner)
        _, initial = send(service, owner, group, "@Pesquisador olá")
        source = replies(initial)[0]
        _, reviewed = send(service, owner, group, preset, recipients=[b["agent_id"]],
                           parent=source["message_id"], delegated=True)
        parent = peer.payloads[-1]["agent_context"]["peer_context"]
        assert json.loads(parent) == [
            {"speaker_agent_id": a["agent_id"],
             "content": public_reply_text(source["projection"]["result"])}
        ]
        author = replies(reviewed)[-1]
        assert author["speaker_agent_id"] == b["agent_id"]
        assert author["parent_message_id"] == source["message_id"]
        assert author["projection"]["result"]["query"] == preset
        assert profile.application_turns_reserved == len(peer.payloads) == 2
    finally:
        service.close()


def test_fresh_group_only_session_revoke_fences_reply_and_never_replays(tmp_path):
    entered, release = Event(), Event()

    class HeldPeer(NativeMixedPeer):
        def infer(self, value, *, cancellation=None):
            entered.set()
            assert release.wait(5)
            return super().infer(value, cancellation=cancellation)

    service, _, _ = open_service(tmp_path / "owned", peer=HeldPeer())
    owner, observer = identity("a"), identity("b")
    try:
        _, _, group = roster(service, owner)
        run = service.group_send(owner, group["group_id"], content="@Pesquisador olá",
                                 recipient_ids=[], consent=True, parent_message_id=None,
                                 delegation_consent=False)
        assert entered.wait(5)
        service.revoke(owner)
        release.set()
        service._worker.join(15)
        assert not service._worker.is_alive()
        with pytest.raises(LocalWebRejected):
            service.group_run(owner, run["run_id"])
        page = service.group_chat(observer, group["group_id"])
        assert replies(page) == []
        assert page["runs"][-1]["status"] in {"cancelled", "failed"}
        assert len(page["messages"]) == 1
    finally:
        release.set()
        service.close()
