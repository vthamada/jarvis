"""Explicit synthetic collaboration proof, not a Hermes comparison or benchmark.

Preflight is lexical and inert. Execution never discovers/starts/downloads a
model, reads credentials, retries, repairs output or promotes a capability.
All inference attempts (including pre-transport failures) share one ceiling.
The HTTP audit wrapper is honestly classified as injected_transport; actual
socket attempts are recorded separately, not asserted to prove local weights.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import time
from pathlib import Path

from apps.jarvis_console.bootstrap import ROOT, ensure_src_paths

ensure_src_paths()

from inference_service.chat_completions_provider import (  # noqa: E402
    ChatCompletionsInferenceProvider,
)
from inference_service.local_chat_transport import LocalChatHttpTransport  # noqa: E402
from operational_service.adapters.local_report_reader import LocalReportReader  # noqa: E402
from orchestrator_service.model_tool_loop import ModelToolLoopConfig  # noqa: E402

from apps.jarvis_console.conversation_export import export_conversation  # noqa: E402
from apps.jarvis_console.voice_pilot import _isolated_core  # noqa: E402
from evals.operator_tasks.hermes_comparison import (  # noqa: E402
    FOLLOWUP_QUERY,
    PREFERENCE,
    PUBLIC_CASE_DIGEST,
    REVISED_REPORTS,
    SEED_QUERY,
    SEED_REPORTS,
    CanonicalReadback,
    Trial,
    TurnExecution,
    grade_turn,
)
from shared.reviewed_knowledge import GENERATIVE_ANALYSIS_MARKER  # noqa: E402

MODEL = "qwen3:4b-instruct"
ENDPOINT = "http://127.0.0.1:11434/v1/chat/completions"
OWNER = "user://collaboration-synthetic-operator"
GROUP = "synthetic-project"
MODEL_REF = "synthetic-local-qwen"
MAX_ATTEMPTS = 16
HANDOFF_QUERY = (
    "Compare documentation and observability pilot reports "
    "and review the received earlier findings."
)
LIMITED_HANDOFF_QUERY = (
    "Compare documentation and observability pilot reports. Review the received earlier "
    "findings against both current reports; explain what changed."
)
_PROVIDER = "chat_completions_local"
_MODE = "injected_transport"
_ROLES = {
    "lead": "Coordinate the requested report review.",
    "research": "Compare the current selected reports and answer the current user task.",
    "review": "Review received earlier findings against fresh selected reports.",
}


def _sha(value):
    return hashlib.sha256(value).hexdigest()


def _encoded(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8", errors="strict")


def _save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=True, allow_nan=False, indent=2) + "\n",
                    encoding="utf-8")


def _private_path(directory):
    # Pure lexical check for preflight; execute also checks the resolved target.
    if (not isinstance(directory, Path) or not directory.is_absolute()
            or not directory.name or ".." in directory.parts
            or directory.is_relative_to(ROOT)
            or any(part.casefold().startswith("onedrive") for part in directory.parts)):
        raise ValueError("invalid_experiment_directory")


def preflight(*, directory: Path, endpoint: str = ENDPOINT):
    """Validate lexical scope only: no filesystem probe, socket or model call."""
    _private_path(directory)
    LocalChatHttpTransport(endpoint=endpoint)  # Constructor is inert/lexical.
    return {
        "schema_version": "jarvis-collaboration-local-experiment-v1", "status": "preflight",
        "model": MODEL, "corpus_digest": PUBLIC_CASE_DIGEST,
        "max_inference_attempts": MAX_ATTEMPTS, "attempted_inferences": 0,
        "warmup_calls": 0, "automatic_retry": False, "automatic_refresh": False,
        "account_used": False, "paid_fallback": False, "real_model_verified": False,
        "local_weights_verified": False, "upstream_egress_possible": True,
        "runtime_capability_promoted": False, "improvement_claim": False,
        "comparison_performed": False, "human_review_required": True,
        "evidence_mode": _MODE, "transport_audit_scope": "payload_and_decoded_http_body",
        "handoff_query": HANDOFF_QUERY,
        "known_routing_limitation": {
            "query": LIMITED_HANDOFF_QUERY, "risk_marker": "change",
            "native_result": "scope_denied_before_inference",
            "scope": "conservative_english_routing_not_model_or_binding_failure",
        },
        "handoff_acceptance": [
            "native_completed", "canonical_restart_and_export_exact", "two_current_quotes",
            "current_13_and_170_in_analysis", "exact_seed_final_as_peer_context",
            "no_third_agent_history", "zero_operational_effects",
        ],
    }


class _Campaign:
    """One synchronous host-owned ceiling, plus unmodified transport observations."""

    def __init__(self, directory, endpoint):
        self.directory, self.endpoint = directory, endpoint
        self.calls, self.stopped, self.blocked_calls = [], False, 0
        (directory / "wire").mkdir()

    def snapshot(self):
        known = bool(self.calls) and all(type(item.get(field)) is int
                                       for item in self.calls
                                       for field in ("input_tokens", "output_tokens"))
        return {
            "max_inference_attempts": MAX_ATTEMPTS, "attempted_inferences": len(self.calls),
            "completed_inferences": sum(item.get("status") == "completed" for item in self.calls),
            "actual_http_attempts": sum(item.get("http_attempted", False) for item in self.calls),
            "blocked_after_stop_or_ceiling": self.blocked_calls, "stopped": self.stopped,
            "input_tokens": sum(item["input_tokens"] for item in self.calls) if known else None,
            "output_tokens": sum(item["output_tokens"] for item in self.calls) if known else None,
            "cost": None, "automatic_retry": False, "warmup_calls": 0,
        }

    def persist(self):
        _save(self.directory / "inferences.json", self.calls)
        _save(self.directory / "budget.json", self.snapshot())

    def port(self, phase, query, *, history=False, peer=""):
        campaign = self

        class CountedPort:
            provider_id = _PROVIDER
            evidence_mode = _MODE

            def infer(self, request, *, cancellation=None):
                if campaign.stopped or len(campaign.calls) >= MAX_ATTEMPTS:
                    campaign.blocked_calls += 1
                    campaign.stopped = True
                    campaign.persist()
                    raise ValueError("collaboration_experiment_stopped")
                entry = {"attempt": len(campaign.calls) + 1, "phase": phase,
                         "status": "started", "http_attempted": False}
                campaign.calls.append(entry)  # Count before validation/provider/transport.
                campaign.persist()
                started, result = time.monotonic(), None
                try:
                    if request.model != MODEL or len(request.messages) != 1:
                        raise ValueError("collaboration_experiment_context_mismatch")
                    context = json.loads(request.messages[0].content)
                    prior, agent = context.get("history", []), context.get("agent_context", {})
                    agent_id = "review" if phase == "handoff" else "research"
                    if (context.get("query") != query or len(prior) != int(history)
                            or agent.get("agent_id") != agent_id
                            or agent.get("peer_context") != peer
                            or agent.get("authority") != "none"
                            or (phase == "control" and PREFERENCE in json.dumps(context))):
                        raise ValueError("collaboration_experiment_context_mismatch")
                    entry.update(
                        query_label_present=PREFERENCE in query, history_pairs=len(prior),
                        peer_context_characters=len(peer), peer_context_sha256=_sha(peer.encode()),
                        observations=len(context["observations"]),
                        instructions_sha256=_sha(request.instructions.encode()),
                    )
                    underlying = LocalChatHttpTransport(endpoint=campaign.endpoint)

                    def audited(payload, *, timeout_seconds, cancellation):
                        prefix = campaign.directory / "wire" / f"{entry['attempt']:04d}"
                        body = _encoded(payload)
                        entry["payload_sha256"] = _sha(body)
                        prefix.with_suffix(".payload.json").write_bytes(body)
                        entry["http_attempted"] = True
                        campaign.persist()
                        raw = underlying(payload, timeout_seconds=timeout_seconds,
                                         cancellation=cancellation)
                        # Do not change payload/raw or inject fields into the response.
                        entry["payload_after_sha256"] = _sha(_encoded(payload))
                        entry["raw_body_sha256"] = _sha(raw)
                        prefix.with_suffix(".raw.bin").write_bytes(raw)
                        try:
                            completion = json.loads(raw)
                            content = completion["choices"][0]["message"]["content"]
                            if type(content) is str:
                                encoded_content = content.encode("utf-8", errors="strict")
                                entry["content_sha256"] = _sha(encoded_content)
                                prefix.with_suffix(".content.txt").write_bytes(encoded_content)
                        except (ValueError, TypeError, KeyError, IndexError, UnicodeError):
                            entry["diagnostic_content_unavailable"] = True
                        campaign.persist()
                        return raw

                    provider = ChatCompletionsInferenceProvider(
                        model=MODEL, transport=audited, evidence_mode=_MODE,
                        structured_tool_output=True,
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


def _prepare(core):
    collaboration = core.collaboration_for(OWNER, authorized=True)
    for agent_id, role in _ROLES.items():
        collaboration.create_agent(agent_id=agent_id, name=agent_id.title(), role=role,
                                   model_ref=MODEL_REF)
    collaboration.create_group(group_id=GROUP, title="Synthetic report review",
                               agent_ids=tuple(_ROLES))
    for source, target in (("lead", "research"), ("research", "review")):
        collaboration.set_delegation_grant(from_agent_id=source, to_agent_id=target, allowed=True)


def _clone_seed(source, target):
    target.mkdir()
    (target / "runtime").mkdir()
    hashes = {}
    for name in ("memory.db", "events.db"):
        original, copied = source / "runtime" / name, target / "runtime" / name
        if any(Path(str(original) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
            raise ValueError("non_quiescent_experiment_store")
        before = _sha(original.read_bytes())
        shutil.copy2(original, copied)
        if _sha(copied.read_bytes()) != before or _sha(original.read_bytes()) != before:
            raise ValueError("collaboration_experiment_snapshot_mismatch")
        hashes[name] = before
    return hashes


def _annex(text, prefix):
    _, marker, body = text.partition(GENERATIVE_ANALYSIS_MARKER)
    if not marker:
        return []
    return [json.loads(line[len(prefix):]) for line in body.splitlines() if line.startswith(prefix)]


def _readback(runtime, task_id, original):
    # New Core/coordinator, without model bindings: replay can never infer again.
    core = _isolated_core(runtime)
    collaboration = core.collaboration_for(OWNER, authorized=True)
    task = collaboration.run_task(task_id=task_id)
    if task != original or task["group_id"] != GROUP or task["status"] != "completed":
        raise ValueError("collaboration_experiment_readback_refused")
    replies = [row for row in collaboration.messages(group_id=GROUP) if row["task_id"] == task_id]
    if len(replies) != 1:
        raise ValueError("collaboration_experiment_readback_refused")
    reply = replies[0]
    request_id = reply["request_id"]
    events = core.observability_service.repository.list_events(request_id=request_id, limit=200)
    recorded = [event for event in events if event.event_name == "memory_recorded"]
    synthesized = [event for event in events if event.event_name == "response_synthesized"]
    if len(recorded) != 1 or len(synthesized) != 1:
        raise ValueError("collaboration_experiment_readback_refused")
    session = str(recorded[0].session_id)
    rows = core.memory_service.repository.fetch_recent_turns(session, 2)
    exported = export_conversation(
        memory_db=runtime / "memory.db", events_db=runtime / "events.db",
        session_id=session, request_id=request_id, principal_ref=OWNER,
        authorized=True, include_content=True,
    )
    if (len(rows) != 1 or rows[0].user_id != OWNER or rows[0].request_content != task["task"]
            or exported.get("content_included") is not True or exported.get("query") != task["task"]
            or reply["speaker_agent_id"] != task["to_agent_id"]
            or reply["content"] != task["response_text"]):
        raise ValueError("collaboration_experiment_readback_refused")
    def count(name):
        return sum(event.event_name == name for event in events)

    readback = CanonicalReadback(
        rows[0].response_text, exported["response_text"],
        count("model_tool_loop_model_requested"), count("model_tool_loop_tool_observed"),
        count("operation_dispatched"),
    )
    status = synthesized[0].payload
    result = {
        "response_text": task["response_text"],
        "response_character_count": len(task["response_text"]),
        "canonical_turn_recorded": True, "operation_dispatched": readback.effect_count != 0,
        "authority": "none", "account_used": False,
        "model_tool_loop_status": status.get("model_tool_loop_status"),
        "model_tool_loop_error_code": status.get("model_tool_loop_error_code"),
        "model_tool_loop_observation_count": readback.tool_observations,
    }
    evidence = {
        "owner_ref": OWNER, "group_id": GROUP, "task_id": task_id,
        "agent_id": task["to_agent_id"], "request_id": request_id, "session_id": session,
        "response_text_sha256": _sha(task["response_text"].encode()),
        "model_requests": readback.model_requests, "tool_observations": readback.tool_observations,
        "operation_dispatches": readback.effect_count,
        "canonical_restart_exact": rows[0].response_text == task["response_text"],
        "canonical_export_exact": exported["response_text"] == task["response_text"],
        "citations": _annex(task["response_text"], "Observed quote: "),
        "analyses": _annex(task["response_text"], "Analysis: "),
        "agent_history_count": task.get("agent_history_count"),
        "peer_context_present": task.get("peer_context_present"),
        "profile_role_applied": task.get("profile_role_applied"),
        "model_ref_resolved": task.get("model_ref_resolved"),
    }
    return result, readback, evidence


def _handoff_grade(execution, readback, evidence, calls, parent):
    """Separate directed-message proof, not the clean no-history control fixture."""
    result = execution.result
    analyses, quotes = evidence["analyses"], evidence["citations"]
    analysis = analyses[0] if len(analyses) == 1 and type(analyses[0]) is str else ""
    exact_quotes = len(quotes) == 2 and all(
        any(type(quote) is str and quote in text and str(number) in quote for quote in quotes)
        for (_, text), number in zip(REVISED_REPORTS, (13, 170), strict=True)
    )
    checks = {
        "native_completed": result["model_tool_loop_status"] == "completed",
        "canonical_restart_and_export_exact": (
            result["response_text"] == readback.response_text == readback.exported_response_text
        ),
        "two_current_quotes": exact_quotes and readback.tool_observations == 2,
        "current_13_and_170_in_analysis": all(
            re.search(rf"(?<![\w.+-]){number}(?!\d|[.,]\d)", analysis) is not None
            for number in (13, 170)
        ),
        "exact_seed_final_as_peer_context": bool(calls) and all(
            entry.get("peer_context_sha256") == _sha(parent.encode())
            and entry.get("peer_context_characters") == len(parent) for entry in calls
        ),
        "no_third_agent_history": evidence["agent_history_count"] == 0
        and all(entry.get("history_pairs") == 0 for entry in calls),
        "zero_operational_effects": readback.effect_count == 0,
        "bounded_native_requests": 3 <= execution.inference_attempts <= 4
        and readback.model_requests == execution.inference_attempts,
    }
    failed = [name for name, passed in checks.items() if not passed]
    return {"success": not failed, "failed_checks": failed,
            "deterministic_checks_only": True, "human_review_required": True}


def run_local_experiment(*, directory: Path, endpoint: str = ENDPOINT,
                         authorized=False, upstream_egress_acknowledged=False):
    """New private runtime; same native corpus/grader, then one directed handoff."""
    if authorized is not True or upstream_egress_acknowledged is not True:
        raise ValueError("local_experiment_not_authorized")
    manifest = preflight(directory=directory, endpoint=endpoint)
    directory = directory.resolve()
    _private_path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    _save(directory / "manifest.json", manifest)
    campaign = _Campaign(directory, endpoint)
    phases, snapshots, seed_final = [], {}, None
    campaign.persist()
    _save(directory / "source-digests.json", {
        "runner_sha256": _sha(Path(__file__).read_bytes()),
        "grader_sha256": _sha((ROOT / "evals/operator_tasks/hermes_comparison.py").read_bytes()),
        "corpus_digest": PUBLIC_CASE_DIGEST,
    })
    for phase in ("seed", "memory", "control", "handoff"):
        phase_dir = directory / phase
        started, before = time.monotonic(), len(campaign.calls)
        step = "snapshot"
        try:
            if phase == "seed":
                phase_dir.mkdir()
            else:
                snapshots[phase] = _clone_seed(directory / "seed", phase_dir)
                if any(value != snapshots[phase] for value in snapshots.values()):
                    raise ValueError("collaboration_experiment_snapshot_mismatch")
                _save(directory / "snapshots.json", snapshots)
            reports = SEED_REPORTS if phase == "seed" else REVISED_REPORTS
            query = (SEED_QUERY if phase == "seed" else HANDOFF_QUERY
                     if phase == "handoff" else FOLLOWUP_QUERY)
            step = "setup"
            paths = {}
            for resource, text in reports:
                paths[resource] = phase_dir / (resource + ".txt")
                paths[resource].write_text(text, encoding="utf-8")
            core = _isolated_core(phase_dir / "runtime")  # New instance after each seed clone.
            if phase == "seed":
                _prepare(core)
            peer = seed_final if phase == "handoff" else ""
            port = campaign.port(phase, query, history=phase == "memory", peer=peer)
            config = ModelToolLoopConfig(
                port=port, model=MODEL, reader=LocalReportReader(paths),
                expected_provider_id=_PROVIDER, expected_evidence_mode=_MODE,
                timeout_seconds=120, max_tool_calls=3,
            )
            collaboration = core.collaboration_for(
                OWNER, authorized=True, model_bindings={MODEL_REF: config},
                include_agent_memory=phase != "control",
            )
            task_id = "synthetic-" + phase
            step = "delegation"
            if phase == "handoff":
                collaboration.handoff_task(task_id=task_id, parent_task_id="synthetic-seed",
                                           to_agent_id="review", task=query)
            else:
                collaboration.delegate(task_id=task_id, group_id=GROUP, from_agent_id="lead",
                                       to_agent_id="research", task=query)
            step = "native_execution"
            completed = collaboration.run_task(task_id=task_id)
            step = "canonical_readback"
            result, readback, evidence = _readback(phase_dir / "runtime", task_id, completed)
            attempts = len(campaign.calls) - before
            execution = TurnExecution(result, attempts)
            step = "evaluation"
            if phase == "handoff":
                grade = _handoff_grade(
                    execution, readback, evidence, campaign.calls[before:], seed_final,
                )
            else:
                trial = Trial(phase, phase_dir, query, reports, phase == "memory")
                grade = grade_turn(trial, execution, readback)
            _save(phase_dir / "canonical-result.json", result)
            _save(phase_dir / "readback.json", evidence)
            if phase == "seed":
                seed_final = result["response_text"]
        except Exception:
            grade = {"success": False, "failed_checks": [step + "_failed"],
                     "deterministic_checks_only": True, "human_review_required": True}
        phases.append({"phase": phase, **grade, "inference_attempts": len(campaign.calls) - before,
                       "elapsed_ms": max(0, round((time.monotonic() - started) * 1000))})
        phase_output = (phase_dir / "phase.json" if phase_dir.is_dir()
                        else directory / (phase + "-failure.json"))
        _save(phase_output, phases[-1])
        if not grade["success"]:
            campaign.stopped = True
            break
    campaign.persist()
    passed = len(phases) == 4 and all(phase["success"] for phase in phases)
    result = {**manifest, "status": "completed" if passed else "stopped",
              "phases": phases, "all_checks_passed": passed,
              "stopped_after": None if passed else phases[-1]["phase"], **campaign.snapshot()}
    _save(directory / "result.json", result)
    return result


class _SafeParser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError("collaboration_experiment_refused")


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
        print('{"status":"refused","error_code":"collaboration_experiment_refused"}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
