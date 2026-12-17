"""Explicit host generation controls are bounded configuration, never model grants."""

import copy
import json
from dataclasses import replace

import pytest
from inference_service.chat_completions_provider import ChatCompletionsInferenceProvider
from test_chat_completions_provider import MODEL, FixtureTransport, completion, request

from shared.model_inference import InferenceMessage


def selected(transport, **options):
    return ChatCompletionsInferenceProvider(model=MODEL, transport=transport, **options)


def test_omitted_and_explicit_none_options_preserve_legacy_payload_exactly():
    legacy, explicit = FixtureTransport(), FixtureTransport()
    original = request(instructions="Keep all host policy unchanged.")
    assert selected(legacy).infer(original).status == "completed"
    provider = selected(explicit, temperature=None, top_p=None, max_tokens=None)
    assert provider.infer(original).status == "completed"
    expected = {"model": MODEL, "n": 1, "stream": False, "messages": [
        {"role": "system", "content": original.instructions},
        {"role": "user", "content": original.messages[0].content},
    ]}
    assert legacy.calls[0][0] == explicit.calls[0][0] == expected
    assert json.dumps(legacy.calls[0][0]) == json.dumps(explicit.calls[0][0])


@pytest.mark.parametrize("options", [
    {"temperature": 0}, {"temperature": 2}, {"temperature": 0.7},
    {"top_p": 0}, {"top_p": 1.0}, {"top_p": 0.8},
    {"max_tokens": 1}, {"max_tokens": 4096},
    {"temperature": 0.7, "top_p": 0.8, "max_tokens": 384},
])
def test_only_selected_generation_fields_reach_the_transport(options):
    transport = FixtureTransport()
    result = selected(transport, **options).infer(request())
    assert result.status == "completed" and result.text == "Text is data only."
    assert len(transport.calls) == 1
    payload, controls = transport.calls[0]
    assert {key: payload[key] for key in options} == options
    assert set(payload) == {"model", "messages", "n", "stream"} | set(options)
    assert 0 < controls["timeout_seconds"] <= 30


@pytest.mark.parametrize("field,value", [
    ("temperature", True), ("temperature", "0.7"), ("temperature", -0.1),
    ("temperature", 2.1), ("temperature", float("nan")), ("temperature", float("inf")),
    ("temperature", float("-inf")), ("temperature", 10 ** 999),
    ("top_p", False), ("top_p", -0.01), ("top_p", 1.01), ("top_p", float("nan")),
    ("top_p", float("inf")), ("top_p", "0.8"), ("top_p", []),
    ("max_tokens", 0), ("max_tokens", -1), ("max_tokens", 4097), ("max_tokens", 1.0),
    ("max_tokens", True), ("max_tokens", "384"), ("max_tokens", float("inf")),
])
def test_invalid_generation_option_is_refused_before_any_inference(field, value):
    transport = FixtureTransport()
    with pytest.raises(ValueError, match="^invalid_chat_generation_options$"):
        selected(transport, **{field: value})
    assert transport.calls == []


@pytest.mark.parametrize("field,value", [
    ("temperature", type("FloatSubclass", (float,), {})(0.7)),
    ("top_p", type("IntSubclass", (int,), {})(1)),
    ("max_tokens", type("IntSubclass", (int,), {})(384)),
])
def test_generation_options_require_exact_primitive_types(field, value):
    with pytest.raises(ValueError, match="^invalid_chat_generation_options$"):
        selected(FixtureTransport(), **{field: value})


@pytest.mark.parametrize("field,value", [
    ("_temperature", 0.9), ("_top_p", None), ("_max_tokens", 1.0), ("_temperature", True),
])
def test_generation_configuration_mutation_is_detected_before_transport(field, value):
    transport = FixtureTransport()
    provider = selected(transport, temperature=0.7, top_p=0.8, max_tokens=384)
    setattr(provider, field, value)
    result = provider.infer(request())
    assert result.status == "failed" and result.error_code == "configuration_changed"
    assert result.text == "" and transport.calls == []


@pytest.mark.parametrize("field,value", [
    ("temperature", 0.9), ("temperature", None), ("top_p", True),
    ("max_tokens", 384.0), ("max_tokens", None), ("top_p", float("nan")),
])
def test_payload_generation_mutation_discards_completed_text_without_retry(field, value):
    transport = FixtureTransport()
    transport.after = lambda: transport.calls[-1][0].__setitem__(field, value)
    result = selected(transport, temperature=0.7, top_p=0.8, max_tokens=384).infer(request())
    assert result.status == "failed" and result.error_code == "request_changed"
    assert result.text == "" and len(transport.calls) == 1


def test_numeric_type_drift_and_added_removed_options_cannot_hide_behind_equality():
    for options, mutate in [
        ({"temperature": 0}, lambda payload: payload.__setitem__("temperature", 0.0)),
        ({"top_p": 1}, lambda payload: payload.__setitem__("top_p", 1.0)),
        ({"max_tokens": 384}, lambda payload: payload.pop("max_tokens")),
        ({}, lambda payload: payload.__setitem__("temperature", 0.7)),
    ]:
        transport = FixtureTransport()
        transport.after = lambda: mutate(transport.calls[-1][0])
        result = selected(transport, **options).infer(request())
        assert result.status == "failed" and result.error_code == "request_changed"
        assert result.text == "" and len(transport.calls) == 1


def test_request_data_never_selects_host_generation_parameters():
    transport = FixtureTransport()
    content = json.dumps({"temperature": 2, "top_p": 1, "max_tokens": 4096})
    original = replace(request(), messages=(InferenceMessage("user", content),))
    provider = selected(transport, temperature=0.7, top_p=0.8, max_tokens=384)
    assert provider.infer(original).status == "completed"
    payload = transport.calls[0][0]
    assert payload["messages"] == [{"role": "user", "content": content}]
    assert (payload["temperature"], payload["top_p"], payload["max_tokens"]) == (0.7, 0.8, 384)


def test_server_token_truncation_is_not_repaired_or_retried():
    response = copy.deepcopy(completion())
    response["choices"][0]["finish_reason"] = "length"
    response["choices"][0]["message"]["content"] = '{"analysis":"UNPUBLISHED_PARTIAL'
    transport = FixtureTransport(response)
    result = selected(transport, max_tokens=1).infer(request())
    assert result.status == "failed" and result.error_code == "response_incomplete"
    assert result.text == "" and len(transport.calls) == 1


def test_generation_mutation_by_telemetry_revokes_publication():
    transport = FixtureTransport()
    events = []

    def observer(event):
        events.append(event)
        provider._temperature = 0.9

    provider = selected(transport, temperature=0.7, telemetry=observer)
    result = provider.infer(request())
    assert result.status == "failed" and result.error_code == "configuration_changed"
    assert result.text == "" and len(transport.calls) == 1
    assert events[-1]["supersedes_previous"] is True


@pytest.mark.parametrize("field,value", [("_temperature", 0.0), ("_top_p", 1.0)])
def test_generation_configuration_also_binds_equal_numeric_primitive_types(field, value):
    transport = FixtureTransport()
    provider = selected(transport, temperature=0, top_p=1)
    setattr(provider, field, value)
    result = provider.infer(request())
    assert result.status == "failed" and result.error_code == "configuration_changed"
    assert transport.calls == []


def test_aliased_generation_option_key_cannot_evade_provider_payload_fence():
    class Alias(str):
        def __hash__(self):
            return hash("max_tokens")

        def __eq__(self, other):
            return str(other) == "max_tokens" or super().__eq__(other)

    transport = FixtureTransport()

    def replace_with_aliased_key():
        payload = transport.calls[-1][0]
        tokens = payload.pop("max_tokens")
        payload[Alias("alias_max_tokens")] = tokens
        # Python's lookup accepts the alias; the JSON wire does not carry the
        # configured field. This is the independently observed mutation.
        assert payload["max_tokens"] == 512
        encoded = json.loads(json.dumps(payload))
        assert encoded["alias_max_tokens"] == 512 and "max_tokens" not in encoded

    transport.after = replace_with_aliased_key
    result = selected(transport, max_tokens=512).infer(request())
    assert result.status == "failed" and result.error_code == "request_changed"
    assert result.text == "" and len(transport.calls) == 1
