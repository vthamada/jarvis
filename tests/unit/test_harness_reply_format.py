"""Bound first-turn reply/read selection using synthetic host data and injected transport."""

import json

import pytest
from inference_service.chat_completions_provider import ChatCompletionsInferenceProvider
from inference_service.local_chat_transport import LocalChatTransportError, _request_bytes
from inference_service.tool_loop_format import tool_loop_format_state, tool_loop_response_format

from shared.conversation_recall import conversation_recall_payload, records_from_history
from shared.model_inference import InferenceMessage, InferenceRequest
from shared.model_tool_loop import (
    ToolAuthorization,
    ToolHistoryTurn,
    ToolLoopContext,
    ToolObservation,
    call_fingerprint,
    run_tool_loop,
)

MODEL = "qwen3:4b-instruct"
CHOICE = ("tool_call", "reply")
UNKNOWN = {"status": "not_found", "value": None, "source_id": None, "quote": None}


def completion(content):
    return json.dumps({
        "object": "chat.completion", "model": MODEL, "id": "fixture",
        "choices": [{"index": 0, "finish_reason": "stop",
                     "message": {"role": "assistant", "content": json.dumps(content)}}],
    }).encode()


def context():
    query = "O que mudou desde ontem?"
    return {
        "query": query,
        "available_resource_ids": ["a", "b"],
        "tool": {"name": "read_local_report", "read_only": True},
        "observations": [],
        "conversation_recall": conversation_recall_payload(
            records_from_history((), "c" * 64, query),
        ),
        "continuation": {
            "step": 1, "remaining_tool_calls": 2, "used_call_ids": [],
            "observed_resource_ids": [], "unread_resource_ids": ["a", "b"],
            "allowed_response_kinds": list(CHOICE), "final_required": False,
            "suggested_next_action": "choose", "suggested_call_id": "read-report-1",
        },
    }


def infer(value, *, hermes=False, mutate=False):
    wires = []

    def transport(payload, **_):
        wires.append(json.loads(_request_bytes(payload, 1_000_000)))
        if mutate:
            payload["response_format"] = tool_loop_response_format(
                ("tool_call",), grounded_recall=True,
            )
        return completion({"kind": "reply", "reply": "Olá!", "recall": UNKNOWN})

    provider = ChatCompletionsInferenceProvider(
        model=MODEL, transport=transport, structured_tool_output=True, hermes_context=hermes,
    )
    request = InferenceRequest(
        "turn-1", MODEL, (InferenceMessage("user", json.dumps(value)),), "Host", 30, 8000,
    )
    return provider.infer(request), wires


@pytest.mark.parametrize("hermes", [False, True])
def test_grounded_first_step_can_reply_without_a_read(hermes):
    result, requests = infer(context(), hermes=hermes)
    assert result.status == "completed" and len(requests) == 1
    assert json.loads(result.text)["reply"] == "Olá!"
    schema = requests[0]["response_format"]
    assert tool_loop_format_state(schema) == ("jarvis_tool_loop_recall_v1", CHOICE)
    read, reply = schema["json_schema"]["schema"]["anyOf"]
    assert read["properties"]["kind"]["enum"] == ["tool_call"]
    assert reply["properties"]["kind"]["enum"] == ["reply"]
    assert set(reply["properties"]) == set(reply["required"]) == {"kind", "reply", "recall"}
    assert reply["additionalProperties"] is False
    assert reply["properties"]["reply"] == {"type": "string", "minLength": 1, "maxLength": 4000}
    final = tool_loop_response_format(("final",), grounded_recall=True)
    expected = final["json_schema"]["schema"]["anyOf"][0]["properties"]["recall"]
    assert reply["properties"]["recall"] == expected
    reply["properties"]["reply"]["maxLength"] = 4001
    with pytest.raises(ValueError, match="invalid_chat_response_format"):
        tool_loop_format_state(schema)


@pytest.mark.parametrize("key,bad", [
    ("step", 2), ("step", True), ("remaining_tool_calls", 0), ("remaining_tool_calls", True),
    ("remaining_tool_calls", 4), ("used_call_ids", ["read-1"]),
    ("observed_resource_ids", ["a"]), ("unread_resource_ids", ["b"]),
    ("final_required", True), ("suggested_next_action", "read_unread_report"),
    ("suggested_call_id", "foreign"), ("allowed_response_kinds", ["reply"]),
    ("allowed_response_kinds", ["tool_call", "final"]),
])
def test_conflicting_first_step_is_rejected_before_transport(key, bad):
    value = context()
    value["continuation"][key] = bad
    result, requests = infer(value)
    assert not requests and result.error_code == "invalid_request_payload"


def test_choice_cannot_be_ungrounded_or_forged_after_an_observation():
    with pytest.raises(ValueError, match="invalid_chat_response_format"):
        tool_loop_response_format(CHOICE)
    value = context()
    del value["conversation_recall"]
    result, requests = infer(value)
    assert not requests and result.error_code == "invalid_request_payload"
    value = context()
    value["observations"].append({
        "call_id": "one", "resource_id": "a", "tool": "read_local_report", "text": "4",
    })
    result, requests = infer(value)
    assert not requests and result.error_code == "invalid_request_payload"


def test_required_source_and_later_steps_never_advertise_reply():
    value = context()
    progress = value["continuation"]
    progress.update(
        allowed_response_kinds=["tool_call"], suggested_next_action="read_unread_report",
    )
    _, requests = infer(value)
    assert tool_loop_format_state(requests[0]["response_format"])[1] == ("tool_call",)
    value["observations"].append({
        "call_id": "one", "resource_id": "a", "tool": "read_local_report", "text": "4",
    })
    progress.update(
        step=2, remaining_tool_calls=1, used_call_ids=["one"], observed_resource_ids=["a"],
        unread_resource_ids=["b"], allowed_response_kinds=["tool_call", "final"],
        suggested_next_action="choose", suggested_call_id="read-report-2",
    )
    _, requests = infer(value)
    assert tool_loop_format_state(requests[0]["response_format"])[1] == ("tool_call", "final")
    progress["allowed_response_kinds"] = list(CHOICE)
    result, requests = infer(value)
    assert not requests and result.error_code == "invalid_request_payload"


def test_transport_cannot_swap_the_selected_phase_for_another_valid_template():
    result, requests = infer(context(), mutate=True)
    assert len(requests) == 1
    assert result.status == "failed" and result.error_code == "request_changed"
    assert result.text == ""


@pytest.mark.parametrize("key,bad", [
    ("available_resource_ids", []), ("available_resource_ids", ["a", "a"]),
    ("tool", {"name": "read_local_report", "read_only": 1}),
    ("tool", {"name": "publish_report", "read_only": False}),
    ("observations", None),
])
def test_choice_rejects_malformed_host_catalog_before_transport(key, bad):
    value = context()
    value[key] = bad
    result, requests = infer(value)
    assert not requests and result.error_code == "invalid_request_payload"


@pytest.mark.parametrize("hermes", [False, True])
def test_direct_transport_rejects_a_valid_reply_template_on_a_different_phase(hermes):
    _, requests = infer(context(), hermes=hermes)
    payload = requests[0]
    message = payload["messages"][-1]
    message["content"] = message["content"].replace('"choose"', '"read_unread_report"')
    with pytest.raises(LocalChatTransportError, match="invalid_request_payload"):
        _request_bytes(payload, 1_000_000)


@pytest.mark.parametrize("catalog,required,reads,expected", [
    (("a", "b"), (), False, [CHOICE]),
    (("a", "b"), (), True, [CHOICE, ("tool_call", "final")]),
    (("a",), ("a",), True, [("tool_call",), ("final",)]),
    (("a", "b"), ("a",), False, [("tool_call",)]),
])
@pytest.mark.parametrize("hermes", [False, True])
def test_real_loop_uses_the_selected_schema_and_checks_endpoint_proposals(
    catalog, required, reads, expected, hermes,
):
    phases, executions = [], []
    task = ToolLoopContext(
        "req-wire", "O que mudou?", "binding-wire", catalog,
        history=(ToolHistoryTurn("Olá.", "Olá!"),),
    )

    def execute(call, approval):
        executions.append(call.resource_id)
        return ToolObservation(call.call_id, call.tool, call.resource_id,
                               approval.fingerprint, "The value is 7.")

    def transport(payload, **_):
        wire = json.loads(_request_bytes(payload, 1_000_000))
        phases.append(tool_loop_format_state(wire["response_format"])[1])
        if not reads:
            # An endpoint can ignore the hint. The real loop must refuse
            # this reply if a source is required, not invent an observation.
            return completion({"kind": "reply", "reply": "Olá!", "recall": UNKNOWN})
        if len(phases) == 1:
            return completion({"kind": "tool_call", "call_id": "r1", "tool": "read_local_report",
                               "arguments": {"resource_id": "a"}})
        return completion({"kind": "final", "analysis": "O valor é 7.", "recall": UNKNOWN,
                           "citations": [{"call_id": "r1", "quote": "value is 7"}]})

    provider = ChatCompletionsInferenceProvider(
        model=MODEL, transport=transport, structured_tool_output=True, hermes_context=hermes,
    )
    outcome = run_tool_loop(
        provider, model=MODEL, context=task, max_tool_calls=2,
        authorize=lambda call: ToolAuthorization("allow", call_fingerprint(task, call)),
        execute=execute, eligible=lambda: True, emit=lambda *_: None,
        expected_provider_id=provider.provider_id, expected_evidence_mode="injected_transport",
        grounded_recall=True, required_reports=required,
    )
    assert phases == expected
    assert executions == (["a"] if reads else [])
    if required and not reads:
        assert outcome.status != "completed" and not outcome.reply
    else:
        assert outcome.status == "completed", outcome.error_code
        if reads:
            assert outcome.analysis == "O valor é 7." and outcome.citations[0].quote == "value is 7"
        else:
            assert outcome.reply == "Olá!" and not outcome.observations
