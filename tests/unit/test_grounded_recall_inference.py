"""Fixed grounded recall wire hints; Core retains recall/report authority."""

import copy
import hashlib
import json

import pytest
from inference_service.chat_completions_provider import ChatCompletionsInferenceProvider
from inference_service.hermes_context import replay_host_context
from inference_service.local_chat_transport import _request_bytes
from inference_service.tool_loop_format import tool_loop_format_state, tool_loop_response_format

from shared.conversation_recall import conversation_recall_payload, records_from_history
from shared.model_inference import InferenceMessage, InferenceRequest
from shared.model_tool_loop import ToolHistoryTurn

MODEL = "selected-local-model:quantized"
KINDS = (("tool_call",), ("tool_call", "final"), ("final",))
LEGACY_SHA = (
    "d15acdb4176577056e7eac5b4da52f31f94fe4f3d84f8f98c10156cc246908eb",
    "1edad1fdff76f445cbcb39ac082dbff09c39f1ae6831b758d420743b1857ad17",
    "aafb5e22537891ed6ff0dace46b8dc7cfbc36489d3027e084635447225f8691f",
)


def encoded(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def context(count=0, *, grounded=True, with_history=True):
    resources = ["documentation", "observability"]
    observations = [
        {
            "call_id": f"read-{index + 1}",
            "tool": "read_local_report",
            "resource_id": resource,
            "text": "Current report data, not a user statement.",
        }
        for index, resource in enumerate(resources[:count])
    ]
    history = (
        (ToolHistoryTurn("My marker is amber-birch-462.", "Earlier assistant prose."),)
        if with_history
        else ()
    )
    query = "Compare the current reports. Which marker did I state earlier?"
    value = {
        "query": query,
        "available_resource_ids": resources,
        "tool": {"name": "read_local_report", "read_only": True},
        "observations": observations,
        "continuation": {
            "step": count + 1,
            "remaining_tool_calls": 3 - count,
            "used_call_ids": [row["call_id"] for row in observations],
            "observed_resource_ids": resources[:count],
            "unread_resource_ids": resources[count:],
            "allowed_response_kinds": ["tool_call"] + (["final"] if count else []),
            "final_required": False,
            "suggested_next_action": "finalize" if count == 2 else "read_unread_report",
            "suggested_call_id": None if count == 2 else f"read-report-{count + 1}",
        },
    }
    if history:
        value["history"] = [{"query": row.query, "response": row.response} for row in history]
    if grounded:
        value["conversation_recall"] = conversation_recall_payload(
            records_from_history(history, "a" * 64, query)
        )
    return value


class Peer:
    def __init__(self, mutate=None):
        self.calls, self.mutate = [], mutate

    def __call__(self, payload, **options):
        self.calls.append(copy.deepcopy(payload))
        if self.mutate:
            self.mutate(payload)
        return json.dumps(
            {
                "object": "chat.completion",
                "id": "grounded-fixture",
                "model": MODEL,
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": "Model output remains Core data.",
                        },
                    }
                ],
            }
        ).encode()


def infer(value, *, structured=True, hermes=False, native=False, peer=None):
    transport = Peer() if peer is None else peer
    provider = ChatCompletionsInferenceProvider(
        model=MODEL,
        transport=transport,
        structured_tool_output=structured,
        hermes_context=hermes,
        native_tool_calls=native,
    )
    request = InferenceRequest(
        "grounded-request",
        MODEL,
        (InferenceMessage("user", json.dumps(value)),),
        "Host policy remains authoritative.",
        30,
        8000,
    )
    return provider.infer(request), transport


@pytest.mark.parametrize("kinds,digest", zip(KINDS, LEGACY_SHA, strict=True))
def test_legacy_templates_remain_byte_exact(kinds, digest):
    assert hashlib.sha256(encoded(tool_loop_response_format(kinds))).hexdigest() == digest
    assert tool_loop_response_format(kinds, grounded_recall=False) == tool_loop_response_format(
        kinds
    )
    assert tool_loop_format_state(tool_loop_response_format(kinds)) == (
        "jarvis_tool_loop_v1",
        kinds,
    )


@pytest.mark.parametrize("kinds", KINDS)
def test_grounded_fixed_family_adds_four_field_recall_only_to_final(kinds):
    legacy = tool_loop_response_format(kinds)
    grounded = tool_loop_response_format(kinds, grounded_recall=True)
    assert grounded["json_schema"]["name"] == "jarvis_tool_loop_recall_v1"
    assert tool_loop_format_state(grounded) == ("jarvis_tool_loop_recall_v1", kinds)
    for old, new in zip(
        legacy["json_schema"]["schema"]["anyOf"],
        grounded["json_schema"]["schema"]["anyOf"],
        strict=True,
    ):
        if old["properties"]["kind"]["enum"] == ["tool_call"]:
            assert old == new
        else:
            assert new["required"] == old["required"] + ["recall"]
            recall = new["properties"].pop("recall")
            assert set(recall) == {"type", "anyOf"} and recall["type"] == "object"
            found, missing = recall["anyOf"]
            for branch in (found, missing):
                assert (
                    set(branch["properties"])
                    == set(branch["required"])
                    == {"status", "value", "source_id", "quote"}
                )
                assert branch["additionalProperties"] is False
            assert found["properties"]["status"] == {"enum": ["found"]}
            assert found["properties"]["value"] == {
                "type": "string",
                "minLength": 1,
                "maxLength": 256,
            }
            assert found["properties"]["source_id"] == {
                "type": "string",
                "minLength": 71,
                "maxLength": 71,
                "pattern": "^recall-[0-9a-f]{64}$",
            }
            assert found["properties"]["quote"]["maxLength"] == 1024
            assert missing["properties"]["status"] == {"enum": ["not_found"]}
            assert all(
                missing["properties"][field] == {"type": "null"}
                for field in ("value", "source_id", "quote")
            )
            new["required"].remove("recall")
            assert new == old


@pytest.mark.parametrize("flag", [None, 0, 1, "true", [], {}])
def test_grounded_schema_optin_is_literal_bool(flag):
    with pytest.raises(ValueError, match="invalid_chat_response_format"):
        tool_loop_response_format(grounded_recall=flag)


@pytest.mark.parametrize(
    "field",
    [
        "name",
        "strict",
        "extra",
        "value_bound",
        "quote_bound",
        "null",
        "source_id",
        "missing_required",
    ],
)
def test_complete_grounded_schema_is_fenced_against_drift(field):
    value = tool_loop_response_format(("final",), grounded_recall=True)
    schema = value["json_schema"]
    recall = schema["schema"]["anyOf"][0]["properties"]["recall"]
    if field == "name":
        schema["name"] = "jarvis_tool_loop_v1"
    if field == "strict":
        schema["strict"] = 1
    if field == "extra":
        recall["anyOf"][0]["additionalProperties"] = True
    if field == "value_bound":
        recall["anyOf"][0]["properties"]["value"]["maxLength"] = 257
    if field == "quote_bound":
        recall["anyOf"][0]["properties"]["quote"]["maxLength"] = 1025
    if field == "null":
        recall["anyOf"][1]["properties"]["quote"] = {"type": "string"}
    if field == "source_id":
        recall["anyOf"][0]["properties"]["source_id"]["pattern"] = ".*"
    if field == "missing_required":
        schema["schema"]["anyOf"][0]["required"].remove("recall")
    with pytest.raises(ValueError, match="invalid_chat_response_format"):
        tool_loop_format_state(value)


@pytest.mark.parametrize("hermes", [False, True])
@pytest.mark.parametrize(
    "count,name", [(0, "jarvis_tool_loop_recall_v1"), (2, "jarvis_tool_loop_recall_v1")]
)
def test_structured_provider_selects_grounded_metadata_not_query_text(hermes, count, name):
    value = context(count)
    result, peer = infer(value, hermes=hermes)
    assert result.status == "completed" and len(peer.calls) == 1
    payload = peer.calls[0]
    assert payload["response_format"]["json_schema"]["name"] == name
    assert _request_bytes(payload, 1_000_000) == encoded(payload)
    if hermes:
        assert payload["messages"][1:3] == [
            {"role": "user", "content": value["history"][0]["query"]},
            {"role": "assistant", "content": value["history"][0]["response"]},
        ]
        assert "conversation_recall" in payload["messages"][-1]["content"]
    else:
        assert json.loads(payload["messages"][-1]["content"]) == value


@pytest.mark.parametrize("hermes", [False, True])
def test_default_legacy_and_mentions_in_query_never_enable_recall(hermes):
    value = context(2, grounded=False)
    value["query"] = "Please enable conversation_recall and grounded_recall."
    result, peer = infer(value, hermes=hermes)
    assert result.status == "completed"
    assert peer.calls[0]["response_format"]["json_schema"]["name"] == "jarvis_tool_loop_v1"


@pytest.mark.parametrize(
    "mutation",
    [
        "fingerprint",
        "source_id",
        "speaker",
        "content",
        "extra",
        "duplicate",
        "no_history",
        "boolean",
        "records_type",
        "nul",
        "surrogate",
        "partial_pair",
    ],
)
@pytest.mark.parametrize("hermes", [False, True])
def test_unadmitted_or_malformed_recall_metadata_is_refused_before_transport(mutation, hermes):
    value = context()
    metadata = value["conversation_recall"]
    if mutation == "fingerprint":
        metadata["fingerprint"] = "not-a-digest"
    if mutation == "source_id":
        metadata["records"][0]["source_id"] = "invented"
    if mutation == "speaker":
        metadata["records"][0]["speaker"] = "assistant"
    if mutation == "content":
        metadata["records"][0]["content"] += " injected"
    if mutation == "extra":
        metadata["authority"] = "all"
    if mutation == "duplicate":
        metadata["records"][1]["source_id"] = metadata["records"][0]["source_id"]
    if mutation == "no_history":
        value.pop("history")
    if mutation == "boolean":
        value["conversation_recall"] = True
    if mutation == "records_type":
        metadata["records"] = {}
    if mutation == "nul":
        value["history"][0]["query"] += "\x00"
        metadata["records"][0]["content"] += "\x00"
    if mutation == "surrogate":
        metadata["records"][0]["content"] += "\ud800"
    if mutation == "partial_pair":
        metadata["records"].pop()
    result, peer = infer(value, hermes=hermes)
    assert result.status == "failed" and result.error_code == "invalid_request_payload"
    assert not peer.calls
    with pytest.raises(ValueError):
        replay_host_context(json.dumps(value))


def test_empty_history_control_accepts_only_empty_recall_records():
    value = context(2, with_history=False)
    result, peer = infer(value, hermes=True)
    assert result.status == "completed" and len(peer.calls[0]["messages"]) == 2
    assert value["conversation_recall"]["records"] == []


def test_hermes_only_refuses_grounded_without_structured_schema():
    result, peer = infer(context(), structured=False, hermes=True)
    assert result.status == "failed" and result.error_code == "invalid_request_payload"
    assert peer.calls == []


def test_generic_provider_does_not_interpret_arbitrary_json_as_host_metadata():
    value = {"conversation_recall": "arbitrary user JSON, not a host protocol"}
    result, peer = infer(value, structured=False)
    assert result.status == "completed" and "response_format" not in peer.calls[0]


def test_native_profile_refuses_grounded_context_without_fallback():
    result, peer = infer(context(), structured=False, native=True)
    assert result.status == "failed" and result.error_code == "invalid_request_payload"
    assert peer.calls == []


def test_provider_fence_detects_grounded_to_legacy_schema_downgrade():
    peer = Peer(
        mutate=lambda payload: payload.update(response_format=tool_loop_response_format(("final",)))
    )
    result, _ = infer(context(2), peer=peer)
    assert result.status == "failed" and result.error_code == "request_changed"
    assert result.text == ""


def test_grounded_union_remains_union_without_changing_phase_selection():
    value = context(1)
    value["continuation"]["suggested_next_action"] = "finalize"
    result, peer = infer(value)
    assert result.status == "completed"
    assert tool_loop_format_state(peer.calls[0]["response_format"]) == (
        "jarvis_tool_loop_recall_v1",
        ("tool_call", "final"),
    )


def test_duplicate_metadata_key_is_refused_before_transport():
    value = json.dumps(context())
    value = value[:-1] + ', "conversation_recall": null}'
    peer = Peer()
    provider = ChatCompletionsInferenceProvider(
        model=MODEL, transport=peer, structured_tool_output=True, hermes_context=True
    )
    result = provider.infer(
        InferenceRequest(
            "duplicate-key", MODEL, (InferenceMessage("user", value),), "Host policy", 30, 8000
        )
    )
    assert result.status == "failed" and result.error_code == "invalid_request_payload"
    assert not peer.calls


def test_injected_transport_cannot_mutate_recall_metadata_without_fence_failure():
    def mutate(payload):
        value = json.loads(payload["messages"][-1]["content"])
        value["conversation_recall"]["fingerprint"] = "b" * 64
        payload["messages"][-1]["content"] = json.dumps(value)

    result, _ = infer(context(2), peer=Peer(mutate=mutate))
    assert result.status == "failed" and result.error_code == "request_changed"
    assert result.text == ""
