"""Retomada de grupo: serviço e persistência reais, inferência sintética."""

import re
import sqlite3
from contextlib import closing
from datetime import timedelta
from threading import Event

import pytest
from test_adaptive_group_dialogue import GREETING, _host, _observe_reads
from test_durable_conversation_service import identity
from test_group_send_once import root_message
from test_web_group_chat_flow import replies, roster

from apps.jarvis_api.contracts import LocalWebRejected
from shared.group_chat import group_request_id


def _join(service):
    service._worker.join(15)
    assert not service._worker.is_alive()


def _interrupt(root, monkeypatch, *, second_started=False):
    """Perder o host na fronteira do segundo envio, sem fabricar linhas no banco."""
    owner = identity("a")
    with _host(root, maximum=12) as (service, profile, peer):
        first, second, group = roster(service, owner)
        targets = [first["agent_id"], second["agent_id"]]
        values = {**root_message(group, targets), "content": GREETING}
        coordinator = type(service._group_chat(owner).coordinator)
        begin = coordinator.chat_begin_recipient
        attempts = []
        interrupted = []

        def stop_at_second(*args, **kwargs):
            attempts.append(True)
            if len(attempts) == 2:
                if second_started:
                    begin(*args, **kwargs)
                interrupted.append(True)
                raise RuntimeError("Interrupção sintética do host")
            return begin(*args, **kwargs)

        def no_terminal_receipt(*args, **kwargs):
            # O finally do worker não sobreviveria à perda do processo.
            raise RuntimeError("Host indisponível")

        with monkeypatch.context() as lost:
            lost.setattr(coordinator, "chat_begin_recipient", stop_at_second)
            lost.setattr(coordinator, "chat_finish_run", no_terminal_receipt)
            run = service.group_send(owner, **values)
            _join(service)
        assert len(attempts) == 2 and interrupted == [True]
        assert len(peer.payloads) == profile.application_turns_reserved == 1
        assert peer.payloads[0]["agent_context"]["agent_id"] == targets[0]
    return values, run["run_id"]


def _confirmation(plan):
    return dict(consent=True, proof=plan["proof"], recipient_ids=plan["pending_ids"])


def test_acknowledge_cancellation_only_after_persisting_before_dispatch(tmp_path, monkeypatch):
    owner = identity("a")
    released = Event()
    with _host(tmp_path) as (service, profile, peer):
        author, reviewer, group = roster(service, owner)
        values = root_message(group, [author["agent_id"], reviewer["agent_id"]])
        manager = service._group_chat(owner)
        work = manager._execute

        def held(*args):
            if released.wait(15):
                work(*args)

        monkeypatch.setattr(manager, "_execute", held)
        run_id = service.group_send(owner, **values)["run_id"]
        try:
            receipt = service.group_cancel(owner, run_id)
            assert receipt["status"] == "cancelled"
            assert manager.coordinator.chat_get_run(run_id=run_id)["status"] == "cancelled"
        finally:
            released.set()
            _join(service)
        assert not peer.payloads and profile.application_turns_reserved == 0
    with _host(tmp_path) as (service, profile, peer):
        later = identity("b")
        assert service.group_run(later, run_id) == receipt
        with pytest.raises(LocalWebRejected):
            service.group_resume_plan(later, group["group_id"], run_id)
        assert not peer.payloads and not profile.application_turns_reserved


def test_only_unstarted_recipient_runs_after_new_consent_on_restart(tmp_path, monkeypatch):
    reads = _observe_reads(monkeypatch)
    values, run_id = _interrupt(tmp_path, monkeypatch)
    group_id, targets = values["group_id"], values["recipient_ids"]
    owner = identity("b")
    with _host(tmp_path, maximum=12) as (service, profile, peer):
        assert service.group_run(owner, run_id)["status"] == "unknown"
        before = service.group_chat(owner, group_id)
        human, first = before["messages"]
        assert human["speaker_agent_id"] is None and human["content"] == GREETING
        assert first["speaker_agent_id"] == targets[0]
        plan = service.group_resume_plan(owner, group_id, run_id)
        assert re.fullmatch("[0-9a-f]{64}", plan["proof"])
        assert plan == dict(
            schema_version="jarvis-group-resume-v1", group_id=group_id, run_id=run_id,
            message_id=human["message_id"], recipient_ids=targets, completed_ids=targets[:1],
            pending_ids=targets[1:], remaining_calls=11, proof=plan["proof"],
        )
        confirm = _confirmation(plan)
        proof = plan["proof"]
        changed = ("0" if proof[0] != "0" else "1") + proof[1:]
        for invalid in (dict(proof=changed), dict(consent=False), dict(consent=1),
                        dict(recipient_ids=targets), dict(recipient_ids=targets[:1])):
            with pytest.raises(LocalWebRejected):
                service.group_resume(owner, group_id, run_id, **{**confirm, **invalid})
        assert service.group_chat(owner, group_id) == before
        assert not peer.payloads and not profile.application_turns_reserved

        resumed = service.group_resume(owner, group_id, run_id, **confirm)
        assert resumed["schema_version"] == "jarvis-group-run-v1"
        assert resumed["run_id"] == run_id
        _join(service)
        final = service.group_run(owner, run_id)
        assert final["status"] == "completed" and final["recipient_ids"] == targets
        assert service.group_cancel(owner, run_id) == final
        assert service.group_send(owner, **values) == final
        after = service.group_chat(owner, group_id)
        assert len(after["runs"]) == 1 and len(after["messages"]) == 3
        assert after["messages"][:2] == [human, first]
        assert [row["speaker_agent_id"] for row in replies(after)] == targets
        assert len(peer.payloads) == profile.application_turns_reserved == 1
        assert peer.payloads[0]["agent_context"]["agent_id"] == targets[1]
        assert peer.payloads[0]["query"] == GREETING

    with _host(tmp_path, maximum=12) as (service, profile, peer):
        fresh = identity("c")
        assert service.group_run(fresh, run_id) == final
        assert service.group_chat(fresh, group_id) == after
        assert not peer.payloads and not profile.application_turns_reserved
    assert not reads


def test_proof_cannot_cross_paired_principal_or_move_the_room(tmp_path, monkeypatch):
    values, run_id = _interrupt(tmp_path, monkeypatch)
    owner = identity("b")
    with _host(tmp_path, maximum=12) as (service, profile, peer):
        group_id = values["group_id"]
        plan = service.group_resume_plan(owner, group_id, run_id)
        with pytest.raises(LocalWebRejected):
            service.group_resume(identity("c"), group_id, run_id, **_confirmation(plan))
        other = service.agent_group_create(
            owner, title="Controle", agent_ids=values["recipient_ids"],
        )
        alternate = next(g["group_id"] for g in other["groups"] if g["group_id"] != group_id)
        with pytest.raises(LocalWebRejected):
            service.group_resume(owner, alternate, run_id, **_confirmation(plan))
        assert service.group_run(owner, run_id)["status"] == "unknown"
        assert not peer.payloads and profile.application_turns_reserved == 0


def test_disabling_adaptive_groups_keeps_existing_receipt_readable_but_no_resume(
    tmp_path, monkeypatch,
):
    values, run_id = _interrupt(tmp_path, monkeypatch)
    owner = identity("b")
    with _host(tmp_path, enabled=False, maximum=12) as (service, profile, peer):
        assert service.group_send(owner, **values)["status"] == "unknown"
        with pytest.raises(LocalWebRejected):
            service.group_resume_plan(owner, values["group_id"], run_id)
        assert service.group_cancel(owner, run_id)["status"] == "cancelled"
        assert not peer.payloads and profile.application_turns_reserved == 0


@pytest.mark.parametrize("stop", ["cancelled", "expired"])
def test_confirmation_cannot_reopen_cancelled_or_expired_run(tmp_path, monkeypatch, stop):
    from apps.jarvis_api import group_chat_resume

    values, run_id = _interrupt(tmp_path, monkeypatch)
    owner, group_id = identity("b"), values["group_id"]
    with _host(tmp_path, maximum=12) as (service, profile, peer):
        before = service.group_chat(owner, group_id)
        plan = service.group_resume_plan(owner, group_id, run_id)
        if stop == "cancelled":
            assert service.group_cancel(owner, run_id)["status"] == "cancelled"
        else:
            # O orçamento de tempo é do pedido original, não da nova confirmação.
            later = group_chat_resume._utcnow() + timedelta(seconds=111)
            monkeypatch.setattr(group_chat_resume, "_utcnow", lambda: later)
        with pytest.raises(LocalWebRejected):
            service.group_resume(owner, group_id, run_id, **_confirmation(plan))
        if stop == "cancelled":
            assert service.group_run(owner, run_id)["status"] == "cancelled"
        assert service.group_chat(owner, group_id)["messages"] == before["messages"]
        assert not peer.payloads and not profile.application_turns_reserved


def test_started_without_reply_is_uncertain_not_pending(tmp_path, monkeypatch):
    values, run_id = _interrupt(tmp_path, monkeypatch, second_started=True)
    owner, group_id = identity("b"), values["group_id"]
    with _host(tmp_path, maximum=12) as (service, profile, peer):
        before = service.group_chat(owner, group_id)
        assert service.group_run(owner, run_id)["status"] == "unknown"
        assert [row["speaker_agent_id"] for row in replies(before)] == values["recipient_ids"][:1]
        with pytest.raises(LocalWebRejected):
            service.group_resume_plan(owner, group_id, run_id)
        assert service.group_chat(owner, group_id) == before
        assert service.group_cancel(owner, run_id)["status"] == "cancelled"
        assert not peer.payloads and not profile.application_turns_reserved


def test_newer_core_log_blocks_confirmation_after_plan_without_dispatch(tmp_path, monkeypatch):
    values, run_id = _interrupt(tmp_path, monkeypatch)
    owner, group_id = identity("b"), values["group_id"]
    with _host(tmp_path, maximum=12) as (service, profile, peer):
        plan = service.group_resume_plan(owner, group_id, run_id)
        first, second = (group_request_id(run_id, key) for key in values["recipient_ids"])
        with closing(sqlite3.connect(service.runtime_dir / "events.db")) as db, db:
            inserted = db.execute(
                "INSERT INTO internal_events "
                "SELECT 'later-entry',event_name,timestamp,source_service,payload,?,?,"
                "session_id,mission_id,operation_id,tags FROM internal_events "
                "WHERE request_id=? AND event_name='input_received' LIMIT 1",
                (second, second, first),
            )
            assert inserted.rowcount == 1
        with pytest.raises(LocalWebRejected):
            service.group_resume(owner, group_id, run_id, **_confirmation(plan))
        assert service.group_run(owner, run_id)["status"] == "unknown"
        assert not peer.payloads and not profile.application_turns_reserved
