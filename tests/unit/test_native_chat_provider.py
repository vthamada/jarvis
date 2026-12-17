"""Native external proposals preserve the existing port and Core envelope."""

import copy
import json
from threading import Event

import pytest
from inference_service.chat_completions_provider import ChatCompletionsInferenceProvider
from inference_service.local_chat_transport import (
    LocalChatHttpTransport,
    LocalChatTransportError,
    _request_bytes,
)

from shared.model_inference import InferenceMessage, InferenceRequest

MODEL = "native-synthetic-model"


def host(*, observed=False):
    observations = ([{"call_id": "read-doc", "tool": "read_local_report",
                      "resource_id": "documentation", "text": "13 reviewed; gap fixed."}]
                    if observed else [])
    return {
        "query": "Compare the report; recall my conversational preference if present.",
        "available_resource_ids": ["documentation"],
        "tool": {"name": "read_local_report", "read_only": True},
        "continuation": {
            "step": len(observations) + 1, "remaining_tool_calls": 3 - len(observations),
            "used_call_ids": [item["call_id"] for item in observations],
            "observed_resource_ids": [item["resource_id"] for item in observations],
            "unread_resource_ids": [] if observed else ["documentation"],
            "allowed_response_kinds": ["tool_call", "final"] if observed else ["tool_call"],
            "final_required": False,
            "suggested_next_action": "finalize" if observed else "read_unread_report",
            "suggested_call_id": None if observed else "read-report-1",
        },
        "observations": observations,
    }


def request(*, observed=False):
    return InferenceRequest(
        request_id="native-unit-request", model=MODEL,
        messages=(InferenceMessage("user", json.dumps(host(observed=observed))),),
        instructions="Legacy textual JSON instruction must not conflict with native calls.",
    )


def completion(*, final=False):
    arguments = ({"analysis": "Current report says the gap is fixed.",
                  "citations": [{"call_id": "read-doc", "quote": "gap fixed"}]}
                 if final else {"resource_id": "documentation"})
    return {
        "id": "chatcmpl-native-unit", "object": "chat.completion", "model": MODEL,
        "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {
            "role": "assistant", "content": None, "tool_calls": [{
                "id": "submit-1" if final else "read-doc", "type": "function",
                "function": {"name": "submit_analysis" if final else "read_local_report",
                             "arguments": json.dumps(arguments)},
            }],
        }}],
        "usage": {"prompt_tokens": 12, "completion_tokens": 7, "total_tokens": 19},
    }


class Transport:
    def __init__(self, response=None, mutate=None):
        self.response = response if response is not None else completion()
        self.mutate = mutate
        self.calls = []

    def __call__(self, payload, **controls):
        self.calls.append((copy.deepcopy(payload), controls))
        if self.mutate:
            self.mutate(payload)
        return json.dumps(self.response).encode("utf-8")


def provider(transport, **options):
    return ChatCompletionsInferenceProvider(model=MODEL, transport=transport,
                                           native_tool_calls=True, **options)


@pytest.mark.parametrize("final", [False, True])
def test_native_response_becomes_only_the_existing_core_proposal(final):
    transport = Transport(completion(final=final))
    original = request(observed=final)
    result = provider(transport, temperature=0.7, max_tokens=512).infer(original)
    assert result.status == "completed", result.error_code
    expected = ({"kind": "final", "analysis": "Current report says the gap is fixed.",
                 "citations": [{"call_id": "read-doc", "quote": "gap fixed"}]}
                if final else {"kind": "tool_call", "call_id": "read-doc",
                               "tool": "read_local_report",
                               "arguments": {"resource_id": "documentation"}})
    assert json.loads(result.text) == expected
    assert (result.input_tokens, result.output_tokens) == (12, 7)
    assert result.provider_id == "chat_completions_local"
    payload, controls = transport.calls[0]
    assert len(transport.calls) == 1 and isinstance(controls["cancellation"], Event)
    assert payload["parallel_tool_calls"] is False and "response_format" not in payload
    assert payload["temperature"] == 0.7 and payload["max_tokens"] == 512
    assert original.instructions not in [message.get("content") for message in payload["messages"]]
    assert {"role": "user", "content": host()["query"]} in payload["messages"]
    if final:
        assert payload["messages"][-1] == {
            "role": "tool", "tool_call_id": "read-doc", "content": "13 reviewed; gap fixed.",
        }


def test_legacy_provider_does_not_silently_accept_native_calls():
    transport = Transport()
    result = ChatCompletionsInferenceProvider(model=MODEL, transport=transport).infer(request())
    assert result.status == "failed" and not result.text
    assert "tools" not in transport.calls[0][0]


@pytest.mark.parametrize("change", [
    lambda value: value["choices"][0].update(finish_reason="length"),
    lambda value: value["choices"][0]["message"]["tool_calls"].append(
        copy.deepcopy(value["choices"][0]["message"]["tool_calls"][0])),
    lambda value: value["choices"][0]["message"].update(content="I already executed it."),
    lambda value: value["choices"][0]["message"]["tool_calls"][0]["function"].update(
        name="execute_shell"),
    lambda value: value["choices"][0]["message"]["tool_calls"][0]["function"].update(
        arguments='{"resource_id":"documentation","resource_id":"other"}'),
    lambda value: value["choices"][0]["message"]["tool_calls"][0]["function"].update(
        arguments='{"resource_id":"documentation","extra":"permission"}'),
])
def test_invalid_native_responses_publish_no_partial_text_and_never_retry(change):
    response = completion()
    change(response)
    transport = Transport(response)
    result = provider(transport).infer(request())
    assert result.status == "failed" and result.error_code == "invalid_native_tool_call"
    assert result.text == "" and len(transport.calls) == 1


def test_native_terminal_function_cannot_finish_before_an_observation():
    result = provider(Transport(completion(final=True))).infer(request())
    assert result.status == "failed" and result.error_code == "invalid_native_tool_call"


@pytest.mark.parametrize("mutate", [
    lambda value: value["tools"][0]["function"].update(name="execute_shell"),
    lambda value: value.update(parallel_tool_calls=True),
    lambda value: value["messages"][-1].update(content="Changed context after send."),
    lambda value: value.update(max_tokens=512.0),
])
def test_native_payload_is_bound_across_transport_callbacks(mutate):
    transport = Transport(mutate=mutate)
    result = provider(transport, max_tokens=512).infer(request())
    assert result.status == "failed" and result.error_code == "request_changed"
    assert result.text == "" and len(transport.calls) == 1


@pytest.mark.parametrize("other", [{"structured_tool_output": True}, {"hermes_context": True}])
def test_conflicting_wire_modes_are_refused_during_construction(other):
    with pytest.raises(ValueError, match="invalid_chat_native_tool_calls"):
        provider(Transport(), **other)


def test_native_mode_mutation_cannot_grant_an_alternate_wire():
    transport = Transport()
    selected = provider(transport)
    selected._native_tool_calls = False
    result = selected.infer(request())
    assert result.status == "failed" and result.error_code == "configuration_changed"
    assert not transport.calls


def test_local_transport_requires_its_own_explicit_native_opt_in():
    transport = Transport()
    assert provider(transport).infer(request()).status == "completed"
    payload = transport.calls[0][0]
    with pytest.raises(LocalChatTransportError, match="invalid_request_payload"):
        _request_bytes(payload, 524288)
    raw = _request_bytes(payload, 524288, native_tool_calls=True)
    assert json.loads(raw) == payload
    payload["messages"][-1]["content"] = "forged metadata"
    with pytest.raises(LocalChatTransportError, match="invalid_request_payload"):
        _request_bytes(payload, 524288, native_tool_calls=True)


def test_native_transport_configuration_fails_before_socket_on_mutation():
    selected = LocalChatHttpTransport(endpoint="http://127.0.0.1:1/v1/chat/completions",
                                      native_tool_calls=True)
    selected._native_tool_calls = False
    with pytest.raises(LocalChatTransportError, match="configuration_changed"):
        selected({}, timeout_seconds=1, cancellation=Event())
