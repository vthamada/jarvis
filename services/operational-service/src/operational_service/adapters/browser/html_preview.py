"""Bounded, offline text preview of an admitted HTML observation.

This is not a render, a DOM, an exact quote, or admission to the Core.
"""

from __future__ import annotations

from html.parser import HTMLParser
from unicodedata import category

from .https_contracts import HttpsObservation

MAX_TITLE_CHARS = 256
MAX_EXCERPTS = 6
MAX_EXCERPT_CHARS = 512
_OMIT = frozenset({
    "script", "style", "template", "noscript", "iframe", "object", "svg", "canvas",
})
_BREAK = frozenset({
    "body", "br", "hr", "main", "article", "section", "div", "p", "h1", "h2",
    "h3", "h4", "h5", "h6", "li", "tr", "blockquote", "pre",
})


def _normalize(text: str) -> str:
    # Entity decoding can introduce controls absent from the original bytes.
    # The digest below binds the original, never this normalized excerpt.
    clean = "".join(" " if category(char) in {"Cc", "Cf"} else char for char in text)
    return " ".join(clean.split())


class _StaticPreview(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ignored: list[str] = []
        self.head = False
        self.title_seen = False
        self.in_title = False
        self.title_parts: list[str] = []
        self.body_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _OMIT:
            self.ignored.append(tag)
        if self.ignored:
            return
        if tag == "head":
            self.head = True
        elif tag == "body":
            self.head = False
            self.in_title = False
        elif tag == "title":
            self.in_title = not self.title_seen
            self.title_seen = True
        elif not self.head and not self.in_title:
            if tag in _BREAK:
                self.body_parts.append("\n")
            elif tag in {"td", "th"}:
                self.body_parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if self.ignored:
            if tag == self.ignored[-1]:
                self.ignored.pop()
            return
        if tag == "head":
            self.head = False
            self.in_title = False
        elif tag == "title":
            self.in_title = False
        elif tag in _BREAK and not self.head:
            self.body_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self.ignored:
            return
        if self.in_title:
            self.title_parts.append(data)
        elif not self.head:
            self.body_parts.append(data.replace("\r", " ").replace("\n", " "))


def project_admitted_html(observation: HttpsObservation) -> dict:
    """Project an observation only after the host validates URL, digest and bytes."""
    if (type(observation) is not HttpsObservation or observation.status != "observed"
            or observation.media_type != "text/html" or type(observation.text) is not str
            or len(observation.text) > 262144):
        raise ValueError("invalid_html_observation")
    parser = _StaticPreview()
    parser.feed(observation.text)
    parser.close()
    title = _normalize("".join(parser.title_parts))
    lines = (_normalize(line) for line in "".join(parser.body_parts).split("\n"))
    excerpts = []
    truncated = len(title) > MAX_TITLE_CHARS
    for line in lines:
        if not line:
            continue
        if len(excerpts) == MAX_EXCERPTS:
            truncated = True
            break
        truncated |= len(line) > MAX_EXCERPT_CHARS
        excerpts.append(line[:MAX_EXCERPT_CHARS].rstrip())
    return {
        "schema_version": "jarvis-https-html-preview-v1", "authority": "none",
        "untrusted_data": True, "exact_quote": False, "truncated": truncated,
        "source_url": observation.source_url, "observed_at": observation.observed_at,
        "source_content_sha256": observation.content_sha256,
        "source_byte_count": observation.byte_count,
        "title": title[:MAX_TITLE_CHARS].rstrip() or None, "excerpts": excerpts,
    }
