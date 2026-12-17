"""Host-only progress grammar is fenced before/after transport, not authority."""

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
from test_grounded_recall_inference import MODEL, Peer, context

from shared.model_inference import InferenceMessage, InferenceRequest


def run(value=None, *, peer=None, hermes=False, bound=True):
    transport = Peer() if peer is None else peer
    port = ChatCompletionsInferenceProvider(
        model=MODEL, transport=transport, structured_tool_output=True,
        bound_tool_progress=bound, hermes_context=hermes,
    )
    request = InferenceRequest(
        "bound-progress", MODEL,
        (InferenceMessage("user", json.dumps(context(1) if value is None else value)),),
        "Host scope remains authoritative.", 30, 8000,
    )
    return port.infer(request), transport, port


@pytest.mark.parametrize("hermes", [False, True])
def test_next_read_has_exact_fresh_id_and_only_unread_resource(hermes):
    result, peer, _ = run(hermes=hermes)
    assert result.status == "completed", result.error_code
    schema = peer.calls[0]["response_format"]["json_schema"]["schema"]
    read, = schema["anyOf"]
    assert read["properties"]["call_id"]["type"] == "string"
    assert read["properties"]["call_id"]["enum"] == ["read-report-2"]
    assert read["properties"]["arguments"]["properties"]["resource_id"]["enum"] == [
        "observability",
    ]


def test_final_schema_limits_citations_to_actual_observations():
    result, peer, _ = run(context(2))
    assert result.status == "completed", result.error_code
    final, = peer.calls[0]["response_format"]["json_schema"]["schema"]["anyOf"]
    assert final["properties"]["kind"] == {"enum": ["final"]}
    assert final["properties"]["citations"]["items"]["properties"]["call_id"]["enum"] == [
        "read-1", "read-2",
    ]
    assert "recall" in final["required"]


@pytest.mark.parametrize("mutate", [
    lambda value: value["continuation"].update(suggested_call_id="read-1"),
    lambda value: value["continuation"].update(unread_resource_ids=["documentation"]),
    lambda value: value["observations"][0].update(resource_id="unselected"),
])
def test_inconsistent_progress_fails_before_transport(mutate):
    value = context(1)
    mutate(value)
    result, peer, _ = run(value)
    assert result.status == "failed" and not peer.calls


def test_mutation_of_a_valid_enum_is_detected_after_transport():
    def mutate(payload):
        payload["response_format"]["json_schema"]["schema"]["anyOf"][0][
            "properties"]["call_id"]["enum"][:] = ["read-1"]
    result, peer, _ = run(peer=Peer(mutate))
    assert result.status == "failed" and result.error_code == "request_changed"
    assert len(peer.calls) == 1 and result.text == ""


def test_progress_transport_requires_separate_explicit_optin():
    result, peer, _ = run()
    assert result.status == "completed"
    payload = copy.deepcopy(peer.calls[0])
    with pytest.raises(LocalChatTransportError, match="invalid_request_payload"):
        _request_bytes(payload, 524288)
    raw = _request_bytes(payload, 524288, bound_tool_progress=True)
    assert json.loads(raw) == payload
    payload["response_format"]["json_schema"]["schema"]["anyOf"][0][
        "properties"]["arguments"]["properties"]["resource_id"]["enum"].append("secret")
    with pytest.raises(LocalChatTransportError, match="invalid_request_payload"):
        _request_bytes(payload, 524288, bound_tool_progress=True)


@pytest.mark.parametrize("flag", [None, 0, 1, "true", [], {}])
def test_progress_flags_are_exact_host_booleans(flag):
    with pytest.raises(ValueError, match="invalid_chat_bound_tool_progress"):
        ChatCompletionsInferenceProvider(model=MODEL, transport=Peer(),
                                        structured_tool_output=True, bound_tool_progress=flag)
    with pytest.raises(ValueError, match="invalid_local_chat_bound_tool_progress"):
        LocalChatHttpTransport(endpoint="http://127.0.0.1:11434/v1/chat/completions",
                               bound_tool_progress=flag)


def test_narrowing_cannot_be_selected_without_structured_output():
    with pytest.raises(ValueError, match="invalid_chat_bound_tool_progress"):
        ChatCompletionsInferenceProvider(model=MODEL, transport=Peer(), bound_tool_progress=True)


def test_transported_configuration_remains_fenced_without_socket(monkeypatch):
    port = LocalChatHttpTransport(endpoint="http://127.0.0.1:11434/v1/chat/completions",
                                  bound_tool_progress=True)
    port._bound_tool_progress = False
    with pytest.raises(LocalChatTransportError, match="configuration_changed"):
        port({}, timeout_seconds=1, cancellation=Event())


def test_default_off_retains_the_existing_schema_family():
    result, peer, _ = run(bound=False)
    assert result.status == "completed"
    assert peer.calls[0]["response_format"]["json_schema"]["name"] == "jarvis_tool_loop_recall_v1"
    read, = peer.calls[0]["response_format"]["json_schema"]["schema"]["anyOf"]
    assert "enum" not in read["properties"]["call_id"]
