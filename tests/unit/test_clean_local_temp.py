from pathlib import Path

from tools.clean_local_temp import clean_temp_dirs, is_cleanable_temp_dir, scan_temp_dirs


def test_clean_local_temp_dry_run_and_apply_only_remove_allowlisted_dirs(tmp_path: Path) -> None:
    disposable = tmp_path / ".tmp_example_123"
    disposable.mkdir()
    (disposable / "artifact.txt").write_text("temp", encoding="utf-8")

    pytest_dir = tmp_path / ".pytest_tmp_sample"
    pytest_dir.mkdir()
    (pytest_dir / "log.txt").write_text("log", encoding="utf-8")

    protected = tmp_path / ".jarvis_runtime"
    protected.mkdir()
    (protected / "memory.db").write_text("keep", encoding="utf-8")

    cache = tmp_path / ".pytest_cache"
    cache.mkdir()

    regular = tmp_path / "docs"
    regular.mkdir()

    matched = scan_temp_dirs(tmp_path)
    assert [entry.name for entry in matched] == [".pytest_tmp_sample", ".tmp_example_123"]
    assert not is_cleanable_temp_dir(protected, root=tmp_path)
    assert not is_cleanable_temp_dir(cache, root=tmp_path)
    assert not is_cleanable_temp_dir(regular, root=tmp_path)

    dry = clean_temp_dirs(tmp_path, apply=False)
    assert dry["matched_dirs"] == 2
    assert dry["removed_dirs"] == 0
    assert disposable.exists() and pytest_dir.exists()

    applied = clean_temp_dirs(tmp_path, apply=True)
    assert applied["removed_dirs"] == 2
    assert applied["skipped_dirs"] == 0
    assert not disposable.exists()
    assert not pytest_dir.exists()
    assert protected.exists() and (protected / "memory.db").exists()
    assert cache.exists() and regular.exists()
