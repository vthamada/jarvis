"""Explicit host generation settings, not arbitrary backend options or authority."""

import json

import pytest
from inference_service.local_chat_transport import LocalChatTransportError, _request_bytes


def payload(**options):
    return {"model": "local-model", "messages": [{"role": "user", "content": "Hello"}],
            "n": 1, "stream": False, **options}


@pytest.mark.parametrize("options", [
    {"temperature": 0}, {"temperature": 0.7, "top_p": 0.8},
    {"max_tokens": 512}, {"temperature": 2, "top_p": 0, "max_tokens": 4096},
])
def test_explicit_generation_settings_reach_wire_exactly(options):
    value = payload(**options)
    assert json.loads(_request_bytes(value, 4096)) == value


@pytest.mark.parametrize("options", [
    {"temperature": True}, {"temperature": float("nan")}, {"temperature": 2.1},
    {"temperature": -0.1}, {"temperature": None}, {"temperature": "0.7"},
    {"top_p": False}, {"top_p": float("inf")}, {"top_p": 1.01}, {"top_p": -0.1},
    {"max_tokens": True}, {"max_tokens": 1.5}, {"max_tokens": 0}, {"max_tokens": 4097},
    {"options": {"temperature": 0.7}}, {"tools": []}, {"authorization": "not-a-key"},
])
def test_invalid_or_arbitrary_backend_settings_refuse_before_io(options):
    with pytest.raises(LocalChatTransportError, match="^invalid_request_payload$"):
        _request_bytes(payload(**options), 4096)


def test_legacy_payload_has_no_injected_generation_defaults():
    assert set(json.loads(_request_bytes(payload(), 4096))) == {"model", "messages", "n", "stream"}


def test_aliased_generation_option_key_is_refused_before_wire_serialization():
    class Alias(str):
        def __hash__(self):
            return hash("max_tokens")

        def __eq__(self, other):
            return str(other) == "max_tokens" or super().__eq__(other)

    value = payload()
    value[Alias("alias_max_tokens")] = 512
    assert value["max_tokens"] == 512
    encoded = json.loads(json.dumps(value))
    assert encoded["alias_max_tokens"] == 512 and "max_tokens" not in encoded
    with pytest.raises(LocalChatTransportError, match="^invalid_request_payload$"):
        _request_bytes(value, 4096)
