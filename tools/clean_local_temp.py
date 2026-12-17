"""Safely inspect or remove disposable root-level temporary directories.

Only matches explicit ephemeral test/audit prefixes directly under the
repository root. Never touches `.jarvis_runtime`, `.git`, `.venv`, symlinks,
junctions, or any operator workspace outside the allowlisted prefixes.
"""

from __future__ import annotations

import os
import shutil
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


def is_cleanable_temp_dir(entry: Path, *, root: Path = ROOT) -> bool:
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
        if not is_cleanable_temp_dir(child, root=root):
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


def _handle_remove_readonly(func, path, _exc_info) -> None:
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        func(path)
    except OSError:
        raise


def clean_temp_dirs(root: Path = ROOT, *, apply: bool = False) -> dict[str, int | list[str]]:
    entries = scan_temp_dirs(root)
    removed: list[str] = []
    skipped: list[str] = []
    total_files = 0
    total_bytes = 0
    for item in entries:
        total_files += item.file_count
        total_bytes += item.total_bytes
        if not apply:
            continue
        if not is_cleanable_temp_dir(item.path, root=root):
            skipped.append(item.name)
            continue
        try:
            shutil.rmtree(item.path, onerror=_handle_remove_readonly)
            removed.append(item.name)
        except OSError:
            skipped.append(item.name)
    return {
        "matched_dirs": len(entries),
        "removed_dirs": len(removed),
        "skipped_dirs": len(skipped),
        "total_files": total_files,
        "total_bytes": total_bytes,
        "names": [item.name for item in entries],
        "removed": removed,
        "skipped": skipped,
    }


def main() -> None:
    parser = ArgumentParser(
        description="Inspect or remove disposable root-level temporary directories."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually remove matched directories (defaults to dry-run).",
    )
    args = parser.parse_args()
    summary = clean_temp_dirs(ROOT, apply=args.apply)
    mode = "apply" if args.apply else "dry-run"
    mb = summary["total_bytes"] / (1024 * 1024)
    print(
        f"[clean-local-temp] mode={mode} matched={summary['matched_dirs']} "
        f"removed={summary['removed_dirs']} skipped={summary['skipped_dirs']} "
        f"files={summary['total_files']} size_mb={mb:.2f}"
    )


if __name__ == "__main__":
    main()
