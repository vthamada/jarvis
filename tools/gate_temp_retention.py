"""Bounded retention for one fresh gate workspace, never a general disk cleaner.

No historical roots are discovered. Only the owner returned by creation may be
used after all gate steps succeed. Root-level evidence is retained verbatim.
Links are neither traversed nor removed; their ancestors remain. Special files,
changed identities and invalid reports retain the payload.
This is not a sandbox against a hostile concurrent filesystem writer.
"""

from __future__ import annotations

import hashlib
import json
import re
import stat
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

_NAME = re.compile(r"jarvis-engineering-gate-[a-f0-9]{32}\Z")
_REPORT_LIMIT = 16 * 1024 * 1024


def _plain(path: Path):
    info = path.lstat()
    if (stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400
            or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode))):
        raise ValueError("unsafe_tree")
    return info


def _identity(info):
    return info.st_dev, info.st_ino


@dataclass(frozen=True)
class GateTempOwner:
    root: Path
    root_identity: tuple[int, int]
    parent_identity: tuple[int, int]


def create_gate_temp(root: Path, repository: Path) -> GateTempOwner:
    """Create, do not adopt, an absolute UUID child outside the repository."""
    if root.exists() or root.is_symlink():
        raise FileExistsError("gate temporary root already exists")
    if (not root.is_absolute() or not _NAME.fullmatch(root.name)
            or root.is_relative_to(repository.resolve())):
        raise ValueError("invalid_gate_temp_root")
    parent = root.parent.resolve(strict=True)
    if root.parent != parent:
        raise ValueError("invalid_gate_temp_root")
    parent_info = _plain(parent)
    root.mkdir(exist_ok=False)
    return GateTempOwner(root, _identity(_plain(root)), _identity(parent_info))


def _owner_unchanged(owner):
    if (type(owner) is not GateTempOwner
            or _identity(_plain(owner.root)) != owner.root_identity
            or _identity(_plain(owner.root.parent)) != owner.parent_identity):
        raise ValueError("root_changed")


def _passed_report(root):
    path = root / "pytest-results.xml"
    info = _plain(path)
    if not stat.S_ISREG(info.st_mode) or info.st_size > _REPORT_LIMIT:
        raise ValueError("invalid_report")
    with path.open("rb") as stream:
        raw = stream.read(_REPORT_LIMIT + 1)
    if (len(raw) > _REPORT_LIMIT or b"<!DOCTYPE" in raw or b"\x00" in raw):
        raise ValueError("invalid_report")
    xml = ET.fromstring(raw.decode("utf-8"))
    suites = [xml] if xml.tag == "testsuite" else list(xml.iter("testsuite"))
    if (not suites or not any(int(suite.attrib["tests"]) > 0 for suite in suites)
            or any(int(suite.attrib["tests"]) < 0
                   or int(suite.attrib["failures"]) != 0 or int(suite.attrib["errors"]) != 0
                   for suite in suites)
            or any(node.tag in {"failure", "error"} for node in xml.iter())):
        raise ValueError("invalid_report")
    return hashlib.sha256(raw).hexdigest()


def _scan(owner):
    files, directories, linked_parents = [], {}, set()
    links = 0
    stack = [owner.root]
    while stack:
        directory = stack.pop()
        info = _plain(directory)
        if info.st_dev != owner.root_identity[0]:
            raise ValueError("unsafe_tree")
        directories[directory] = _identity(info)
        for child in directory.iterdir():
            child.relative_to(owner.root)
            info = child.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                links += 1
                current = directory
                while current != owner.root:
                    linked_parents.add(current)
                    current = current.parent
                continue  # Never open, follow, unlink or rmdir the link itself.
            info = _plain(child)
            if info.st_dev != owner.root_identity[0]:
                raise ValueError("unsafe_tree")
            if stat.S_ISDIR(info.st_mode):
                stack.append(child)
            elif directory != owner.root:
                files.append((child, _identity(info), info.st_size, info.st_mtime_ns))
    return files, directories, linked_parents, links


def _parents_unchanged(owner, path, directories):
    _owner_unchanged(owner)
    current = path.parent
    while current != owner.root:
        if _identity(_plain(current)) != directories[current]:
            raise ValueError("unsafe_tree")
        current = current.parent


def prune_successful_temp(owner: GateTempOwner, *, keep: bool = False) -> dict:
    """Remove directory payload only; incomplete cleanup cannot overwrite evidence.

    Call only after every check passes. Failure handling does not call this
    function at all. No force, recursive shell deletion or permission changes.
    """
    result = {"schema": "jarvis.gate_temp_retention.v1", "status": "retained",
              "reason": "keep_temp", "deleted_files": 0, "deleted_bytes": 0}
    try:
        _owner_unchanged(owner)
        receipt = owner.root / "temp-retention.json"
        if receipt.exists() or receipt.is_symlink():
            result.update(reason="existing_receipt", receipt_written=False)
            return result
        if not keep:
            digest = _passed_report(owner.root)
            files, directories, linked_parents, links = _scan(owner)
            for path, identity, size, modified in files:
                _parents_unchanged(owner, path, directories)
                info = _plain(path)
                if (_identity(info), info.st_size, info.st_mtime_ns) != (
                    identity, size, modified,
                ):
                    raise ValueError("unsafe_tree")
                path.unlink()
                result["deleted_files"] += 1
                result["deleted_bytes"] += size
            for path in sorted(directories, key=lambda p: len(p.parts), reverse=True):
                if path == owner.root or path in linked_parents:
                    continue
                _parents_unchanged(owner, path, directories)
                if _identity(_plain(path)) != directories[path]:
                    raise ValueError("unsafe_tree")
                path.rmdir()  # Non-recursive: a newly created entry prevents removal.
            _owner_unchanged(owner)
            if _passed_report(owner.root) != digest:
                raise ValueError("invalid_report")
            result.update(status="pruned", reason="checks_passed", junit_sha256=digest,
                          retained_links=links)
    except (OSError, ValueError, KeyError, ET.ParseError):
        result["reason"] = "unsafe_or_incomplete_workspace"
    try:
        _owner_unchanged(owner)
        with (owner.root / "temp-retention.json").open("x", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=True, sort_keys=True)
            stream.write("\n")
    except (OSError, ValueError):
        # Never replace an existing file or write through a changed owner.
        result["receipt_written"] = False
    else:
        result["receipt_written"] = True
    return result
