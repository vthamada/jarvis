"""Synthetic runner policy and orchestration; no model, account or network."""

import json
import re
from pathlib import Path

import pytest

from evals.operator_tasks import native_tools_experiment as lab
from evals.operator_tasks.hermes_comparison import FOLLOWUP_QUERY, SEED_QUERY, Trial
from shared.model_inference import InferenceMessage, InferenceRequest, InferenceResult


def forbidden(*args, **kwargs):
    pytest.fail("inert or refused invocation attempted runtime work")


class ScriptedProvider:
    constructions = []
    fail_phase = None
    fail_mode = None

    def __init__(self, **options):
        self.options = options
        self.constructions.append(options)

    def infer(self, request, *, cancellation=None):
        context = json.loads(request.messages[0].content)
        history = context.get("history", [])
        phase = "seed" if "Preferred response label:" in context["query"] else (
            "memory" if history else "control"
        )
        if phase == self.fail_phase and self.fail_mode == "transport":
            return InferenceResult(
                request.request_id, request.model, lab._PROVIDER, "failed", "",
                error_code="transport_error", evidence_mode=lab._MODE,
            )
        observations = context["observations"]
        unread = context["continuation"]["unread_resource_ids"]
        if unread:
            proposal = {"kind": "tool_call", "call_id": f"read-{len(observations) + 1}",
                        "tool": "read_local_report", "arguments": {"resource_id": unread[0]}}
        else:
            queries = [row["query"] for row in history] + [context["query"]]
            markers = [match.group(1) for query in queries
                       for match in re.finditer(r"Preferred response label: ([a-z0-9-]+)\.", query)]
            label = markers[-1] if markers else "not-available"
            texts = [row["text"] for row in observations]
            reviewed = re.search(r"(\d+) reviewed items", " ".join(texts)).group(1)
            p95 = re.search(r"latency of (\d+)ms", " ".join(texts)).group(1)
            if phase == self.fail_phase and self.fail_mode == "quality":
                label = "wrong-label"
            proposal = {
                "kind": "final",
                "analysis": f"Response label: {label}. Reviewed items: {reviewed}; p95: {p95}ms.",
                "citations": [{"call_id": row["call_id"], "quote": row["text"]}
                              for row in observations],
            }
        return InferenceResult(
            request.request_id, request.model, lab._PROVIDER, "completed", json.dumps(proposal),
            input_tokens=1, output_tokens=1, evidence_mode=lab._MODE,
        )


@pytest.fixture
def scripted(monkeypatch):
    ScriptedProvider.constructions = []
    ScriptedProvider.fail_phase = ScriptedProvider.fail_mode = None
    monkeypatch.setattr(lab, "ChatCompletionsInferenceProvider", ScriptedProvider)
    return ScriptedProvider


def test_preflight_is_lexical_with_zero_runtime_io(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "_isolated_core", forbidden)
    monkeypatch.setattr(lab, "_save", forbidden)
    with monkeypatch.context() as bounded:
        for method in ("stat", "resolve", "mkdir", "open", "read_bytes", "write_bytes"):
            bounded.setattr(Path, method, forbidden)
        result = lab.preflight(directory=tmp_path / "unused")
    assert result["sequential_order"] == ["native_tools", "structured_baseline"]
    assert result["max_inference_attempts"] == 24
    assert result["attempted_inferences"] == result["warmup_calls"] == 0
    assert result["requested_generation"] == {"temperature": 0.7, "top_p": 0.8, "max_tokens": 512}
    assert result["comparison_performed"] is result["runtime_capability_promoted"] is False


@pytest.mark.parametrize("authorized,acknowledged", [(False, True), (True, False), (1, True)])
def test_authorization_must_be_literal_before_creating_any_artifact(
    tmp_path, monkeypatch, authorized, acknowledged,
):
    monkeypatch.setattr(lab, "_save", forbidden)
    with pytest.raises(ValueError, match="^local_experiment_not_authorized$"):
        lab.run_local_experiment(directory=tmp_path / "unused", authorized=authorized,
                                 upstream_egress_acknowledged=acknowledged)


@pytest.mark.parametrize("path", [Path("relative"), lab.ROOT / "lab", Path.home() / "OneDrive/lab"])
def test_runtime_must_be_private_absolute_and_outside_repository(path):
    with pytest.raises(ValueError, match="^invalid_experiment_directory$"):
        lab.preflight(directory=path)


def test_original_corpus_grader_history_and_equal_profiles_are_reused(tmp_path, scripted):
    result = lab.run_local_experiment(directory=tmp_path / "proof", authorized=True,
                                      upstream_egress_acknowledged=True)
    assert result["status"] == "completed"
    assert result["all_checks_passed"] is result["comparison_performed"] is True
    assert result["paired_observations_available"] is True
    assert result["attempted_inferences"] == result["completed_inferences"] == 18
    assert result["http_requests_sent"] == result["socket_connections_observed"] == 0
    assert result["actual_http_attempts"] is None
    assert result["real_model_verified"] is result["local_weights_verified"] is False
    assert result["arms"]["native_tools"]["all_checks_passed"] is True
    assert result["arms"]["structured_baseline"]["all_checks_passed"] is True
    assert result["comparison"]["comparison_status"] == "complete"
    assert len(scripted.constructions) == 18
    for index, options in enumerate(scripted.constructions):
        assert options["native_tool_calls"] is (index < 9)
        assert options["structured_tool_output"] is (index >= 9)
        assert options["temperature"] == 0.7 and options["top_p"] == 0.8
        assert options["max_tokens"] == 512
    snapshots = json.loads((tmp_path / "proof/snapshots.json").read_text())
    assert len(snapshots) == 4
    for arm in ("native_tools", "structured_baseline"):
        pairs = [row["hashes"] for row in snapshots if row["arm"] == arm]
        assert len(pairs) == 2 and pairs[0] == pairs[1]


@pytest.mark.parametrize("phase,mode,expected_attempts", [
    ("seed", "quality", 3), ("memory", "quality", 6),
    ("seed", "transport", 1), ("memory", "transport", 4),
])
def test_first_failure_stops_global_campaign_without_baseline_or_retry(
    tmp_path, scripted, phase, mode, expected_attempts,
):
    scripted.fail_phase, scripted.fail_mode = phase, mode
    result = lab.run_local_experiment(directory=tmp_path / "stopped", authorized=True,
                                      upstream_egress_acknowledged=True)
    assert result["status"] == "stopped" and result["all_checks_passed"] is False
    assert result["attempted_inferences"] == expected_attempts
    assert result["stopped_after"] == f"native_tools:{phase}"
    assert result["arms"]["structured_baseline"]["status"] == "not_started"
    assert result["comparison_performed"] is result["paired_observations_available"] is False
    assert len(scripted.constructions) == expected_attempts
    assert all(options["native_tool_calls"] for options in scripted.constructions)
    assert result["warmup_calls"] == 0 and result["automatic_retry"] is False


def test_existing_directory_is_never_reused(tmp_path, monkeypatch):
    directory = tmp_path / "existing"
    directory.mkdir()
    sentinel = directory / "user.txt"
    sentinel.write_text("preserve")
    monkeypatch.setattr(lab, "_save", forbidden)
    with pytest.raises(FileExistsError):
        lab.run_local_experiment(directory=directory, authorized=True,
                                 upstream_egress_acknowledged=True)
    assert sentinel.read_text() == "preserve"


def test_cli_default_does_not_execute_and_error_does_not_echo_private_input(
    tmp_path, monkeypatch, capsys,
):
    monkeypatch.setattr(lab, "_isolated_core", forbidden)
    directory = tmp_path / "unused"
    assert lab.main(["--runtime-dir", str(directory)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "preflight"
    assert lab.main(["--runtime-dir", str(directory), "--bad", "PRIVATE_SENTINEL"]) == 2
    captured = capsys.readouterr()
    assert "PRIVATE_SENTINEL" not in captured.out and captured.err == ""


def _request(query=SEED_QUERY):
    context = {
        "query": query, "observations": [],
        "available_resource_ids": ["documentation", "observability"],
        "tool": {"name": "read_local_report", "read_only": True},
        "agent_context": {"agent_id": "research", "role": "Compare reports.",
                          "constraints": "", "expecting": "", "peer_context": "",
                          "authority": "none"},
        "continuation": {
            "step": 1, "remaining_tool_calls": 3, "used_call_ids": [],
            "observed_resource_ids": [], "unread_resource_ids": ["documentation", "observability"],
            "allowed_response_kinds": ["tool_call"], "final_required": False,
            "suggested_next_action": "read_unread_report", "suggested_call_id": "read-report-1",
        },
    }
    return InferenceRequest("one", lab.MODEL, (InferenceMessage("user", json.dumps(context)),),
                            "Return exactly one JSON object.", 30, 8000)


def test_four_attempts_per_turn_and_shared_twenty_four_ceiling(tmp_path, monkeypatch):
    class CountingProvider:
        def __init__(self, **kwargs):
            pass

        def infer(self, request, *, cancellation=None):
            return InferenceResult(request.request_id, request.model, lab._PROVIDER,
                                   "completed", "scripted", evidence_mode=lab._MODE)

    monkeypatch.setattr(lab, "ChatCompletionsInferenceProvider", CountingProvider)
    campaign = lab._NativeCampaign(tmp_path, lab.ENDPOINT)
    trial = Trial("seed", tmp_path, SEED_QUERY, (), False)
    port = campaign.port("native_tools", trial)
    for _ in range(4):
        port.infer(_request())
    with pytest.raises(ValueError, match="^native_tools_experiment_stopped$"):
        port.infer(_request())
    assert campaign.snapshot()["attempted_inferences"] == 4
    assert campaign.snapshot()["blocked_after_stop_or_ceiling"] == 1

    other_dir = tmp_path / "global"
    other_dir.mkdir()
    campaign = lab._NativeCampaign(other_dir, lab.ENDPOINT)
    for arm in ("native_tools", "structured_baseline"):
        for phase in ("seed", "memory", "control"):
            # This ledger test does not claim canonical memory: use the same
            # zero-history request to isolate the shared attempt budget.
            trial = Trial(phase, tmp_path, FOLLOWUP_QUERY, (), False)
            port = campaign.port(arm, trial)
            for _ in range(4):
                port.infer(_request(FOLLOWUP_QUERY))
    fresh = Trial("unused", tmp_path, FOLLOWUP_QUERY, (), False)
    with pytest.raises(ValueError, match="^native_tools_experiment_stopped$"):
        campaign.port("native_tools", fresh).infer(_request(FOLLOWUP_QUERY))
    assert campaign.snapshot()["attempted_inferences"] == 24
    assert campaign.snapshot()["blocked_after_stop_or_ceiling"] == 1


@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize("mutate", [False, True])
def test_wire_audit_counts_observed_phases_without_repair_or_weights_claim(
    tmp_path, monkeypatch, native, mutate,
):
    class ObservedTransport:
        def __init__(self, **options):
            assert options["native_tool_calls"] is native
            self.observer = options["phase_observer"]

        def __call__(self, payload, **kwargs):
            for phase in ("connect_complete", "request_sent"):
                self.observer({"event": "local_inference_phase", "phase": phase,
                               "elapsed_ms": 0, "timing_mode": "injected_clock"})
            if mutate:
                payload["model"] = "forged-model"
            proposal = {"kind": "tool_call", "call_id": "read-one", "tool": "read_local_report",
                        "arguments": {"resource_id": "documentation"}}
            message = {"role": "assistant", "content": json.dumps(proposal)}
            if native:
                message = {"role": "assistant", "content": None, "tool_calls": [{
                    "id": "read-one", "type": "function", "function": {
                        "name": "read_local_report",
                        "arguments": '{"resource_id":"documentation"}',
                    },
                }]}
            return json.dumps({"object": "chat.completion", "id": "wire-fixture",
                               "model": lab.MODEL,
                               "choices": [{"index": 0, "message": message,
                                            "finish_reason": "tool_calls" if native else "stop"}],
                               }).encode()

    monkeypatch.setattr(lab, "LocalChatHttpTransport", ObservedTransport)
    campaign = lab._NativeCampaign(tmp_path, lab.ENDPOINT)
    trial = Trial("seed", tmp_path, SEED_QUERY, (), False)
    arm = "native_tools" if native else "structured_baseline"
    result = campaign.port(arm, trial).infer(_request())
    assert result.status == ("failed" if mutate else "completed")
    if mutate:
        assert result.error_code == "request_changed" and result.text == ""
    entry = campaign.calls[0]
    assert (entry["payload_sha256"] != entry["payload_after_sha256"]) is mutate
    budget = campaign.snapshot()
    assert budget["transport_invocations"] == budget["http_requests_sent"] == 1
    assert budget["socket_connections_observed"] == 1 and budget["actual_http_attempts"] is None
    raw = json.loads((tmp_path / "wire/0001.raw.bin").read_bytes())
    assert raw["model"] == lab.MODEL  # The unmodified original diagnostic body remains available.
