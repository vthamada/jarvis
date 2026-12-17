"""Host-selected TXT and bounded CSV views for the existing read_local_report tool."""

from __future__ import annotations

import csv
import ctypes
import hashlib
import io
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from operational_service.adapters.local_report_reader import (
    LocalReportReader,
    LocalReportReadError,
    _ReportReadBackend,
)

_NAME = re.compile(r"[a-zA-Z][a-zA-Z0-9_]{0,47}")


@dataclass(frozen=True, slots=True)
class CsvReport:
    """A host grants access to one file but selects only these columns for the model."""

    path: Path = field(repr=False)
    columns: tuple[str, ...] = field(repr=False)


def _columns(names, limit):
    return (type(names) is tuple and 1 <= len(names) <= limit
            and all(type(name) is str and _NAME.fullmatch(name) for name in names)
            and len({name.casefold() for name in names}) == len(names))


def _project(text, columns):
    # Keep rows whole and in source order. Never fall back to raw text on parse failure.
    rows = csv.reader(io.StringIO(text, newline=""), strict=True)
    header = tuple(next(rows, []))
    if not _columns(header, 16) or not set(columns).issubset(header):
        raise LocalReportReadError("report_rejected")
    selected = [header.index(column) for column in columns]
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(columns)
    count = 0
    for count, row in enumerate(rows, start=1):
        if (count > 64 or len(row) != len(header)
                or any(len(cell) > 256 or not cell.isprintable() or '"' in cell for cell in row)
                or not any(row[index].strip() for index in selected)):
            raise LocalReportReadError("report_rejected")
        writer.writerow(row[index] for index in selected)
    if count == 0:
        raise LocalReportReadError("report_rejected")
    return output.getvalue().removesuffix("\n")


class _LocalBackend(_ReportReadBackend):
    """Use the same pinned handles, rejecting mapped drives and cloud placeholders."""

    @staticmethod
    def _lstat(path, error):
        if os.name == "nt" and path == path.parent:
            drive_type = ctypes.WinDLL("kernel32", use_last_error=True).GetDriveTypeW
            drive_type.argtypes = (ctypes.c_wchar_p,)
            drive_type.restype = ctypes.c_uint
            if drive_type(str(path)) != 3:  # DRIVE_FIXED
                raise LocalReportReadError("report_rejected")
        state = _ReportReadBackend._lstat(path, error)
        # FILE_ATTRIBUTE_OFFLINE, RECALL_ON_OPEN and RECALL_ON_DATA_ACCESS.
        if int(getattr(state, "st_file_attributes", 0)) & (0x1000 | 0x40000 | 0x400000):
            raise LocalReportReadError("report_rejected")
        return state


class ProjectedReportReader(LocalReportReader):
    """Opt-in closed catalog. No model-selected paths, columns, parsers or effects."""

    def __init__(self, resources: Mapping[str, Path | CsvReport], *, max_bytes: int = 8192):
        if not isinstance(resources, Mapping) or not 1 <= len(resources) <= 3:
            raise LocalReportReadError("invalid_configuration")
        paths = {}
        projections = {}
        for key, source in resources.items():
            if type(source) is CsvReport:
                if (not isinstance(source.path, Path) or source.path.suffix.lower() != ".csv"
                        or not _columns(source.columns, 8)):
                    raise LocalReportReadError("invalid_configuration")
                paths[key] = source.path
                projections[key] = source.columns
            elif isinstance(source, Path) and source.suffix.lower() == ".txt":
                paths[key] = source
            else:
                raise LocalReportReadError("invalid_configuration")
        super().__init__(paths, max_bytes=max_bytes)
        self._backend = _LocalBackend(max_bytes)
        self._projections = MappingProxyType(projections)
        self._configuration_fingerprint = hashlib.sha256(json.dumps(
            ["projected-report-v1", self.configuration_fingerprint, projections], sort_keys=True,
        ).encode("ascii")).hexdigest()

    def _read(self, resource_id, cancellation, deadline_monotonic):
        text = super()._read(resource_id, cancellation, deadline_monotonic)
        if resource_id in self._projections:
            text = _project(text, self._projections[resource_id])
            if len(text.encode("utf-8")) > self._max_bytes:
                raise LocalReportReadError("report_too_large")
        self._check_control(cancellation, deadline_monotonic)
        return text
