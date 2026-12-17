"""Gate retention owns one fresh run, not the operator's temporary directory."""

import json
import os
from argparse import Namespace
from pathlib import Path
from subprocess import run
from sys import executable
from uuid import uuid4

import pytest

from tools import engineering_gate
from tools import gate_temp_retention as retention

PASSED = '<testsuites><testsuite tests="1" failures="0" errors="0"/></testsuites>'


def configure(monkeypatch, parent, *, mode="standard", keep=False, fail_at=None):
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    monkeypatch.setattr(engineering_gate, "ROOT", parent / "repository")
    monkeypatch.setattr(engineering_gate, "parse_args", lambda: Namespace(
        mode=mode, include_controlled=False, temp_root=parent, keep_temp=keep,
    ))
    runs = []

    def step_runner(step, *, temp_root):
        if not runs:
            runs.append(temp_root)
        if step.label == "pytest":
            (temp_root / "pytest").mkdir()
            (temp_root / "pytest" / "synthetic.wav").write_bytes(b"synthetic" * 100)
            (temp_root / "jarvis-tests").mkdir()
            (temp_root / "jarvis-tests" / "fixture.db").write_bytes(b"fixture")
            (temp_root / "pytest-results.xml").write_text(PASSED, encoding="utf-8")
            (temp_root / "gate.log").write_text("diagnostic", encoding="utf-8")
        if step.label == fail_at:
            raise RuntimeError("controlled step failure")

    monkeypatch.setattr(engineering_gate, "run_step", step_runner)
    return runs


@pytest.mark.parametrize("mode", ["standard", "release"])
def test_success_removes_only_own_payload_preserving_reports_and_neighbors(
    tmp_path, monkeypatch, mode,
):
    neighbor = tmp_path / "project-and-chat-history.txt"
    neighbor.write_text("preserve", encoding="utf-8")
    runs = configure(monkeypatch, tmp_path, mode=mode)
    engineering_gate.main()
    root = runs[0]
    assert not (root / "pytest").exists()
    assert not (root / "jarvis-tests").exists()
    assert (root / "pytest-results.xml").read_text(encoding="utf-8") == PASSED
    assert (root / "gate.log").read_text(encoding="utf-8") == "diagnostic"
    assert neighbor.read_text(encoding="utf-8") == "preserve"
    receipt = json.loads((root / "temp-retention.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "pruned"
    assert receipt["deleted_files"] == 2
    assert receipt["deleted_bytes"] == 907


@pytest.mark.parametrize("mode", ["standard", "release"])
def test_keep_temp_preserves_successful_payload(tmp_path, monkeypatch, mode):
    runs = configure(monkeypatch, tmp_path, mode=mode, keep=True)
    engineering_gate.main()
    assert (runs[0] / "pytest" / "synthetic.wav").exists()
    assert (runs[0] / "jarvis-tests" / "fixture.db").exists()


@pytest.mark.parametrize("fail_at", ["pytest", "axis artifact verification"])
def test_failure_keeps_payload_and_never_announces_success(
    tmp_path, monkeypatch, capsys, fail_at,
):
    runs = configure(monkeypatch, tmp_path, mode="release", fail_at=fail_at)
    with pytest.raises(RuntimeError, match="controlled step failure"):
        engineering_gate.main()
    assert (runs[0] / "pytest" / "synthetic.wav").exists()
    assert (runs[0] / "pytest-results.xml").read_text(encoding="utf-8") == PASSED
    assert "all checks passed" not in capsys.readouterr().out


@pytest.mark.parametrize("enabled", [True, False])
def test_cli_keep_temp_is_explicit_opt_out(monkeypatch, enabled):
    args = ["engineering_gate.py", *(["--keep-temp"] if enabled else [])]
    monkeypatch.setattr("sys.argv", args)
    assert engineering_gate.parse_args().keep_temp is enabled


def workspace(tmp_path):
    owner = retention.create_gate_temp(
        tmp_path / f"jarvis-engineering-gate-{uuid4().hex}", tmp_path / "repo",
    )
    root = owner.root
    (root / "pytest-results.xml").write_text(PASSED, encoding="utf-8")
    (root / "pytest").mkdir()
    (root / "pytest" / "fixture.bin").write_bytes(b"old")
    return owner


@pytest.mark.parametrize("report", [
    "missing", "broken XML", '<testsuite tests="-1" failures="0" errors="0"/>',
    '<testsuite tests="0" failures="0" errors="0"/>',
    '<testsuite tests="1" failures="1" errors="0"/>',
    '<testsuite tests="1" failures="0" errors="1"/>',
    '<testsuite tests="1" failures="0" errors="0"><testcase><failure/></testcase></testsuite>',
    '<!DOCTYPE testsuite><testsuite tests="1" failures="0" errors="0"/>',
])
def test_missing_invalid_empty_or_failed_report_retains_every_fixture(tmp_path, report):
    owner = workspace(tmp_path)
    path = owner.root / "pytest-results.xml"
    if report == "missing":
        path.unlink()
    else:
        path.write_text(report, encoding="utf-8")
    result = retention.prune_successful_temp(owner)
    assert result["status"] == "retained" and result["deleted_files"] == 0
    assert (owner.root / "pytest" / "fixture.bin").read_bytes() == b"old"


def test_existing_workspace_is_never_adopted(tmp_path):
    owner = workspace(tmp_path)
    with pytest.raises(FileExistsError):
        retention.create_gate_temp(owner.root, tmp_path / "repo")
    assert (owner.root / "pytest" / "fixture.bin").read_bytes() == b"old"


@pytest.mark.parametrize("which", ["repository", "child", "relative", "wrong_name"])
def test_invalid_root_is_rejected_without_creation(tmp_path, which):
    repo = tmp_path / "repo"
    roots = {"repository": repo, "child": repo / f"jarvis-engineering-gate-{uuid4().hex}",
             "relative": Path("relative"), "wrong_name": tmp_path / "unowned"}
    with pytest.raises(ValueError):
        retention.create_gate_temp(roots[which], repo)
    assert list(tmp_path.iterdir()) == []


def test_changed_root_identity_retains_both_old_and_new_directories(tmp_path):
    owner = workspace(tmp_path)
    moved = tmp_path / "original-owned-run"
    owner.root.rename(moved)
    owner.root.mkdir()
    sentinel = owner.root / "unowned.txt"
    sentinel.write_text("new data", encoding="utf-8")
    result = retention.prune_successful_temp(owner)
    assert result["status"] == "retained" and result["deleted_files"] == 0
    assert not result["receipt_written"]
    assert sentinel.read_text(encoding="utf-8") == "new data"
    assert (moved / "pytest" / "fixture.bin").exists()


def test_nested_directory_link_is_not_followed_or_pruned(tmp_path):
    owner = workspace(tmp_path)
    outside = tmp_path / "project-and-chats"
    outside.mkdir()
    sentinel = outside / "history.txt"
    sentinel.write_text("preserve", encoding="utf-8")
    alias = owner.root / "pytest" / "redirect"
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(outside), str(alias))
    else:
        alias.symlink_to(outside, target_is_directory=True)
    try:
        result = retention.prune_successful_temp(owner)
        assert result["status"] == "pruned" and result["deleted_files"] == 1
        assert result["retained_links"] == 1
        assert not (owner.root / "pytest" / "fixture.bin").exists()
        assert os.path.lexists(alias)
        assert sentinel.read_text(encoding="utf-8") == "preserve"
    finally:
        if os.name == "nt":
            alias.rmdir()
        else:
            alias.unlink()


def test_changed_file_after_scan_is_not_deleted(tmp_path, monkeypatch):
    owner = workspace(tmp_path)
    original_scan = retention._scan

    def scan_then_change(current):
        result = original_scan(current)
        (current.root / "pytest" / "fixture.bin").write_bytes(b"new content")
        return result

    monkeypatch.setattr(retention, "_scan", scan_then_change)
    result = retention.prune_successful_temp(owner)
    assert result["status"] == "retained" and result["deleted_files"] == 0
    assert (owner.root / "pytest" / "fixture.bin").read_bytes() == b"new content"


@pytest.mark.parametrize("keep", [True, False])
def test_existing_retention_receipt_is_not_overwritten_or_reopened(tmp_path, keep):
    owner = workspace(tmp_path)
    report = owner.root / "temp-retention.json"
    report.write_text("preserve", encoding="utf-8")
    result = retention.prune_successful_temp(owner, keep=keep)
    assert not result["receipt_written"]
    assert report.read_text(encoding="utf-8") == "preserve"
    assert (owner.root / "pytest" / "fixture.bin").exists()


def test_parent_replaced_with_redirect_after_scan_never_deletes_target(tmp_path, monkeypatch):
    owner = workspace(tmp_path)
    outside = tmp_path / "project"
    outside.mkdir()
    (outside / "fixture.bin").write_bytes(b"real project data")
    original_scan = retention._scan
    alias, moved = owner.root / "pytest", owner.root / "moved-pytest"

    def replace_parent(current):
        result = original_scan(current)
        alias.rename(moved)
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(outside), str(alias))
        else:
            alias.symlink_to(outside, target_is_directory=True)
        return result

    monkeypatch.setattr(retention, "_scan", replace_parent)
    try:
        result = retention.prune_successful_temp(owner)
        assert result["status"] == "retained" and result["deleted_files"] == 0
        assert (outside / "fixture.bin").read_bytes() == b"real project data"
        assert (moved / "fixture.bin").read_bytes() == b"old"
    finally:
        if os.name == "nt":
            alias.rmdir()
        else:
            alias.unlink()
        moved.rename(alias)


def test_real_child_pytest_report_and_payload_flow_through_gate_retention(tmp_path):
    # A real pytest child proves the retention boundary, not a substitute for a
    # complete standard gate. Static steps are omitted only in this fixture.
    sample = tmp_path / "test_retention_probe.py"
    sample.write_text(
        "def test_payload(tmp_path):\n"
        "    (tmp_path / 'synthetic.bin').write_bytes(b'x' * 4096)\n", encoding="utf-8",
    )
    parent = tmp_path / "private"
    parent.mkdir()
    program = (
        "import sys; from argparse import Namespace; from pathlib import Path; "
        "from tools import engineering_gate as gate; "
        "gate.ROOT=Path(sys.argv[1])/'repository'; "
        "gate.parse_args=lambda: Namespace(mode='standard',include_controlled=False,"
        "temp_root=Path(sys.argv[1]),keep_temp=False); "
        "build=gate.build_gate_steps; "
        "gate.build_gate_steps=lambda **kw: [gate.GateStep(s.label,s.command+[sys.argv[2]]) "
        "for s in build(**kw) if s.label=='pytest']; gate.main()"
    )
    result = run([executable, "-B", "-c", program, str(parent), str(sample)],
                 cwd=Path(__file__).resolve().parents[2], capture_output=True,
                 text=True, check=False, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    roots = list(parent.iterdir())
    assert len(roots) == 1
    assert not list(roots[0].rglob("synthetic.bin"))
    receipt = json.loads((roots[0] / "temp-retention.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "pruned" and receipt["deleted_bytes"] >= 4096
    assert (roots[0] / "pytest-results.xml").exists()
