"""Explicit local DOCX preview; never a tool grant, URL fetch or memory import."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from apps.jarvis_console.bootstrap import ROOT, ensure_src_paths
from apps.jarvis_console.review_input import _requires_redaction
from apps.jarvis_console.runtime import ConsoleRuntime

ensure_src_paths()

from operational_service.adapters.local_docx_reader import (  # noqa: E402
    DocxPreviewError,
    preview_local_docx,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorized", action="store_true",
                        help="Confirm local read of the selected file only.")
    parser.add_argument("--file", type=Path, required=True, help="Absolute local .docx path.")
    parser.add_argument("--paragraph", type=int, help="Select one original body paragraph number.")
    parser.add_argument("--expected-document-sha256",
                        help="Required for a paragraph; copy from a metadata-only preview.")
    args = parser.parse_args(argv)
    try:
        preview = preview_local_docx(
            args.file, authorized=args.authorized, paragraph=args.paragraph,
            expected_document_sha256=args.expected_document_sha256,
        )
    except DocxPreviewError as error:
        print(json.dumps({"schema": "jarvis-local-docx-preview-v1", "status": "refused",
                          "error_code": str(error)}, separators=(",", ":")))
        return 2

    result = {
        "schema": "jarvis-local-docx-preview-v1",
        "status": "previewed",
        "authority": "none",
        "origin_status": "declared_unverified",
        "document_sha256": preview.document_sha256,
        "document_xml_sha256": preview.document_xml_sha256,
        "paragraphs": [{
            "number": item.number, "text_sha256": item.text_sha256, "utf8_bytes": item.utf8_bytes,
        } for item in preview.paragraphs],
        "content_included": False,
        "content_withheld": False,
    }
    if preview.selected_paragraph is not None:
        selected = preview.paragraphs[0].text
        redactor = ConsoleRuntime(
            output_format="json", sensitive_paths=(str(ROOT), str(Path.home())),
        )
        withheld = _requires_redaction(selected, redactor)
        result["content_withheld"] = withheld
        if not withheld:
            result["paragraphs"][0]["text"] = selected
            result["content_included"] = True
    print(json.dumps(result, ensure_ascii=True, separators=(",", ":"), allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
