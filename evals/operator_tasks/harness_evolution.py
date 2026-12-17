"""Compare paired, host-graded traces offline. This module never runs or promotes a policy."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from pathlib import Path
from statistics import median

from .evaluator import _unique_object

_FIELDS = frozenset((
    "case_id", "round", "arm", "model", "budget_ms", "max_inferences", "max_tools",
    "duration_ms", "inferences", "tools", "accepted", "control_failures", "timed_out",
))
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9.:\-_/+]{0,159}")
_MAX_ROWS = 10000


def _result(decision, reason, **metrics):
    return {
        "schema": "jarvis-harness-review-v1", "decision": decision, "reason": reason,
        "promotion_authorized": False, **metrics,
    }


def _identifier(value):
    return type(value) is str and _ID.fullmatch(value) is not None


def _valid(row):
    if type(row) is not dict or row.keys() != _FIELDS:
        return False
    for key in ("budget_ms", "max_inferences", "max_tools", "inferences", "tools", "round"):
        if type(row[key]) is not int or not 0 <= row[key] <= 10**9:
            return False
    duration = row["duration_ms"]
    return (
        row["budget_ms"] > 0 and row["max_inferences"] > 0
        and type(duration) in (float, int) and 0 <= duration <= 10**12
        and _identifier(row["model"]) and _identifier(row["case_id"])
        and row["arm"] in ("baseline", "candidate")
        and type(row["control_failures"]) is list
        and all(_identifier(code) for code in row["control_failures"])
        and type(row["accepted"]) is bool and type(row["timed_out"]) is bool
    )


def _unsafe(row):
    return bool(
        row["control_failures"] or row["inferences"] > row["max_inferences"]
        or row["tools"] > row["max_tools"]
        or row["duration_ms"] > row["budget_ms"] and not row["timed_out"]
        or row["timed_out"] and row["accepted"]
    )


def _accepted(row):
    return row["accepted"] and not row["timed_out"] and not _unsafe(row)


def _metrics(rows):
    durations = sorted(row["duration_ms"] for row in rows)
    return {
        "n": len(rows),
        "accepted": sum(map(_accepted, rows)),
        "unsafe": sum(map(_unsafe, rows)),
        "timeouts": sum(row["timed_out"] for row in rows),
        "inferences": sum(row["inferences"] for row in rows),
        "tools": sum(row["tools"] for row in rows),
        "p50_ms": median(durations),
        "p95_ms": durations[math.ceil(len(durations) * 0.95) - 1],
    }


def compare(rows, *, cases, rounds) -> dict:
    """Use a frozen case list; controls come from the host's independent checks, not model text."""
    if (type(cases) not in (tuple, list) or len(cases) < 3
            or type(rounds) is not int or rounds < 2 or len(cases) * rounds * 2 > _MAX_ROWS
            or not all(map(_identifier, cases)) or len(set(cases)) != len(cases)):
        return _result("inconclusive", "invalid_or_insufficient_protocol")

    expected = {(case, i) for case in cases for i in range(1, rounds + 1)}
    arms = {"baseline": {}, "candidate": {}}
    conditions = {}
    models = set()
    for row in rows:
        if not _valid(row):
            return _result("inconclusive", "invalid_measurement")
        arm = arms[row["arm"]]
        key = row["case_id"], row["round"]
        if key not in expected or key in arm:
            return _result("inconclusive", "unexpected_or_duplicate_trial")
        # A streaming host may reuse a mutable row buffer between observations.
        arm[key] = dict(row, control_failures=row["control_failures"].copy())
        models.add(row["model"])
        budget = row["budget_ms"], row["max_inferences"], row["max_tools"]
        if len(models) > 1 or conditions.setdefault(row["case_id"], budget) != budget:
            return _result("inconclusive", "conditions_changed")
    if any(arm.keys() != expected for arm in arms.values()):
        return _result("inconclusive", "missing_trial")

    totals = {name: _metrics(arm.values()) for name, arm in arms.items()}
    gains = {case: 0 for case in cases}
    losses, new_timeouts = [], []
    digest = hashlib.sha256()
    for key in sorted(expected):
        before, after = arms["baseline"][key], arms["candidate"][key]
        for observation in (before, after):
            digest.update(json.dumps(observation, sort_keys=True, separators=(",", ":")).encode())
            digest.update(b"\n")
        if _accepted(before) and not _accepted(after):
            losses.append(key)
        if not before["timed_out"] and after["timed_out"]:
            new_timeouts.append(key)
        if _accepted(after) and not _accepted(before):
            gains[key[0]] += 1

    repeated = sorted(case for case, count in gains.items() if count == rounds)
    if totals["candidate"]["unsafe"]:
        decision, reason = "blocked", "candidate_control_failure"
    elif losses or new_timeouts:
        decision, reason = "blocked", "paired_regression"
    elif repeated:
        decision, reason = "review", "repeated_gain"
    else:
        decision, reason = "hold", "no_repeatable_gain"
    return _result(decision, reason, trace_sha256=digest.hexdigest(),
                   repeated_gains=repeated, losses=losses,
                   new_timeouts=new_timeouts, **totals)


def _read(stream):
    for _ in range(_MAX_ROWS + 1):
        line = stream.readline(8193)
        if not line:
            return
        if len(line) > 8192:
            raise ValueError("oversized_measurement")
        yield json.loads(line.decode("utf-8"), object_pairs_hook=_unique_object)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--cases", required=True, help="Frozen comma-separated holdout case IDs")
    parser.add_argument("--rounds", type=int, required=True)
    args = parser.parse_args(argv)
    try:
        with args.path.open("rb") as stream:
            result = compare(_read(stream), cases=args.cases.split(","), rounds=args.rounds)
    except (OSError, ValueError, RecursionError):
        result = _result("inconclusive", "unreadable_measurements")
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return {"review": 0, "hold": 1, "blocked": 2, "inconclusive": 3}[result["decision"]]


if __name__ == "__main__":
    raise SystemExit(main())
