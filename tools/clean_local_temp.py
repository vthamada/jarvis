"""Read-only inventory of possible repository test artifacts.

A prefix cannot prove that a report is disposable. File counts and sizes
are estimates: inaccessible files, symlinks and reparse points are excluded.
"""

from __future__ import annotations

import os
import stat
from argparse import ArgumentParser
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWED_PREFIXES = (
    ".pytest_",
    ".test-tmp",
    ".tmp_",
    ".audit_",
)
PROTECTED_NAMES = frozenset({
    ".git",
    ".venv",
    ".jarvis_runtime",
    ".test_runtime",
    ".research",
    ".agents",
    ".github",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
})


@dataclass(frozen=True)
class TempDirEntry:
    name: str
    path: Path
    file_count: int
    total_bytes: int


def _is_reparse_or_symlink(path: Path) -> bool:
    if path.is_symlink():
        return True
    try:
        st = os.lstat(path)
    except OSError:
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x0400)
    return bool(attrs & reparse_flag)


def is_temp_candidate(entry: Path, *, root: Path = ROOT) -> bool:
    """Return True only for real, non-link direct children matching ephemeral prefixes."""
    if entry.parent.resolve() != root.resolve():
        return False
    name = entry.name
    if name in PROTECTED_NAMES or not any(name.startswith(prefix) for prefix in ALLOWED_PREFIXES):
        return False
    if _is_reparse_or_symlink(entry):
        return False
    return entry.is_dir()


def scan_temp_dirs(root: Path = ROOT) -> list[TempDirEntry]:
    entries: list[TempDirEntry] = []
    for child in sorted(root.iterdir(), key=lambda p: p.name):
        if not is_temp_candidate(child, root=root):
            continue
        file_count = 0
        total_bytes = 0
        for dirpath, dirnames, filenames in os.walk(child, followlinks=False):
            dirnames[:] = [
                d for d in dirnames if not _is_reparse_or_symlink(Path(dirpath) / d)
            ]
            for filename in filenames:
                file_path = Path(dirpath) / filename
                if _is_reparse_or_symlink(file_path):
                    continue
                try:
                    total_bytes += file_path.lstat().st_size
                    file_count += 1
                except OSError:
                    continue
        entries.append(
            TempDirEntry(
                name=child.name,
                path=child,
                file_count=file_count,
                total_bytes=total_bytes,
            )
        )
    return entries


def main() -> None:
    parser = ArgumentParser(description="List possible test artifacts without removing anything.")
    parser.parse_args()
    entries = scan_temp_dirs()
    for entry in entries:
        print(f"{entry.name!r} files={entry.file_count} bytes={entry.total_bytes}")
    print(f"[inventory-only] candidates={len(entries)} bytes={sum(e.total_bytes for e in entries)}")


if __name__ == "__main__":
    main()
