"""Content-free group failure receipts, using the real Core and SQLite."""

import json
from dataclasses import replace
from types import SimpleNamespace

import pytest
from test_durable_conversation_service import identity
from test_group_chat_review_once import finished, request
from test_group_provider_routing import dispatch, mixed, roster
from test_local_dialogue_tools_web import FOLLOW, QUERY
from test_web_group_chat_flow import replies, send

from apps.jarvis_api import group_chat_service
from apps.jarvis_api.group_chat_execution import _incomplete_reason
from shared.group_chat import group_request_id


@pytest.mark.parametrize(("query", "outcome", "status", "error"), [
    (FOLLOW, "timed_out", "failed", "group_chat_timed_out"),
    (QUERY, "cancelled", "cancelled", "group_chat_cancelled"),
    ("review", "timed_out", "failed", "group_chat_timed_out"),
    ("review", "failed", "failed", "group_chat_unavailable"),
])
def test_local_terminal_reason_persists_without_replay(
    tmp_path, monkeypatch, query, outcome, status, error,
):
    service, native, remote, local, peer = mixed(tmp_path)
    owner = identity("a")
    infer = peer.infer

    def interrupted(value, *, cancellation=None):
        proposal = infer(value, cancellation=cancellation)
        # Provider diagnostics are never authoritative, even if they read like
        # a Core timeout. Only the bound outcome of synthesis can be exposed.
        reason = "timed_out" if outcome == "failed" else "provider_private"
        return replace(proposal, status=outcome, text="", error_code=reason)

    monkeypatch.setattr(peer, "infer", interrupted)
    try:
        a, b, group = roster(service, owner)
        _, initial = send(service, owner, group, "@Remote olá", recipients=[b["agent_id"]])
        args = (request(group, replies(initial)[0], a) if query == "review"
                else dispatch(group, [a["agent_id"]], query))
        receipt = finished(service, owner, args)
        request_id = group_request_id(receipt["run_id"], a["agent_id"])
        event, = service._core.observability_service.repository.list_events(
            request_id=request_id, event_names=("response_synthesized",), limit=2,
        )
        channel = "model_tool_loop" if query == QUERY else "model_dialogue"
        assert event.payload[channel + "_status"] == outcome
        assert (receipt["status"], receipt["error_code"]) == (status, error)
        page = service.group_chat(owner, group["group_id"])
        assert page["runs"][-1] == {k: v for k, v in receipt.items() if k != "schema_version"}
        assert replies(page) == replies(initial)
        assert "provider_private" not in json.dumps(page)
        assert service.group_cancel(owner, receipt["run_id"]) == receipt
        assert native.application_turns_reserved == len(remote.payloads) == 1
        assert local.application_turns_reserved == len(peer.payloads) == 1
    finally:
        service.close()

    restored, native, remote, local, peer = mixed(tmp_path)
    fresh = identity("b")
    try:
        assert restored.group_run(fresh, receipt["run_id"]) == receipt
        assert restored.group_chat(fresh, group["group_id"]) == page
        if "review_key" in args:
            assert restored.group_send(fresh, **args) == receipt
        assert native.application_turns_reserved == local.application_turns_reserved == 0
        assert not remote.payloads and not peer.payloads
    finally:
        restored.close()


def test_batch_deadline_is_not_user_cancellation(tmp_path, monkeypatch):
    service, _, remote, _, peer = mixed(tmp_path)
    owner = identity("a")
    try:
        a, _, group = roster(service, owner)
        clock = iter((0.0, 111.0))
        monkeypatch.setattr(group_chat_service, "time",
                            SimpleNamespace(monotonic=lambda: next(clock)))
        receipt = finished(service, owner, dispatch(group, [a["agent_id"]]))
        assert (receipt["status"], receipt["error_code"]) == ("failed", "group_chat_timed_out")
        assert not remote.payloads and not peer.payloads
    finally:
        service.close()


def test_only_one_consistent_synthesis_can_explain_an_interruption():
    def event(**updates):
        payload = dict(model_dialogue_status="timed_out", model_dialogue_error_code="timed_out",
                       model_tool_loop_status="disabled", model_tool_loop_error_code=None)
        return SimpleNamespace(event_name="response_synthesized", payload=payload | updates)

    assert _incomplete_reason([event()]) == "group_chat_timed_out"
    deadline = event(model_dialogue_error_code="deadline_exceeded")
    assert _incomplete_reason([deadline]) == "group_chat_timed_out"
    cancelled = event(model_dialogue_status="cancelled", model_dialogue_error_code="cancelled")
    assert _incomplete_reason([cancelled]) == "group_chat_cancelled"
    for events in (
        [], [event(), event()], [event(model_dialogue_error_code="cancelled")],
        [event(model_dialogue_error_code="provider_private")],
        [event(model_tool_loop_error_code="cancelled")],
        [event(model_tool_loop_status="cancelled", model_tool_loop_error_code="cancelled")],
    ):
        assert _incomplete_reason(events) == "group_chat_unavailable"


def test_orphan_requires_explicit_cancellation_and_unknown_stored_code_is_not_exposed(tmp_path):
    service, _, remote, _, peer = mixed(tmp_path)
    owner = identity("a")
    try:
        a, _, group = roster(service, owner)
        coordinator = service._group_chat(owner).coordinator

        def admit(char):
            run_id = "group-run-" + char * 32
            coordinator.chat_start_run(
                run_id=run_id, host_id="group-host-" + "c" * 32, group_id=group["group_id"],
                message_id="chat-message-" + char * 32, content=FOLLOW,
                recipient_ids=[a["agent_id"]],
            )
            return run_id

        previous = admit("a")
        coordinator.chat_finish_run(run_id=previous, status="failed",
                                    error_code="group_chat_provider_private")
        assert service.group_run(owner, previous)["error_code"] == "group_chat_unavailable"
        orphan = admit("b")
        assert service.group_run(owner, orphan)["status"] == "unknown"
        receipt = service.group_cancel(owner, orphan)
        assert (receipt["status"], receipt["error_code"]) == ("cancelled", "group_chat_cancelled")
        assert not remote.payloads and not peer.payloads
    finally:
        service.close()
    restored, _, remote, _, peer = mixed(tmp_path)
    try:
        fresh = identity("b")
        assert restored.group_run(fresh, orphan) == receipt
        assert restored.group_run(fresh, previous)["error_code"] == "group_chat_unavailable"
        assert "provider_private" not in json.dumps(restored.group_chat(fresh, group["group_id"]))
        assert not remote.payloads and not peer.payloads
    finally:
        restored.close()
