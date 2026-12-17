"""Synthetic OOXML packages; exercise ZIP, parsing, stable one-file read and CLI."""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import warnings
import zipfile
from pathlib import Path
from threading import Event

import pytest
from operational_service.adapters import local_docx_reader as docx

_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_CT = "http://schemas.openxmlformats.org/package/2006/content-types"
_MAIN_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
_MANIFEST = (
    f'<Types xmlns="{_CT}"><Override PartName="/word/document.xml"'
    f' ContentType="{_MAIN_TYPE}"/></Types>'
)
_PARA = "<w:p><w:r><w:t>Fonte de teste.</w:t></w:r></w:p>"
_MIXED = (
    '<w:p><w:r><w:t xml:space="preserve">Prioridade </w:t><w:tab/></w:r>'
    '<w:hyperlink r:id="rId1"><w:r><w:t>avaliação</w:t></w:r></w:hyperlink>'
    "<w:r><w:br/><w:t>Continuação &amp; revisão.</w:t></w:r></w:p>"
)


def _body(inner: str) -> str:
    return (f'<w:document xmlns:w="{_W}" xmlns:r="{_R}"><w:body>'
            + inner + "<w:sectPr/></w:body></w:document>")


def _package(path: Path, xml: str, *, manifest: str = _MANIFEST, extra=()) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", manifest)
        archive.writestr("word/document.xml", xml)
        for name, content in extra:
            archive.writestr(name, content)
    raw = buffer.getvalue()
    path.write_bytes(raw)
    return raw


def _run(path, *flags):
    return subprocess.run(
        [sys.executable, "-m", "apps.jarvis_console.local_docx_cli", "--file", str(path), *flags],
        capture_output=True, text=True, check=False, timeout=20,
    )


def test_preview_keeps_original_ordinals_and_literal_provenance(tmp_path, monkeypatch):
    target = tmp_path / "parecer.docx"
    xml = _body(_PARA + "<w:p/>" + _MIXED)
    raw = _package(target, xml, extra=(
        ("word/_rels/document.xml.rels", "External URL, never opened"),
        ("word/header1.xml", "Never opened or extracted"),
    ))
    opened = []
    original = zipfile.ZipFile.open

    def only_allowed(archive, part, *args, **kwargs):
        name = part.filename if isinstance(part, zipfile.ZipInfo) else part
        assert name in {"[Content_Types].xml", "word/document.xml"}
        opened.append(name)
        return original(archive, part, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, "open", only_allowed)
    listing = docx.preview_local_docx(target, authorized=True)
    assert listing.document_sha256 == hashlib.sha256(raw).hexdigest()
    assert listing.document_xml_sha256 == hashlib.sha256(xml.encode("utf-8")).hexdigest()
    assert [item.number for item in listing.paragraphs] == [1, 3]
    assert all(not item.text for item in listing.paragraphs)
    quote = docx.preview_local_docx(
        target, authorized=True, paragraph=3, expected_document_sha256=listing.document_sha256,
    )
    literal = "Prioridade \tavaliação\nContinuação & revisão."
    assert len(quote.paragraphs) == 1 and quote.paragraphs[0].text == literal
    assert quote.paragraphs[0].text_sha256 == hashlib.sha256(literal.encode("utf-8")).hexdigest()
    assert opened == ["[Content_Types].xml", "word/document.xml"] * 2
    assert set(tmp_path.iterdir()) == {target}


def test_no_file_read_without_consent_or_for_incomplete_or_cancelled_selection(
    tmp_path, monkeypatch,
):
    def forbidden(*_args, **_kwargs):
        pytest.fail("refusal must occur before document file read")

    monkeypatch.setattr(docx, "_read_one", forbidden)
    target = tmp_path / "parecer.docx"
    cancellation = Event()
    cancellation.set()
    cases = (
        ({"authorized": False}, "docx_preview_not_authorized"),
        ({"authorized": True, "paragraph": 1}, "docx_preview_arguments_refused"),
        ({"authorized": True, "cancellation": cancellation}, "docx_cancelled"),
    )
    for options, error in cases:
        with pytest.raises(docx.DocxPreviewError, match=f"^{error}$"):
            docx.preview_local_docx(target, **options)


@pytest.mark.parametrize(
    ("body", "code"),
    (
        ("<!DOCTYPE test>" + _body(_PARA), "docx_dtd_forbidden"),
        (_body("<w:tbl/>" + _PARA), "docx_unsupported_body"),
        (_body("<w:altChunk r:id='r1'/>" + _PARA), "docx_unsupported_body"),
        (_body("<w:p><w:ins><w:r><w:t>Inserted</w:t></w:r></w:ins></w:p>"),
         "docx_unsupported_body"),
        (_body("<w:p><w:r><w:rPr><w:vanish/></w:rPr><w:t>Hidden</w:t></w:r></w:p>"),
         "docx_unsupported_body"),
        (_body("<w:p/>"), "docx_no_supported_text"),
    ),
)
def test_ambiguous_content_is_refused_not_silently_published(tmp_path, body, code):
    target = tmp_path / "ambiguous.docx"
    _package(target, body)
    with pytest.raises(docx.DocxPreviewError, match=f"^{code}$") as caught:
        docx.preview_local_docx(target, authorized=True)
    assert caught.value.__context__ is None


def test_compressed_part_byte_budget_and_duplicate_member_are_refused(tmp_path):
    target = tmp_path / "bound.docx"
    massive = "<w:p><w:r><w:t>" + "x" * docx.MAX_BODY_XML_BYTES + "</w:t></w:r></w:p>"
    _package(target, _body(massive))
    assert target.stat().st_size < docx.MAX_DOCX_BYTES
    with pytest.raises(docx.DocxPreviewError, match="^docx_member_refused$"):
        docx.preview_local_docx(target, authorized=True)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        _package(target, _body(_PARA), extra=(("word/document.xml", _body(_PARA)),))
    with pytest.raises(docx.DocxPreviewError, match="^docx_archive_refused$"):
        docx.preview_local_docx(target, authorized=True)


def test_hardlink_is_not_admitted(tmp_path):
    target = tmp_path / "safe.docx"
    _package(target, _body(_PARA))
    alias = tmp_path / "alias.docx"
    try:
        os.link(target, alias)
    except OSError:
        pytest.skip("hard-link fixture unavailable")
    with pytest.raises(docx.DocxPreviewError, match="^docx_preview_refused$"):
        docx.preview_local_docx(alias, authorized=True)


def test_replaced_document_cannot_reuse_paragraph_confirmation(tmp_path):
    target = tmp_path / "replacement.docx"
    before = _package(target, _body(_PARA))
    _package(target, _body(_MIXED))
    with pytest.raises(docx.DocxPreviewError, match="^docx_hash_changed$"):
        docx.preview_local_docx(
            target, authorized=True, paragraph=1,
            expected_document_sha256=hashlib.sha256(before).hexdigest(),
        )


def test_cli_round_trip_defaults_to_metadata_and_never_prints_path(tmp_path):
    target = tmp_path / "private-filename.docx"
    _package(target, _body(_PARA))
    denied = _run(target)
    assert denied.returncode == 2 and "docx_preview_not_authorized" in denied.stdout
    metadata = _run(target, "--authorized")
    assert metadata.returncode == 0
    assert "Fonte de teste." not in metadata.stdout and target.name not in metadata.stdout
    listing = json.loads(metadata.stdout)
    quote = _run(target, "--authorized", "--paragraph", "1",
                 "--expected-document-sha256", listing["document_sha256"])
    assert quote.returncode == 0 and target.name not in quote.stdout
    result = json.loads(quote.stdout)
    assert result["paragraphs"][0]["text"] == "Fonte de teste."
    assert result["authority"] == "none" and result["origin_status"] == "declared_unverified"


def test_cli_withholds_only_requested_paragraph_when_sensitive_pattern_detected(tmp_path):
    target = tmp_path / "private-fixture.docx"
    text = "api_key=DEMONSTRATION_VALUE_NOT_REAL"
    raw = _package(target, _body(_PARA + f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"))
    result = _run(target, "--authorized", "--paragraph", "2",
                  "--expected-document-sha256", hashlib.sha256(raw).hexdigest())
    assert result.returncode == 0
    parsed = json.loads(result.stdout)
    assert parsed["content_withheld"] is True and parsed["content_included"] is False
    assert "text" not in parsed["paragraphs"][0] and "DEMONSTRATION_VALUE" not in result.stdout


def test_body_paragraph_limit_is_not_truncated(tmp_path):
    target = tmp_path / "many-paragraphs.docx"
    _package(target, _body(_PARA + "<w:p/>" * docx.MAX_PARAGRAPHS))
    with pytest.raises(docx.DocxPreviewError, match="^docx_paragraph_budget_exceeded$"):
        docx.preview_local_docx(target, authorized=True)
