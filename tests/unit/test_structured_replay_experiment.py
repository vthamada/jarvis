"""Runner proofs with real provider/Core/SQLite and a payload-only scripted peer.

No socket, model, account or quality claim: this tests presentation and orchestration.
"""

import json
import re
from pathlib import Path

import pytest

from evals.operator_tasks import native_tools_experiment as native
from evals.operator_tasks import structured_replay_experiment as lab


def forbidden(*args, **kwargs):
    pytest.fail("unexpected I/O or execution")


class WirePeer:
    payloads = []
    fail_phase = None
    fail_mode = None
    fail_baseline = False

    def __init__(self, **options):
        assert options.get("native_tool_calls", False) is False

    def __call__(self, payload, **options):
        # Consume only model-visible request data, never corpus/grader expected values.
        self.payloads.append(payload)
        assert "tools" not in payload and "tool_choice" not in payload
        assert payload["response_format"]["type"] == "json_schema"
        assert (payload["temperature"], payload["top_p"], payload["max_tokens"]) == (0.7, 0.8, 512)
        messages = payload["messages"]
        last = messages[-1]["content"]
        replay = "\n\n<jarvis-context-data>\n" in last
        if replay:
            query, sidecar = last.split("\n\n<jarvis-context-data>\n", 1)
            context = json.loads(sidecar.split("\n\n", 1)[1].removesuffix(
                "\n</jarvis-context-data>"))
            history = messages[1:-1]
            assert [row["role"] for row in history] in ([], ["user", "assistant"])
            prior = [row["content"] for row in history if row["role"] == "user"]
        else:
            context = json.loads(last)
            query = context["query"]
            prior = [row["query"] for row in context.get("history", [])]
        phase = "seed" if "Preferred response label:" in query else "memory" if prior else "control"
        fail = phase == self.fail_phase and (not self.fail_baseline or not replay)
        if fail and self.fail_mode == "transport":
            raise OSError("synthetic_transport_failure")
        if fail and self.fail_mode == "contract":
            return b"not-a-completion"
        observations = context["observations"]
        unread = context["continuation"]["unread_resource_ids"]
        if unread:
            proposal = {"kind": "tool_call", "call_id": f"read-{len(observations) + 1}",
                        "tool": "read_local_report", "arguments": {"resource_id": unread[0]}}
        else:
            markers = [match.group(1) for text in prior + [query]
                       for match in re.finditer(r"Preferred response label: ([a-z0-9-]+)\.", text)]
            marker = markers[-1] if markers else "not-available"
            texts = " ".join(row["text"] for row in observations)
            reviewed = re.search(r"(\d+) reviewed items", texts).group(1)
            p95 = re.search(r"latency of (\d+)ms", texts).group(1)
            if fail and self.fail_mode == "quality":
                marker = "wrong-marker"
            proposal = {"kind": "final",
                        "analysis": (f"Response label: {marker}. "
                                     f"Reviewed items: {reviewed}; p95: {p95}ms."),
                        "citations": [{"call_id": row["call_id"], "quote": row["text"]}
                                      for row in observations]}
        return json.dumps({"object": "chat.completion", "id": "scripted-wire",
                           "model": payload["model"],
                           "choices": [{"index": 0, "finish_reason": "stop",
                                        "message": {"role": "assistant",
                                                    "content": json.dumps(proposal)}}],
                           "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                           }).encode()


@pytest.fixture
def peer(monkeypatch):
    WirePeer.payloads = []
    WirePeer.fail_phase = WirePeer.fail_mode = None
    WirePeer.fail_baseline = False
    monkeypatch.setattr(native, "LocalChatHttpTransport", WirePeer)
    return WirePeer


def test_preflight_inert_and_profiles_fixed(tmp_path, monkeypatch):
    monkeypatch.setattr(native, "_isolated_core", forbidden)
    monkeypatch.setattr(native, "_save", forbidden)
    with monkeypatch.context() as bounded:
        for method in ("stat", "resolve", "mkdir", "open", "read_bytes", "write_bytes"):
            bounded.setattr(Path, method, forbidden)
        result = lab.preflight(directory=tmp_path / "unused")
    assert result["status"] == "preflight" and result["attempted_inferences"] == 0
    assert result["sequential_order"] == ["structured_replay", "structured_baseline"]
    assert result["max_inference_attempts"] == 24 and result["max_inferences_per_turn"] == 4
    assert result["requested_generation"] == {"temperature": 0.7, "top_p": 0.8, "max_tokens": 512}
    assert result["provider_profiles"] == {
        "structured_replay": {"native_tool_calls": False, "structured_tool_output": True,
                              "hermes_context": True},
        "structured_baseline": {"native_tool_calls": False, "structured_tool_output": True,
                                "hermes_context": False},
    }


@pytest.mark.parametrize("authorized,ack", [(False, True), (True, False), (1, True), (True, 1)])
def test_authorization_literal_before_runtime(tmp_path, monkeypatch, authorized, ack):
    monkeypatch.setattr(native, "_save", forbidden)
    with pytest.raises(ValueError, match="^local_experiment_not_authorized$"):
        lab.run_local_experiment(directory=tmp_path / "unused", authorized=authorized,
                                 upstream_egress_acknowledged=ack)


@pytest.mark.parametrize("directory", [Path("relative"), native.ROOT / "proof",
                                       Path.home() / "OneDrive/proof"])
def test_private_path_uses_existing_guard(directory):
    with pytest.raises(ValueError, match="^invalid_experiment_directory$"):
        lab.preflight(directory=directory)


def test_two_arms_use_original_grader_restart_equal_snapshots_and_wire_history(tmp_path, peer):
    result = lab.run_local_experiment(directory=tmp_path / "proof", authorized=True,
                                      upstream_egress_acknowledged=True)
    assert result["status"] == "completed" and result["all_checks_passed"] is True
    assert result["comparison"]["comparison_status"] == "complete"
    assert result["comparison_performed"] is result["paired_observations_available"] is True
    assert result["attempted_inferences"] == result["completed_inferences"] == 18
    assert len(peer.payloads) == 18
    assert result["runtime_capability_promoted"] is result["real_model_verified"] is False
    assert result["local_weights_verified"] is result["improvement_claim"] is False
    snapshots = json.loads((tmp_path / "proof/snapshots.json").read_text())
    assert len(snapshots) == 4
    for arm in ("structured_replay", "structured_baseline"):
        pairs = [row["hashes"] for row in snapshots if row["arm"] == arm]
        assert len(pairs) == 2 and pairs[0] == pairs[1]
        assert result["arms"][arm]["inference_attempts"] == 9
    assert [len(row["messages"]) for row in peer.payloads[:9]] == [2] * 3 + [4] * 3 + [2] * 3
    assert [len(row["messages"]) for row in peer.payloads[9:]] == [2] * 9
    assert peer.payloads[3]["messages"][1]["role"] == "user"
    assert peer.payloads[3]["messages"][2]["role"] == "assistant"
    assert peer.payloads[3]["messages"][1]["content"] == (
        peer.payloads[0]["messages"][-1]["content"].split("\n\n<jarvis-context-data>", 1)[0])
    assert all("amber-birch-462" not in json.dumps(row) for row in peer.payloads[6:9])


@pytest.mark.parametrize("phase,mode,attempts", [
    ("seed", "quality", 3), ("memory", "quality", 6),
    ("seed", "transport", 1), ("memory", "contract", 4),
])
def test_global_stop_keeps_baseline_unstarted_without_retry(tmp_path, peer, phase, mode, attempts):
    peer.fail_phase, peer.fail_mode = phase, mode
    result = lab.run_local_experiment(directory=tmp_path / "proof", authorized=True,
                                      upstream_egress_acknowledged=True)
    assert result["status"] == "stopped" and result["all_checks_passed"] is False
    assert result["stopped_after"] == f"structured_replay:{phase}"
    assert result["attempted_inferences"] == len(peer.payloads) == attempts
    assert result["arms"]["structured_baseline"]["status"] == "not_started"
    assert result["comparison_performed"] is result["paired_observations_available"] is False
    assert result["automatic_retry"] is False and result["warmup_calls"] == 0


def test_baseline_failure_is_partial_not_success(tmp_path, peer):
    peer.fail_phase, peer.fail_mode, peer.fail_baseline = "seed", "transport", True
    result = lab.run_local_experiment(directory=tmp_path / "proof", authorized=True,
                                      upstream_egress_acknowledged=True)
    assert result["stopped_after"] == "structured_baseline:seed"
    assert result["attempted_inferences"] == len(peer.payloads) == 10
    assert result["comparison"]["comparison_status"] == "partial"
    assert result["paired_observations_available"] is True
    assert result["comparison_performed"] is False


def test_existing_directory_and_cli_are_safe(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(native, "_isolated_core", forbidden)
    directory = tmp_path / "existing"
    directory.mkdir()
    sentinel = directory / "keep.txt"
    sentinel.write_text("preserve")
    with pytest.raises(FileExistsError):
        lab.run_local_experiment(directory=directory, authorized=True,
                                 upstream_egress_acknowledged=True)
    assert sentinel.read_text() == "preserve"
    assert lab.main(["--runtime-dir", str(tmp_path / "unused")]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "preflight"
    assert lab.main(["--runtime-dir", str(directory), "--bad", "PRIVATE_SENTINEL"]) == 2
    captured = capsys.readouterr()
    assert captured.err == "" and "PRIVATE_SENTINEL" not in captured.out
