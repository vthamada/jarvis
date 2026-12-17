from pathlib import Path

import pytest

from tools import clean_local_temp as inventory


def test_local_temp_inventory_preserves_unreviewed_results(tmp_path: Path) -> None:
    for name in [".tmp_example", ".audit_run", ".pytest_tmp_1", ".test-tmp2",
                 ".jarvis_runtime", ".pytest_cache", "docs"]:
        folder = tmp_path / name
        folder.mkdir()
        (folder / "report.txt").write_text("keep", encoding="utf-8")
    files = sorted(tmp_path.rglob("report.txt"))
    entries = inventory.scan_temp_dirs(tmp_path)
    assert [e.name for e in entries] == [
        ".audit_run", ".pytest_tmp_1", ".test-tmp2", ".tmp_example",
    ]
    assert all(e.file_count == 1 and e.total_bytes == 4 for e in entries)
    assert all(file.read_text(encoding="utf-8") == "keep" for file in files)


def test_inventory_cannot_apply_deletion(monkeypatch) -> None:
    monkeypatch.setattr("sys.argv", ["clean_local_temp.py", "--apply"])
    with pytest.raises(SystemExit) as failure:
        inventory.main()
    assert failure.value.code == 2


def test_inventory_avoids_reparse_points(tmp_path, monkeypatch) -> None:
    nested = tmp_path / ".audit_run" / "nested"
    nested.mkdir(parents=True)
    (nested / "private").write_text("omit", encoding="utf-8")
    outside = tmp_path / ".tmp_outside"
    outside.mkdir()
    monkeypatch.setattr(inventory, "_is_reparse_or_symlink", lambda p: p in (nested, outside))
    entries = inventory.scan_temp_dirs(tmp_path)
    assert [entry.name for entry in entries] == [".audit_run"]
    assert entries[0].file_count == 0
