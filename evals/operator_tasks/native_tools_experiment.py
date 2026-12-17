"""Opt-in native-versus-structured synthetic conversation experiment.

Reuses the collaboration runtime/readback and unchanged public Hermes-adapted
corpus/grader. This is not an unchanged Hermes benchmark or a general quality
evaluation. Preflight is lexical: no runtime, filesystem probe or model call.
Execution has no warmup, retry, account, model discovery or paid fallback.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from evals.operator_tasks.collaboration_local_experiment import (
    ENDPOINT,
    GROUP,
    MODEL,
    MODEL_REF,
    OWNER,
    PREFERENCE,
    ROOT,
    ChatCompletionsInferenceProvider,
    LocalChatHttpTransport,
    LocalReportReader,
    ModelToolLoopConfig,
    _Campaign,
    _clone_seed,
    _encoded,
    _isolated_core,
    _prepare,
    _private_path,
    _readback,
    _save,
    _sha,
)
from evals.operator_tasks.hermes_comparison import (
    PUBLIC_CASE_DIGEST,
    ComparisonConfig,
    TurnExecution,
    compare_conversations,
    run_conversation_arm,
)

MAX_ATTEMPTS = 24
_ARMS = ("native_tools", "structured_baseline")
_PROVIDER = "chat_completions_local"
_MODE = "injected_transport"
_GENERATION = {"temperature": 0.7, "top_p": 0.8, "max_tokens": 512}


def preflight(*, directory: Path, endpoint: str = ENDPOINT):
    """Only lexical scope/endpoint checks; no execution or runtime I/O."""
    _private_path(directory)
    LocalChatHttpTransport(endpoint=endpoint)
    return {
        "schema_version": "jarvis-native-tools-experiment-v1", "status": "preflight",
        "model": MODEL, "corpus_digest": PUBLIC_CASE_DIGEST,
        "sequential_order": list(_ARMS), "requested_generation": dict(_GENERATION),
        "max_inference_attempts": MAX_ATTEMPTS, "max_inferences_per_turn": 4,
        "core_max_tool_calls": 3, "core_timeout_seconds": 120,
        "attempted_inferences": 0, "warmup_calls": 0, "automatic_retry": False,
        "automatic_refresh": False, "account_used": False, "paid_fallback": False,
        "real_model_verified": False, "local_weights_verified": False,
        "upstream_egress_possible": True, "evidence_mode": _MODE,
        "comparison_performed": False, "paired_observations_available": False,
        "runtime_capability_promoted": False, "improvement_claim": False,
        "human_review_required": True, "unchanged_hermes_evaluated": False,
        "transport_audit_scope": "payload_and_decoded_http_body_and_observed_phases",
        "comparison_limits": [
            "public_compact_layout_and_literal_quote_checks_not_semantic_quality",
            "fixed_candidate_first_order_residency_and_hardware_not_controlled",
            "requested_generation_not_attestation_backend_honored_parameters",
            "no_superiority_or_general_benchmark_claim",
        ],
    }


class _NativeCampaign(_Campaign):
    """Reuse the durable ledger, with a new fixed ceiling and explicit wire audit."""

    def _provider_options(self, arm):
        native = arm == "native_tools"
        return {"native_tool_calls": native, "structured_tool_output": not native}

    def snapshot(self):
        result = super().snapshot()
        result.update(
            max_inference_attempts=MAX_ATTEMPTS,
            # The transport has no socket-attempt-start event. A failed connect
            # cannot be counted from connect_complete; do not invent that count.
            actual_http_attempts=None,
            transport_invocations=sum(row.get("transport_invoked", False) for row in self.calls),
            socket_connections_observed=sum(row.get("connected", False) for row in self.calls),
            http_requests_sent=sum(row.get("request_sent", False) for row in self.calls),
        )
        return result

    def port(self, arm, trial):
        campaign = self
        provider_options = self._provider_options(arm)
        native = provider_options["native_tool_calls"]

        class CountedPort:
            provider_id = _PROVIDER
            evidence_mode = _MODE

            def infer(self, request, *, cancellation=None):
                turn_count = sum(row["arm"] == arm and row["phase"] == trial.phase
                                 for row in campaign.calls)
                if campaign.stopped or len(campaign.calls) >= MAX_ATTEMPTS or turn_count >= 4:
                    campaign.blocked_calls += 1
                    campaign.stopped = True
                    campaign.persist()
                    raise ValueError("native_tools_experiment_stopped")
                entry = {"attempt": len(campaign.calls) + 1, "arm": arm,
                         "phase": trial.phase, "status": "started", "phases": [],
                         "transport_invoked": False, "connected": False, "request_sent": False}
                # Before validation/provider/transport, including failures.
                campaign.calls.append(entry)
                campaign.persist()
                started, result = time.monotonic(), None
                try:
                    if request.model != MODEL or len(request.messages) != 1:
                        raise ValueError("native_tools_experiment_context_mismatch")
                    context = json.loads(request.messages[0].content)
                    history, agent = context.get("history", []), context.get("agent_context", {})
                    if (context.get("query") != trial.query
                            or len(history) != int(trial.include_canonical_history)
                            or agent.get("agent_id") != "research"
                            or agent.get("peer_context") != ""
                            or agent.get("authority") != "none"
                            or (trial.phase == "control" and PREFERENCE in json.dumps(context))):
                        raise ValueError("native_tools_experiment_context_mismatch")
                    entry.update(
                        history_pairs=len(history), observations=len(context["observations"]),
                        instructions_sha256=_sha(request.instructions.encode()),
                    )

                    def phase_observer(event):
                        entry["phases"].append(event)
                        entry["connected"] |= event.get("phase") == "connect_complete"
                        entry["request_sent"] |= event.get("phase") == "request_sent"
                        campaign.persist()

                    underlying = LocalChatHttpTransport(
                        endpoint=campaign.endpoint, native_tool_calls=native,
                        phase_observer=phase_observer,
                    )

                    def audited(payload, *, timeout_seconds, cancellation):
                        prefix = campaign.directory / "wire" / f"{entry['attempt']:04d}"
                        body = _encoded(payload)
                        entry["payload_sha256"] = _sha(body)
                        prefix.with_suffix(".payload.json").write_bytes(body)
                        entry["transport_invoked"] = True
                        campaign.persist()
                        raw = underlying(payload, timeout_seconds=timeout_seconds,
                                         cancellation=cancellation)
                        entry["payload_after_sha256"] = _sha(_encoded(payload))
                        entry["raw_body_sha256"] = _sha(raw)
                        prefix.with_suffix(".raw.bin").write_bytes(raw)
                        # Diagnostic extraction only; return the original bytes.
                        try:
                            message = json.loads(raw)["choices"][0]["message"]
                            value = (message["tool_calls"][0]["function"]["arguments"] if native
                                     else message["content"])
                            if type(value) is str:
                                field = "arguments" if native else "content"
                                encoded = value.encode("utf-8", errors="strict")
                                entry[field + "_sha256"] = _sha(encoded)
                                prefix.with_suffix("." + field + ".txt").write_bytes(encoded)
                        except (ValueError, TypeError, KeyError, IndexError, UnicodeError):
                            entry["diagnostic_content_unavailable"] = True
                        campaign.persist()
                        return raw

                    provider = ChatCompletionsInferenceProvider(
                        model=MODEL, transport=audited, evidence_mode=_MODE,
                        **provider_options, **_GENERATION,
                    )
                    result = provider.infer(request, cancellation=cancellation)
                    return result
                finally:
                    entry.update(
                        status=result.status if result is not None else "failed",
                        error_code=(result.error_code if result is not None
                                    else "inference_unavailable"),
                        input_tokens=result.input_tokens if result is not None else None,
                        output_tokens=result.output_tokens if result is not None else None,
                        elapsed_ms=max(0, round((time.monotonic() - started) * 1000)),
                    )
                    if entry["status"] != "completed":
                        campaign.stopped = True
                    campaign.persist()

        return CountedPort()


def _run_arm(directory, name, campaign, snapshots):
    directory.mkdir()
    readbacks = {}

    def execute(trial):
        before = len(campaign.calls)
        if trial.phase == "seed":
            trial.directory.mkdir()
        paths = {}
        for resource, text in trial.reports:
            paths[resource] = trial.directory / (resource + ".txt")
            paths[resource].write_text(text, encoding="utf-8")
        core = _isolated_core(trial.directory / "runtime")
        if trial.phase == "seed":
            _prepare(core)
        configuration = ModelToolLoopConfig(
            port=campaign.port(name, trial), model=MODEL, reader=LocalReportReader(paths),
            expected_provider_id=_PROVIDER, expected_evidence_mode=_MODE,
            timeout_seconds=120, max_tool_calls=3,
        )
        collaboration = core.collaboration_for(
            OWNER, authorized=True, model_bindings={MODEL_REF: configuration},
            include_agent_memory=trial.include_canonical_history,
        )
        task_id = "synthetic-" + trial.phase
        collaboration.delegate(task_id=task_id, group_id=GROUP, from_agent_id="lead",
                               to_agent_id="research", task=trial.query)
        completed = collaboration.run_task(task_id=task_id)
        result, readback, evidence = _readback(trial.directory / "runtime", task_id, completed)
        readbacks[trial.phase] = readback
        _save(trial.directory / "canonical-result.json", result)
        _save(trial.directory / "readback.json", evidence)
        return TurnExecution(result, len(campaign.calls) - before)

    def clone_seed(source, target):
        hashes = _clone_seed(source, target)
        previous = [row["hashes"] for row in snapshots if row["arm"] == name]
        if previous and any(value != hashes for value in previous):
            raise ValueError("native_tools_experiment_snapshot_mismatch")
        snapshots.append({"arm": name, "phase": target.name, "hashes": hashes})
        _save(campaign.directory / "snapshots.json", snapshots)

    before = len(campaign.calls)
    result = run_conversation_arm(
        directory=directory, name=name,
        configuration=ComparisonConfig(model=MODEL, evidence_mode="local_model"),
        execute_turn=execute, readback_turn=lambda trial, _: readbacks[trial.phase],
        clone_seed=clone_seed,
    )
    # The generic grader conservatively reports unknown on an execution exception.
    # Keep it unchanged, and record separately what the host attempt ledger observed.
    result["observed_inference_attempts"] = len(campaign.calls) - before
    _save(directory / "result.json", result)
    return result


def run_local_experiment(*, directory: Path, endpoint: str = ENDPOINT,
                         authorized=False, upstream_egress_acknowledged=False):
    """Fresh synthetic stores only; first failed phase stops BOTH arms globally."""
    if authorized is not True or upstream_egress_acknowledged is not True:
        raise ValueError("local_experiment_not_authorized")
    manifest = preflight(directory=directory, endpoint=endpoint)
    directory = directory.resolve()
    _private_path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    _save(directory / "manifest.json", manifest)
    _save(directory / "source-digests.json", {
        "runner_sha256": _sha(Path(__file__).read_bytes()),
        "grader_sha256": _sha((ROOT / "evals/operator_tasks/hermes_comparison.py").read_bytes()),
        "collaboration_helpers_sha256": _sha(
            (ROOT / "evals/operator_tasks/collaboration_local_experiment.py").read_bytes()),
        "corpus_digest": PUBLIC_CASE_DIGEST,
    })
    campaign = _NativeCampaign(directory, endpoint)
    campaign.persist()
    arms = {name: {"name": name, "status": "not_started", "turns": [],
                   "all_checks_passed": False} for name in _ARMS}
    snapshots, stopped_after = [], None
    for name in _ARMS:
        arms[name] = _run_arm(directory / name, name, campaign, snapshots)
        if not arms[name]["all_checks_passed"]:
            campaign.stopped = True
            stopped_after = name + ":" + arms[name]["stopped_after"]
            break
    campaign.persist()
    paired = all(arms[name].get("schema_version") is not None for name in _ARMS)
    passed = all(arms[name]["all_checks_passed"] for name in _ARMS)
    comparison = (compare_conversations(arms["structured_baseline"], arms["native_tools"])
                  if paired else {"comparison_status": "not_run",
                                  "reason": "global_stop_before_baseline",
                                  "improvement_claim": False})
    result = {**manifest, **campaign.snapshot(), "status": "completed" if passed else "stopped",
              "arms": arms, "comparison": comparison, "all_checks_passed": passed,
              "stopped_after": stopped_after, "paired_observations_available": paired,
              "comparison_performed": paired and passed}
    _save(directory / "result.json", result)
    return result


class _SafeParser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError("native_tools_experiment_refused")


def main(argv=None):
    parser = _SafeParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--runtime-dir", required=True, type=Path)
    parser.add_argument("--endpoint", default=ENDPOINT)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--authorized-local", action="store_true")
    parser.add_argument("--acknowledge-upstream-egress", action="store_true")
    try:
        args = parser.parse_args(argv)
        result = (run_local_experiment(
            directory=args.runtime_dir, endpoint=args.endpoint, authorized=args.authorized_local,
            upstream_egress_acknowledged=args.acknowledge_upstream_egress,
        ) if args.execute else preflight(directory=args.runtime_dir, endpoint=args.endpoint))
        print(json.dumps(result, ensure_ascii=True, allow_nan=False))
        return 0 if result["status"] in {"preflight", "completed"} else 1
    except KeyboardInterrupt:
        print('{"status":"cancelled","error_code":"cancelled"}')
        return 3
    except Exception:
        print('{"status":"refused","error_code":"native_tools_experiment_refused"}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
