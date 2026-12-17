"""Envio por etapas com confirmação humana, persistência real e peer sintético."""

import re
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from memory_service import collaboration
from test_adaptive_group_dialogue import GREETING, _host
from test_durable_conversation_service import identity
from test_group_resume_flow import _interrupt, _join
from test_group_send_once import root_message
from test_web_group_chat_flow import replies, roster

from apps.jarvis_api import group_chat_resume
from apps.jarvis_api.contracts import LocalWebRejected


def _request(service, owner, *, three=False):
    first, second, group = roster(service, owner)
    ids = [first["agent_id"], second["agent_id"]]
    if three:
        agents = service.agent_create(owner, name="Editor", role="Resuma.", model_ref="default")
        ids.append(next(a["agent_id"] for a in agents["agents"] if a["agent_id"] not in ids))
        rooms = service.agent_group_create(owner, title="Trio", agent_ids=ids)
        group = next(g for g in rooms["groups"] if g["title"] == "Trio")
    return {**root_message(group, ids), "content": GREETING, "staged": True}


def _paused(service, owner, values, run_id, done):
    group_id, targets = values["group_id"], values["recipient_ids"]
    status = service.group_run(owner, run_id)
    inbox = service.group_interruptions(owner, group_id)
    entry, = inbox["runs"]
    for receipt in (status, entry):
        assert receipt["run_id"] == run_id
        assert receipt["status"] == "paused" and receipt["error_code"] is None
    assert service.group_send(owner, **values) == status
    page = service.group_chat(owner, group_id)
    assert len(page["messages"]) == done + 1
    assert [row["speaker_agent_id"] for row in replies(page)] == targets[:done]
    plan = service.group_resume_plan(owner, group_id, run_id)
    assert plan == dict(
        schema_version="jarvis-group-resume-v1", group_id=group_id, run_id=run_id,
        message_id=page["messages"][0]["message_id"], recipient_ids=targets,
        completed_ids=targets[:done], pending_ids=targets[done:], staged=True,
        remaining_calls=3 - done, proof=plan["proof"],
    )
    assert re.fullmatch("[0-9a-f]{64}", plan["proof"])
    return dict(consent=True, proof=plan["proof"], recipient_ids=targets[done:done + 1])


def _at(monkeypatch, instant):
    # Avançar também o relógio de updated_at para detectar prazos renovados a cada etapa.
    monkeypatch.setattr(group_chat_resume, "_utcnow", lambda: instant)
    monkeypatch.setattr(collaboration, "_now", lambda: instant.isoformat(timespec="microseconds"))


@pytest.mark.parametrize("hours", [23, 24])
def test_one_recipient_per_consent_and_original_budget_and_deadline(tmp_path, monkeypatch, hours):
    owner = identity("a")
    with _host(tmp_path, maximum=3) as (service, profile, peer):
        values = _request(service, owner, three=True)
        group_id, targets = values["group_id"], values["recipient_ids"]
        run_id = service.group_send(owner, **values)["run_id"]
        _join(service)
        first = _paused(service, owner, values, run_id, 1)
        with pytest.raises(LocalWebRejected):
            service.group_send(owner, **{k: v for k, v in values.items() if k != "staged"})
        for bad in (dict(consent=False), dict(proof=""), dict(recipient_ids=targets[1:]),
                    dict(recipient_ids=targets[2:])):
            with pytest.raises(LocalWebRejected):
                service.group_resume(owner, group_id, run_id, **{**first, **bad})
        assert len(peer.payloads) == profile.application_turns_reserved == 1

        human = service.group_chat(owner, group_id)["messages"][0]
        origin = datetime.fromisoformat(human["created_at"])
        _at(monkeypatch, origin + timedelta(hours=6))
        # The task may outlive the view. An old preview must never suffice.
        with pytest.raises(LocalWebRejected):
            service.group_resume(owner, group_id, run_id, **first)
        renewed = _paused(service, owner, values, run_id, 1)
        assert renewed["proof"] != first["proof"]
        service.group_resume(owner, group_id, run_id, **renewed)
        _join(service)
        second = _paused(service, owner, values, run_id, 2)
        with pytest.raises(LocalWebRejected):
            service.group_resume(owner, group_id, run_id, **{**second, "proof": first["proof"]})
        assert [p["agent_context"]["agent_id"] for p in peer.payloads] == targets[:2]

    _at(monkeypatch, origin + timedelta(hours=23))
    owner = identity("b")
    with _host(tmp_path, maximum=3) as (service, profile, peer):
        confirm = _paused(service, owner, values, run_id, 2)
        assert not peer.payloads and not profile.application_turns_reserved
        if hours == 24:
            _at(monkeypatch, origin + timedelta(hours=24))
            with pytest.raises(LocalWebRejected):
                service.group_resume(owner, group_id, run_id, **confirm)
            assert not peer.payloads and not profile.application_turns_reserved
            return
        service.group_resume(owner, group_id, run_id, **confirm)
        _join(service)
        result = service.group_run(owner, run_id)
        assert result["status"] == "completed" and service.group_send(owner, **values) == result
        assert service.group_interruptions(owner, group_id)["runs"] == []
        page = service.group_chat(owner, group_id)
        assert len(page["messages"]) == 4 and page["messages"][0] == human
        assert [row["speaker_agent_id"] for row in replies(page)] == targets
        assert len(peer.payloads) == profile.application_turns_reserved == 1
        assert peer.payloads[0]["agent_context"]["agent_id"] == targets[2]


def test_staging_requires_explicit_keyed_batch_and_can_be_cancelled(tmp_path):
    owner = identity("a")
    with _host(tmp_path, maximum=3) as (service, profile, peer):
        values = _request(service, owner)
        group_id = values["group_id"]
        one, two = values["recipient_ids"]
        for bad in (dict(staged=1), dict(send_key=None), dict(coverage="all_authorized"),
                    dict(content=f"@{two} @{one} Olá!"),
                    dict(recipient_ids=values["recipient_ids"][:1]),
                    dict(recipient_ids=[], content='@Pesquisador @"Revisor técnico" Olá!'),
                    dict(parent_message_id="chat-message-" + "a" * 32, delegation_consent=True)):
            with pytest.raises(LocalWebRejected):
                service.group_send(owner, **{**values, **bad})
        assert service.group_chat(owner, group_id)["messages"] == []
        run_id = service.group_send(owner, **values)["run_id"]
        _join(service)
        confirm = _paused(service, owner, values, run_id, 1)
        assert service.group_cancel(owner, run_id)["status"] == "cancelled"
        with pytest.raises(LocalWebRejected):
            service.group_resume(owner, group_id, run_id, **confirm)
        assert len(peer.payloads) == profile.application_turns_reserved == 1
    with _host(tmp_path, enabled=False) as (service, profile, peer):
        owner = identity("b")
        assert service.group_run(owner, run_id)["status"] == "cancelled"
        with pytest.raises(LocalWebRejected):
            service.group_send(owner, **{**values, "send_key": "d" * 32})
        assert not peer.payloads and not profile.application_turns_reserved


def test_loss_after_second_inference_is_not_a_resumable_pause(tmp_path, monkeypatch):
    owner = identity("a")
    with _host(tmp_path, maximum=3) as (service, profile, peer):
        values = _request(service, owner)
        group_id = values["group_id"]
        run_id = service.group_send(owner, **values)["run_id"]
        _join(service)
        confirm = _paused(service, owner, values, run_id, 1)
        coordinator = type(service._group_chat(owner).coordinator)

        def lost(*args, **kwargs):
            raise RuntimeError("Sem recibo terminal após a segunda inferência")

        with monkeypatch.context() as crash:
            crash.setattr(coordinator, "chat_publish_reply", lost)
            crash.setattr(coordinator, "chat_finish_run", lost)
            service.group_resume(owner, group_id, run_id, **confirm)
            _join(service)
        assert len(peer.payloads) == profile.application_turns_reserved == 2
    with _host(tmp_path, maximum=3) as (service, profile, peer):
        owner = identity("b")
        assert service.group_run(owner, run_id)["status"] == "unknown"
        with pytest.raises(LocalWebRejected):
            service.group_resume_plan(owner, group_id, run_id)
        assert len(replies(service.group_chat(owner, group_id))) == 1
        assert not peer.payloads and not profile.application_turns_reserved


def test_regular_interrupted_send_retains_110_second_limit(tmp_path, monkeypatch):
    values, run_id = _interrupt(tmp_path, monkeypatch)
    owner, group_id = identity("b"), values["group_id"]
    with _host(tmp_path, maximum=12) as (service, profile, peer):
        human = service.group_chat(owner, group_id)["messages"][0]
        origin = datetime.fromisoformat(human["created_at"])
        _at(monkeypatch, origin + timedelta(seconds=109))
        # Control both clocks in the resume module only. A slow filesystem
        # must not consume the last second of this synthetic time boundary.
        ticks = iter((10.0, 10.999, 20.0, 21.0, 30.0))
        monkeypatch.setattr(group_chat_resume, "time", SimpleNamespace(
            monotonic=lambda: next(ticks)))
        plan = service.group_resume_plan(owner, group_id, run_id)
        assert "staged" not in plan
        # Remaining second consumed while computing proof, wall clock unchanged.
        with pytest.raises(LocalWebRejected, match="group_chat_timed_out"):
            service.group_resume_plan(owner, group_id, run_id)
        _at(monkeypatch, origin + timedelta(seconds=110))
        with pytest.raises(LocalWebRejected, match="group_chat_timed_out"):
            service.group_resume_plan(owner, group_id, run_id)
        assert not peer.payloads and not profile.application_turns_reserved
