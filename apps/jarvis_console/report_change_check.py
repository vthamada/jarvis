"""Check one operator-selected local report against a previous digest."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from pathlib import Path

from apps.jarvis_console.bootstrap import ensure_src_paths

_SCHEMA = "jarvis-report-change-check-v1"
_DIGEST = re.compile(r"[a-f0-9]{64}\Z", re.ASCII)


def check_report(report: Path, *, authorized=False, previous_sha256=None) -> dict:
    """Propose a baseline or a follow-up; never persist, notify, or call Core."""
    if (authorized is not True or not isinstance(report, Path) or not report.is_absolute()
            or ".." in report.parts or str(report).startswith(("\\\\", "//"))
            or (previous_sha256 is not None and (
                type(previous_sha256) is not str or not _DIGEST.fullmatch(previous_sha256)
            ))):
        raise ValueError("report_change_check_refused")
    ensure_src_paths()
    from operational_service.adapters.local_report_reader import LocalReportReader

    deadline = time.monotonic() + 5
    # Each explicit check observes the current version. The reader pins one
    # bounded stable read within the check; a legitimate update is not a retry.
    reader = LocalReportReader({"selected": report})
    observed = reader.read("selected", deadline_monotonic=deadline)
    digest = hashlib.sha256(observed.encode("utf-8")).hexdigest()
    state = ("baseline" if previous_sha256 is None else
             "unchanged" if digest == previous_sha256 else "changed")
    return _observation(state, digest)


def _observation(state: str, digest: str) -> dict:
    return {
        "schema_version": _SCHEMA,
        "status": state,
        "observed_sha256": digest,
        "followup_candidate": state == "changed",
        "content_included": False,
        "notification_sent": False,
        "authority": "none",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--previous-sha256")
    parser.add_argument("--authorized", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = check_report(
            args.report, authorized=args.authorized, previous_sha256=args.previous_sha256,
        )
    except (ValueError, OSError):
        print('{"status":"refused","error_code":"report_change_check_refused"}')
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
