"""Adaptive local wire: missing USER records cannot support a found proposal."""

import json

import pytest
from inference_service.chat_completions_provider import ChatCompletionsInferenceProvider
from inference_service.local_chat_transport import LocalChatTransportError, _request_bytes
from inference_service.tool_loop_format import tool_loop_format_state, tool_loop_response_format
from test_grounded_recall_inference import Peer, context, infer
from test_harness_reply_format import CHOICE, MODEL, UNKNOWN, completion

from shared.model_tool_loop import (
    ToolAuthorization,
    ToolLoopContext,
    ToolObservation,
    call_fingerprint,
    run_tool_loop,
)


def adaptive(count=0, *, history=False):
    value = context(count, with_history=history)
    progress = value["continuation"]
    progress["required_unread_resource_ids"] = []
    if count < 2:
        progress.update(
            allowed_response_kinds=list(CHOICE) if count == 0 else ["tool_call", "final"],
            suggested_next_action="choose",
        )
    return value


@pytest.mark.parametrize("hermes", [False, True])
@pytest.mark.parametrize("count,kinds", [(0, CHOICE), (1, ("tool_call", "final")), (2, ("final",))])
def test_only_adaptive_empty_history_uses_closed_missing_recall(count, kinds, hermes):
    value = adaptive(count)
    result, peer = infer(value, hermes=hermes)
    assert result.status == "completed" and len(peer.calls) == 1
    wire = json.loads(_request_bytes(peer.calls[0], 1_000_000))
    schema = wire["response_format"]
    assert tool_loop_format_state(schema) == ("jarvis_tool_loop_no_history_v1", kinds)
    branch = schema["json_schema"]["schema"]["anyOf"][-1]
    assert "recall" in branch["required"]
    recall = branch["properties"]["recall"]
    assert recall == {
        "type": "object", "additionalProperties": False,
        "properties": {"status": {"enum": ["not_found"]}, "value": {"type": "null"},
                       "quote": {"type": "null"}, "source_id": {"type": "null"}},
        "required": ["status", "value", "source_id", "quote"],
    }
    recall["properties"]["value"] = {"type": "string"}
    with pytest.raises(ValueError, match="invalid_chat_response_format"):
        tool_loop_format_state(schema)

    original = tool_loop_response_format(kinds, grounded_recall=True)
    old = adaptive(count)
    del old["continuation"]["required_unread_resource_ids"]
    for other in (old, adaptive(count, history=True)):
        result, peer = infer(other, hermes=hermes)
        assert result.status == "completed"
        assert json.loads(_request_bytes(peer.calls[0], 1_000_000))["response_format"] == original


@pytest.mark.parametrize("hermes", [False, True])
@pytest.mark.parametrize("count", [0, 1, 2])
def test_transport_rejects_swapping_valid_schema_families(count, hermes):
    _, empty = infer(adaptive(count), hermes=hermes)
    _, history = infer(adaptive(count, history=True), hermes=hermes)
    first, second = empty.calls[0], history.calls[0]
    first["response_format"], second["response_format"] = (
        second["response_format"], first["response_format"],
    )
    for payload in (first, second):
        with pytest.raises(LocalChatTransportError, match="invalid_request_payload"):
            _request_bytes(payload, 1_000_000)
    if count == 2:
        first["response_format"] = tool_loop_response_format(("final",))
        with pytest.raises(LocalChatTransportError, match="invalid_request_payload"):
            _request_bytes(first, 1_000_000)


def test_provider_detects_replacement_with_valid_wider_template_after_send():
    wider = tool_loop_response_format(CHOICE, grounded_recall=True)
    peer = Peer(lambda payload: payload.update(response_format=wider))
    result, peer = infer(adaptive(), peer=peer)
    assert len(peer.calls) == 1 and result.error_code == "request_changed" and not result.text


@pytest.mark.parametrize("grounded", [False, True])
def test_simple_legacy_phase_does_not_require_an_adaptive_catalog(grounded):
    value = {"continuation": {"allowed_response_kinds": ["final"]}}
    if grounded:
        value["conversation_recall"] = adaptive()["conversation_recall"]
    result, peer = infer(value)
    assert result.status == "completed"
    wire = json.loads(_request_bytes(peer.calls[0], 1_000_000))
    assert json.loads(wire["messages"][-1]["content"]) == value
    assert wire["response_format"] == tool_loop_response_format(
        ("final",), grounded_recall=grounded,
    )


@pytest.mark.parametrize("bad", [None, False, "x", [True], ["foreign"], ["documentation"]])
def test_invalid_required_unread_projection_fails_before_io(bad):
    value = adaptive(1)
    value["continuation"]["required_unread_resource_ids"] = bad
    result, peer = infer(value)
    assert result.error_code == "invalid_request_payload" and not peer.calls


def test_pending_reads_cannot_advertise_reply_or_override_exhausted_budget():
    value = adaptive()
    phase = value["continuation"]
    phase.update(required_unread_resource_ids=["observability"])
    result, peer = infer(value)
    assert result.error_code == "invalid_request_payload" and not peer.calls
    phase.update(allowed_response_kinds=["tool_call"], suggested_next_action="read_unread_report")
    for bad in (["observability", "documentation"], ["observability", "observability"]):
        phase["required_unread_resource_ids"] = bad
        result, peer = infer(value)
        assert result.error_code == "invalid_request_payload" and not peer.calls
    value = adaptive(1)
    value["continuation"].update(
        required_unread_resource_ids=["observability"], remaining_tool_calls=0,
        allowed_response_kinds=["final"], suggested_next_action="finalize",
        suggested_call_id=None, final_required=True,
    )
    result, peer = infer(value)
    assert result.status == "completed"
    assert tool_loop_format_state(peer.calls[0]["response_format"])[1] == ("final",)


@pytest.mark.parametrize("forged", [False, True])
def test_real_loop_without_history_requires_both_reads_then_checks_recall(forged):
    task = ToolLoopContext("wire", "Compare.", "binding", ("a", "b"))
    phases, reads, pending = [], [], []

    def transport(payload, **_):
        wire = json.loads(_request_bytes(payload, 1_000_000))
        phase = json.loads(wire["messages"][-1]["content"])["continuation"]
        pending.append(phase["required_unread_resource_ids"])
        phases.append(tool_loop_format_state(wire["response_format"]))
        if len(phases) < 3:
            assert wire["response_format"] == tool_loop_response_format(
                ("tool_call",), grounded_recall=True,
            )
            resource = pending[-1][0]
            return completion({
                "kind": "tool_call", "call_id": "read-" + resource,
                "tool": "read_local_report", "arguments": {"resource_id": resource},
            })
        return completion({
            "kind": "final", "analysis": "Both reports say 7.",
            "citations": [{"call_id": "read-" + key, "quote": "value is 7"} for key in reads],
            "recall": {"status": "found", "source_id": "recall-" + "1" * 64,
                       "value": "7", "quote": "value is 7"} if forged else UNKNOWN,
        })

    def execute(call, approval):
        reads.append(call.resource_id)
        return ToolObservation(call.call_id, call.tool, call.resource_id,
                               approval.fingerprint, "The value is 7.")

    provider = ChatCompletionsInferenceProvider(
        model=MODEL, transport=transport, structured_tool_output=True,
    )
    result = run_tool_loop(
        provider, model=MODEL, context=task, max_tool_calls=2,
        authorize=lambda call: ToolAuthorization("allow", call_fingerprint(task, call)),
        execute=execute, eligible=lambda: True, emit=lambda *_: None,
        expected_provider_id=provider.provider_id, expected_evidence_mode="injected_transport",
        grounded_recall=True, required_reports=("b", "a"),
    )
    assert pending == [["a", "b"], ["b"], []] and reads == ["a", "b"]
    assert phases[-1] == ("jarvis_tool_loop_no_history_v1", ("final",))
    if forged:
        assert result.error_code == "invalid_recall_message" and not result.analysis
    else:
        assert result.status == "completed" and len(result.citations) == 2
