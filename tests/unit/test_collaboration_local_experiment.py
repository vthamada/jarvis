"""Inert preflight and explicit campaign boundaries; no weights or accounts."""

import json
from pathlib import Path

import pytest

from evals.operator_tasks import collaboration_local_experiment as lab
from shared.model_inference import InferenceMessage, InferenceRequest, InferenceResult


def forbidden(*args, **kwargs):
    pytest.fail("inert/refused invocation attempted runtime work")


def test_preflight_is_lexical_without_filesystem_or_network_io(tmp_path, monkeypatch):
    directory = tmp_path / "not-created"
    monkeypatch.setattr(lab, "_isolated_core", forbidden)
    monkeypatch.setattr(lab, "_save", forbidden)
    with monkeypatch.context() as bounded:
        for method in ("stat", "resolve", "mkdir", "open", "read_bytes", "write_bytes"):
            bounded.setattr(Path, method, forbidden)
        result = lab.preflight(directory=directory)
    assert result["status"] == "preflight"
    assert result["max_inference_attempts"] == 16
    assert result["attempted_inferences"] == result["warmup_calls"] == 0
    assert result["real_model_verified"] is result["local_weights_verified"] is False
    assert result["runtime_capability_promoted"] is result["improvement_claim"] is False
    assert not directory.exists()


@pytest.mark.parametrize("authorized,egress", [
    (False, False), (False, True), (True, False), (1, True), (True, 1), (None, True),
])
def test_execution_requires_literal_optins_before_any_artifact(
    tmp_path, monkeypatch, authorized, egress,
):
    monkeypatch.setattr(lab, "_isolated_core", forbidden)
    monkeypatch.setattr(lab, "_save", forbidden)
    directory = tmp_path / "not-created"
    with pytest.raises(ValueError, match="^local_experiment_not_authorized$"):
        lab.run_local_experiment(directory=directory, authorized=authorized,
                                 upstream_egress_acknowledged=egress)
    assert not directory.exists()


@pytest.mark.parametrize("directory", [
    Path("relative"), Path("."), "not-a-path", None, lab.ROOT, lab.ROOT / "private-run",
    Path.home() / "OneDrive" / "private-run",
])
def test_runtime_directory_must_be_absolute_private_and_outside_repository(directory):
    with pytest.raises(ValueError, match="^invalid_experiment_directory$"):
        lab.preflight(directory=directory)


@pytest.mark.parametrize("endpoint", [
    "https://127.0.0.1:11434/v1/chat/completions",
    "http://example.invalid/v1/chat/completions",
    "http://127.0.0.1:11434/v1/chat/completions?PRIVATE_SENTINEL",
])
def test_endpoint_is_lexically_validated_without_io(tmp_path, endpoint):
    with pytest.raises(ValueError) as error:
        lab.preflight(directory=tmp_path / "unused", endpoint=endpoint)
    assert "PRIVATE_SENTINEL" not in str(error.value)


def test_existing_directory_is_never_reused_or_overwritten(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "_isolated_core", forbidden)
    monkeypatch.setattr(lab, "_save", forbidden)
    existing = tmp_path / "existing"
    existing.mkdir()
    sentinel = existing / "user.txt"
    sentinel.write_text("user-owned", encoding="utf-8")
    with pytest.raises(FileExistsError):
        lab.run_local_experiment(directory=existing, authorized=True,
                                 upstream_egress_acknowledged=True)
    assert sentinel.read_text(encoding="utf-8") == "user-owned"


def test_cli_default_is_preflight_and_parser_does_not_echo_private_input(
    tmp_path, monkeypatch, capsys,
):
    monkeypatch.setattr(lab, "_isolated_core", forbidden)
    directory = tmp_path / "unused"
    assert lab.main(["--runtime-dir", str(directory)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "preflight"
    assert lab.main(["--runtime-dir", str(directory), "--unknown", "PRIVATE_SENTINEL"]) == 2
    captured = capsys.readouterr()
    assert captured.err == "" and "PRIVATE_SENTINEL" not in captured.out
    assert not directory.exists()


def _request(model=lab.MODEL):
    context = {
        "query": lab.SEED_QUERY, "observations": [],
        "available_resource_ids": ["documentation"],
        "tool": {"name": "read_local_report", "read_only": True},
        "continuation": {"allowed_response_kinds": ["tool_call"],
                         "suggested_next_action": "read_unread_report"},
        "agent_context": {"agent_id": "research", "peer_context": "", "authority": "none"},
    }
    return InferenceRequest(
        "request-one", model, (InferenceMessage("user", json.dumps(context)),),
        "Host policy remains authoritative.", 30, 8000,
    )


def test_global_sixteen_attempt_ceiling_is_shared_without_hidden_warmup(tmp_path, monkeypatch):
    constructions = []

    class FakeProvider:
        def __init__(self, **kwargs):
            constructions.append(kwargs)

        def infer(self, request, *, cancellation=None):
            return InferenceResult(
                request.request_id, request.model, lab._PROVIDER, "completed", "fixture",
                input_tokens=1, output_tokens=1, evidence_mode="injected_transport",
            )

    monkeypatch.setattr(lab, "ChatCompletionsInferenceProvider", FakeProvider)
    campaign = lab._Campaign(tmp_path, lab.ENDPOINT)
    first = campaign.port("seed", lab.SEED_QUERY)
    second = campaign.port("seed", lab.SEED_QUERY)
    assert constructions == []
    for port in (first, second):
        for _ in range(8):
            assert port.infer(_request()).status == "completed"
    with pytest.raises(ValueError, match="^collaboration_experiment_stopped$"):
        first.infer(_request())
    budget = campaign.snapshot()
    assert len(constructions) == budget["attempted_inferences"] == 16
    assert budget["blocked_after_stop_or_ceiling"] == 1
    assert budget["actual_http_attempts"] == 0 and budget["warmup_calls"] == 0
    assert budget["input_tokens"] == budget["output_tokens"] == 16


def test_failure_before_transport_is_counted_and_prevents_any_retry(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "ChatCompletionsInferenceProvider", forbidden)
    campaign = lab._Campaign(tmp_path, lab.ENDPOINT)
    port = campaign.port("seed", lab.SEED_QUERY)
    with pytest.raises(ValueError, match="^collaboration_experiment_context_mismatch$"):
        port.infer(_request("wrong-model"))
    assert campaign.snapshot()["attempted_inferences"] == 1
    assert campaign.snapshot()["actual_http_attempts"] == 0
    assert campaign.calls[0]["status"] == "failed"
    with pytest.raises(ValueError, match="^collaboration_experiment_stopped$"):
        port.infer(_request())
    assert campaign.snapshot()["attempted_inferences"] == 1


def test_transport_audit_does_not_hide_payload_tampering_or_publish_failed_text(
    tmp_path, monkeypatch,
):
    class MutatingTransport:
        def __init__(self, **kwargs):
            pass

        def __call__(self, payload, **kwargs):
            payload["model"] = "forged-model"
            return json.dumps({
                "object": "chat.completion", "id": "fixture-one", "model": lab.MODEL,
                "choices": [{"index": 0, "finish_reason": "stop", "message": {
                    "role": "assistant", "content": "UNPUBLISHED_SENTINEL",
                }}],
            }).encode()

    monkeypatch.setattr(lab, "LocalChatHttpTransport", MutatingTransport)
    campaign = lab._Campaign(tmp_path, lab.ENDPOINT)
    result = campaign.port("seed", lab.SEED_QUERY).infer(_request())
    assert result.status == "failed" and result.error_code == "request_changed"
    assert result.text == ""
    entry = campaign.calls[0]
    assert entry["payload_sha256"] != entry["payload_after_sha256"]
    assert campaign.snapshot()["attempted_inferences"] == 1 and campaign.stopped is True
    assert (tmp_path / "wire/0001.content.txt").read_text(encoding="utf-8") == (
        "UNPUBLISHED_SENTINEL"
    )
