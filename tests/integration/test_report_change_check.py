import hashlib
import json
from pathlib import Path

import pytest
from operational_service.adapters.local_report_reader import LocalReportReader

from apps.jarvis_console.report_change_check import check_report, main


def test_report_change_candidate_without_persisting_or_copying_content(tmp_path):
    report = tmp_path / "report.txt"
    initial = b"status: draft\r\n"
    report.write_bytes(initial)
    first = check_report(report, authorized=True)
    assert first == {
        "schema_version": "jarvis-report-change-check-v1",
        "status": "baseline",
        "observed_sha256": hashlib.sha256(initial).hexdigest(),
        "followup_candidate": False,
        "content_included": False,
        "notification_sent": False,
        "authority": "none",
    }
    unchanged = check_report(report, authorized=True, previous_sha256=first["observed_sha256"])
    assert unchanged["status"] == "unchanged" and not unchanged["followup_candidate"]
    updated = "status: revisão concluída".encode()
    report.write_bytes(updated)
    changed = check_report(report, authorized=True, previous_sha256=first["observed_sha256"])
    assert changed["status"] == "changed" and changed["followup_candidate"] is True
    assert changed["observed_sha256"] == hashlib.sha256(updated).hexdigest()
    assert report.read_bytes() == updated and tuple(tmp_path.iterdir()) == (report,)


def test_requires_selected_absolute_path_opt_in_and_valid_baseline(monkeypatch, tmp_path):
    report = tmp_path / "report.txt"
    monkeypatch.setattr(LocalReportReader, "read", lambda *_a, **_kw: pytest.fail("read called"))
    for path, authorized, previous in (
        (report, False, None), (report, True, "truncated"), (Path("report.txt"), True, None),
    ):
        with pytest.raises(ValueError, match="report_change_check_refused"):
            check_report(path, authorized=authorized, previous_sha256=previous)


def test_cli_refuses_oversized_source_with_no_report_content_or_paths(tmp_path, capsys):
    report = tmp_path / "private-report.txt"
    report.write_bytes(b"x" * 8193)
    assert main(["--authorized", "--report", str(report)]) == 2
    assert json.loads(capsys.readouterr().out) == {
        "status": "refused", "error_code": "report_change_check_refused",
    }
