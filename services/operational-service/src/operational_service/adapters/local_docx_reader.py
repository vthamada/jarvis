"""Bounded preview of an operator-selected DOCX; evidence only, no Core effects."""

from __future__ import annotations

import ctypes
import hashlib
import io
import os
import re
import time
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event

from operational_service.adapters.local_report_reader import (
    LocalReportReader,
    LocalReportReadError,
    _directory_identities,
    _ReportReadBackend,
)
from operational_service.adapters.local_text_file import _NodeObservation

MAX_DOCX_BYTES = 2 * 1024 * 1024
MAX_BODY_XML_BYTES = 256 * 1024
MAX_MANIFEST_BYTES = 16 * 1024
MAX_MEMBERS = 128
MAX_PARAGRAPHS = 512
MAX_PARAGRAPH_BYTES = 8192
_MAX_XML_NODES = 12_000
_MAX_XML_DEPTH = 64
_TIMEOUT_SECONDS = 5.0
_MAIN = "word/document.xml"
_MANIFEST = "[Content_Types].xml"
_CT = "{http://schemas.openxmlformats.org/package/2006/content-types}"
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_DOCX_MAIN_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
_OFFLINE_WINDOWS_ATTRIBUTES = 0x00001000 | 0x00040000 | 0x00400000
_SHA = re.compile(r"[0-9a-f]{64}\Z")
_INLINE_MARKS = frozenset(_W + name for name in (
    "bookmarkStart", "bookmarkEnd", "proofErr", "commentRangeStart", "commentRangeEnd",
))
_REVIEW_OR_VISIBILITY = frozenset(_W + name for name in (
    "ins", "del", "moveFrom", "moveTo", "pPrChange", "rPrChange", "sectPrChange",
    "vanish", "webHidden", "specVanish",
))


class DocxPreviewError(ValueError):
    """Content-free refusal with no document quotes or filesystem paths."""


@dataclass(frozen=True, slots=True)
class DocxParagraph:
    number: int
    text_sha256: str
    utf8_bytes: int
    text: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class DocxPreview:
    document_sha256: str
    document_xml_sha256: str
    paragraphs: tuple[DocxParagraph, ...] = field(repr=False)
    selected_paragraph: int | None = None


class _BoundedTree(ET.TreeBuilder):
    def __init__(self):
        super().__init__()
        self.depth = 0
        self.nodes = 0

    def doctype(self, *_args):
        raise DocxPreviewError("docx_dtd_forbidden")

    def start(self, tag, attrs):
        self.depth += 1
        self.nodes += 1
        if self.depth > _MAX_XML_DEPTH or self.nodes > _MAX_XML_NODES:
            raise DocxPreviewError("docx_xml_budget_exceeded")
        return super().start(tag, attrs)

    def end(self, tag):
        self.depth -= 1
        return super().end(tag)


def _xml(raw: bytes) -> ET.Element:
    return ET.fromstring(raw.decode("utf-8-sig", errors="strict"),
                         parser=ET.XMLParser(target=_BoundedTree()))


def _checked_member(archive: zipfile.ZipFile, name: str, limit: int) -> bytes:
    info = archive.getinfo(name)
    if (not 1 <= info.file_size <= limit or info.compress_size > MAX_DOCX_BYTES
            or info.flag_bits & 1 or info.compress_type not in
            {zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED}):
        raise DocxPreviewError("docx_member_refused")
    with archive.open(info, "r") as part:
        raw = part.read(limit + 1)
    if len(raw) != info.file_size or len(raw) > limit:
        raise DocxPreviewError("docx_member_refused")
    return raw


def _run_text(run: ET.Element) -> str:
    fragments = []
    for child in run:
        if child.tag == _W + "rPr":
            continue
        if child.tag == _W + "t" and not len(child):
            fragments.append(child.text or "")
        elif child.tag == _W + "tab" and not len(child):
            fragments.append("\t")
        elif child.tag in {_W + "br", _W + "cr"} and not len(child):
            fragments.append("\n")
        elif child.tag == _W + "lastRenderedPageBreak" and not len(child):
            continue
        else:
            raise DocxPreviewError("docx_unsupported_body")
    return "".join(fragments)


def _paragraph_text(paragraph: ET.Element) -> str:
    fragments = []
    for child in paragraph:
        if child.tag == _W + "pPr" or child.tag in _INLINE_MARKS:
            continue
        if child.tag == _W + "r":
            fragments.append(_run_text(child))
        elif child.tag == _W + "hyperlink":
            # Displayed text only. No relationship lookup, URL or target content.
            for item in child:
                if item.tag == _W + "r":
                    fragments.append(_run_text(item))
                elif item.tag not in _INLINE_MARKS:
                    raise DocxPreviewError("docx_unsupported_body")
        else:
            raise DocxPreviewError("docx_unsupported_body")
    return "".join(fragments)


def _extract(raw: bytes) -> tuple[str, tuple[DocxParagraph, ...]]:
    with zipfile.ZipFile(io.BytesIO(raw), "r") as archive:
        entries = archive.infolist()
        names = {entry.filename for entry in entries}
        if (len(entries) > MAX_MEMBERS or len(names) != len(entries)
                or any(name.casefold() == "word/vbaproject.bin" for name in names)):
            raise DocxPreviewError("docx_archive_refused")
        manifest = _xml(_checked_member(archive, _MANIFEST, MAX_MANIFEST_BYTES))
        main_types = [item.get("ContentType") for item in manifest
                      if item.tag == _CT + "Override" and item.get("PartName") == "/" + _MAIN]
        if manifest.tag != _CT + "Types" or main_types != [_DOCX_MAIN_TYPE]:
            raise DocxPreviewError("docx_format_refused")
        xml_bytes = _checked_member(archive, _MAIN, MAX_BODY_XML_BYTES)
    document = _xml(xml_bytes)
    bodies = document.findall(_W + "body")
    if document.tag != _W + "document" or len(bodies) != 1:
        raise DocxPreviewError("docx_format_refused")
    body = bodies[0]
    if any(child.tag in _REVIEW_OR_VISIBILITY for child in body.iter()):
        raise DocxPreviewError("docx_unsupported_body")
    result = []
    paragraph_number = 0
    for index, child in enumerate(body):
        if child.tag == _W + "sectPr" and index == len(body) - 1:
            continue
        if child.tag != _W + "p":
            raise DocxPreviewError("docx_unsupported_body")
        paragraph_number += 1
        if paragraph_number > MAX_PARAGRAPHS:
            raise DocxPreviewError("docx_paragraph_budget_exceeded")
        text = _paragraph_text(child)
        if not text.strip():
            continue  # Retain original body paragraph ordinal even when blank.
        encoded = text.encode("utf-8", errors="strict")
        if (len(encoded) > MAX_PARAGRAPH_BYTES or any(
            unicodedata.category(char) in {"Cc", "Cf", "Cs"}
            and char not in "\r\n\t" for char in text
        )):
            raise DocxPreviewError("docx_paragraph_refused")
        result.append(DocxParagraph(
            paragraph_number, hashlib.sha256(encoded).hexdigest(), len(encoded), text,
        ))
    if not result:
        raise DocxPreviewError("docx_no_supported_text")
    return hashlib.sha256(xml_bytes).hexdigest(), tuple(result)


def _read_one(path: Path, check) -> bytes:
    backend = _ReportReadBackend(MAX_DOCX_BYTES)
    root, parent_segments = Path(path.anchor), tuple(path.parts[1:-1])
    if os.name == "nt":
        # A drive letter can be a mapped network or removable drive, not a local file.
        get_type = ctypes.WinDLL("kernel32", use_last_error=True).GetDriveTypeW
        get_type.argtypes = (ctypes.c_wchar_p,)
        get_type.restype = ctypes.c_uint
        if get_type(str(root)) != 3:  # DRIVE_FIXED
            raise DocxPreviewError("docx_path_refused")
    before_dirs = _directory_identities(backend._observe_directories(root, parent_segments))
    initial = backend._lstat(path, "docx_unavailable")
    backend._require_regular_single_link_target(initial)
    if (int(getattr(initial, "st_file_attributes", 0)) & _OFFLINE_WINDOWS_ATTRIBUTES
            or not 1 <= initial.st_size <= MAX_DOCX_BYTES):
        raise DocxPreviewError("docx_file_refused")
    check()
    raw, read_state = backend._read_stable_text(
        path, initial, root=root, parent_segments=parent_segments, target_name=path.name,
    )
    check()
    final = backend._lstat(path, "docx_unavailable")
    backend._require_regular_single_link_target(final)
    if (read_state != _NodeObservation.from_stat("target", initial)
            or read_state != _NodeObservation.from_stat("target", final)
            or len(raw) != initial.st_size
            or before_dirs != _directory_identities(
                backend._observe_directories(root, parent_segments),
            )):
        raise DocxPreviewError("docx_changed")
    return raw


def preview_local_docx(
    path: Path, *, authorized: bool, paragraph: int | None = None,
    expected_document_sha256: str | None = None, cancellation: Event | None = None,
) -> DocxPreview:
    """Parse one authorized path, optionally returning one hash-bound paragraph."""
    if authorized is not True:
        raise DocxPreviewError("docx_preview_not_authorized")
    if (not isinstance(path, Path) or not path.is_absolute() or path.suffix.lower() != ".docx"
            or any(":" in segment for segment in path.parts[1:])
            or (paragraph is None) != (expected_document_sha256 is None)
            or paragraph is not None and (type(paragraph) is not int
                                          or not 1 <= paragraph <= MAX_PARAGRAPHS)
            or expected_document_sha256 is not None and (
                type(expected_document_sha256) is not str
                or not _SHA.fullmatch(expected_document_sha256)
            )):
        raise DocxPreviewError("docx_preview_arguments_refused")

    deadline = time.monotonic() + _TIMEOUT_SECONDS

    def check():
        try:
            LocalReportReader._check_control(cancellation, deadline)
        except LocalReportReadError as error:
            raise DocxPreviewError("docx_" + error.code) from None

    try:
        _ReportReadBackend._validate_configured_root_lexically(str(path))
        check()
        raw = _read_one(path, check)
        document_sha = hashlib.sha256(raw).hexdigest()
        if expected_document_sha256 is not None and expected_document_sha256 != document_sha:
            raise DocxPreviewError("docx_hash_changed")
        xml_sha, paragraphs = _extract(raw)
        check()
        if paragraph is not None:
            paragraphs = tuple(item for item in paragraphs if item.number == paragraph)
            if not paragraphs:
                raise DocxPreviewError("docx_paragraph_unavailable")
        else:
            paragraphs = tuple(DocxParagraph(item.number, item.text_sha256, item.utf8_bytes, "")
                               for item in paragraphs)
        return DocxPreview(document_sha, xml_sha, paragraphs, paragraph)
    except DocxPreviewError as error:
        code = str(error)
    except (ET.ParseError, zipfile.BadZipFile, UnicodeError, KeyError, ValueError,
            OSError, RuntimeError, zlib.error):
        code = "docx_preview_refused"
    raise DocxPreviewError(code) from None
