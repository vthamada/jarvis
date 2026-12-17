"""Opt-in structured-output plus Hermes replay comparison over the fixed corpus.

Reuses the existing native experiment's attempt ledger, transport audit, Core
execution, canonical restart/export, seed snapshots and unchanged public grader.
Only provider presentation differs: structured plus replay versus structured.
Not unchanged Hermes, semantic quality, local-weight verification or superiority.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from evals.operator_tasks import native_tools_experiment as harness

ENDPOINT = harness.ENDPOINT
_ARMS = ("structured_replay", "structured_baseline")


class _ReplayCampaign(harness._NativeCampaign):
    def _provider_options(self, arm):
        return {"native_tool_calls": False, "structured_tool_output": True,
                "hermes_context": arm == "structured_replay"}


def preflight(*, directory: Path, endpoint: str = ENDPOINT):
    """Reuse the inert lexical guard, never construct a runtime or call a model."""
    result = harness.preflight(directory=directory, endpoint=endpoint)
    result.update(
        schema_version="jarvis-structured-replay-experiment-v1",
        sequential_order=list(_ARMS),
        provider_profiles={
            arm: {"native_tool_calls": False, "structured_tool_output": True,
                  "hermes_context": arm == "structured_replay"} for arm in _ARMS
        },
    )
    return result


def run_local_experiment(*, directory: Path, endpoint: str = ENDPOINT,
                         authorized=False, upstream_egress_acknowledged=False):
    """Candidate first; one shared 24-attempt budget, global stop on first failure."""
    if authorized is not True or upstream_egress_acknowledged is not True:
        raise ValueError("local_experiment_not_authorized")
    manifest = preflight(directory=directory, endpoint=endpoint)
    directory = directory.resolve()
    harness._private_path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    harness._save(directory / "manifest.json", manifest)
    harness._save(directory / "source-digests.json", {
        "runner_sha256": harness._sha(Path(__file__).read_bytes()),
        "shared_runner_sha256": harness._sha(Path(harness.__file__).read_bytes()),
        "grader_sha256": harness._sha(
            (harness.ROOT / "evals/operator_tasks/hermes_comparison.py").read_bytes()),
        "collaboration_helpers_sha256": harness._sha(
            (harness.ROOT / "evals/operator_tasks/collaboration_local_experiment.py").read_bytes()),
        "corpus_digest": harness.PUBLIC_CASE_DIGEST,
    })
    campaign = _ReplayCampaign(directory, endpoint)
    campaign.persist()
    arms = {name: {"name": name, "status": "not_started", "turns": [],
                   "all_checks_passed": False} for name in _ARMS}
    snapshots, stopped_after = [], None
    for name in _ARMS:
        arms[name] = harness._run_arm(directory / name, name, campaign, snapshots)
        if not arms[name]["all_checks_passed"]:
            campaign.stopped = True
            stopped_after = name + ":" + arms[name]["stopped_after"]
            break
    campaign.persist()
    paired = all(arms[name].get("schema_version") is not None for name in _ARMS)
    passed = all(arms[name]["all_checks_passed"] for name in _ARMS)
    comparison = (harness.compare_conversations(
        arms["structured_baseline"], arms["structured_replay"],
    ) if paired else {"comparison_status": "not_run", "reason": "global_stop_before_baseline",
                      "improvement_claim": False})
    result = {**manifest, **campaign.snapshot(), "status": "completed" if passed else "stopped",
              "arms": arms, "comparison": comparison, "all_checks_passed": passed,
              "stopped_after": stopped_after, "paired_observations_available": paired,
              "comparison_performed": paired and passed}
    harness._save(directory / "result.json", result)
    return result


class _SafeParser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError("structured_replay_experiment_refused")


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
        print('{"status":"refused","error_code":"structured_replay_experiment_refused"}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
