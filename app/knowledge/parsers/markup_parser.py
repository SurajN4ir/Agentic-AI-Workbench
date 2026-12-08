"""
app/knowledge/parsers/markup_parser.py
======================================
Secure, non-executing parsers for HTML (.html, .htm) and SVG (.svg) files.
Strips <script>, <style>, <iframe>, <object>, <embed>, external entity declarations,
and inline event handlers (on*) before extracting readable text, labels, and structure.
"""

import logging
import re
from html.parser import HTMLParser
from pathlib import Path

from app.knowledge.parsers.base import BaseDocumentParser, DocumentSection

logger = logging.getLogger("sovereign.knowledge.markup_parser")

_SKIP_TAGS = {"script", "style", "noscript", "iframe", "object", "embed"}
_BLOCK_TAGS = {"p", "div", "section", "article", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "title"}


class _SafeHTMLTextExtractor(HTMLParser):
    """Extracts sanitized text blocks from HTML without executing scripts."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._current_tag: str = ""
        self._buf: list[str] = []
        self.title: str = ""
        self.blocks: list[tuple[str, str]] = []  # (section_type, text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in _SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        if t in _BLOCK_TAGS:
            self._flush()
            self._current_tag = t

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in _SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if self._skip_depth > 0:
            return
        if t in _BLOCK_TAGS:
            self._flush()
            self._current_tag = ""

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        cleaned = " ".join(data.split())
        if cleaned:
            self._buf.append(cleaned)

    def _flush(self) -> None:
        text = " ".join(self._buf).strip()
        self._buf.clear()
        if not text:
            return
        if self._current_tag == "title":
            self.title = text
            self.blocks.append(("heading", f"Title: {text}"))
        elif self._current_tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self.blocks.append(("heading", text))
        else:
            self.blocks.append(("paragraph", text))

    def finalize(self) -> list[tuple[str, str]]:
        self._flush()
        return self.blocks


class MarkupParser(BaseDocumentParser):
    """Securely parses HTML and SVG documents into searchable sections."""

    def extract_sections(self, file_path: Path) -> list[DocumentSection]:
        ext = file_path.suffix.lower()
        try:
            raw = file_path.read_text(encoding="utf-8", errors="replace")
        except Exception as exc:
            logger.error("Failed to read markup file %s: %s", file_path, exc)
            return []

        if not raw.strip():
            return []

        if ext == ".svg":
            return self._parse_svg(file_path, raw)
        return self._parse_html(file_path, raw)

    def _parse_html(self, file_path: Path, raw: str) -> list[DocumentSection]:
        extractor = _SafeHTMLTextExtractor()
        extractor.feed(raw)
        extractor.close()
        blocks = extractor.finalize()

        sections: list[DocumentSection] = []
        for sec_type, text in blocks:
            sections.append(
                DocumentSection(
                    text=text,
                    section_type=sec_type,
                    metadata={"extension": file_path.suffix.lower(), "title": extractor.title, "sanitized": True},
                )
            )
        return sections

    def _parse_svg(self, file_path: Path, raw: str) -> list[DocumentSection]:
        # Reject DOCTYPE / ENTITY declarations and parse with HTMLParser (never expands XML entities)
        if re.search(r"<!(?:DOCTYPE|ENTITY)\b", raw, flags=re.IGNORECASE):
            logger.warning("Stripping DOCTYPE/ENTITY declarations from SVG '%s' for safety", file_path.name)
            raw = re.sub(r"<!(?:DOCTYPE|ENTITY)[^>]*>", "", raw, flags=re.IGNORECASE)

        labels: list[str] = []
        element_counts: dict[str, int] = {}
        title_text = ""
        desc_text = ""

        class _SafeSVGParser(HTMLParser):
            def __init__(self) -> None:
                super().__init__(convert_charrefs=True)
                self._skip_depth = 0
                self._tag_stack: list[str] = []

            def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
                t = tag.split(":")[-1].lower()
                if t in _SKIP_TAGS:
                    self._skip_depth += 1
                    return
                if self._skip_depth > 0:
                    return
                element_counts[t] = element_counts.get(t, 0) + 1
                self._tag_stack.append(t)

            def handle_endtag(self, tag: str) -> None:
                t = tag.split(":")[-1].lower()
                if t in _SKIP_TAGS and self._skip_depth > 0:
                    self._skip_depth -= 1
                    return
                if self._tag_stack and self._tag_stack[-1] == t:
                    self._tag_stack.pop()

            def handle_data(self, data: str) -> None:
                nonlocal title_text, desc_text
                if self._skip_depth > 0 or not self._tag_stack:
                    return
                txt = " ".join(data.split())
                if not txt:
                    return
                cur = self._tag_stack[-1]
                if cur == "title" and not title_text:
                    title_text = txt
                elif cur == "desc" and not desc_text:
                    desc_text = txt
                elif cur in {"text", "tspan"}:
                    labels.append(txt)

        svg_parser = _SafeSVGParser()
        svg_parser.feed(raw)
        svg_parser.close()

        summary_parts = [f"SVG Diagram: {file_path.name}"]
        if title_text:
            summary_parts.append(f"Title: {title_text}")
        if desc_text:
            summary_parts.append(f"Description: {desc_text}")
        if labels:
            summary_parts.append("Labels: " + "; ".join(labels))
        if element_counts:
            counts_str = ", ".join(f"{k}={v}" for k, v in sorted(element_counts.items()) if k not in {"svg", "g"})
            if counts_str:
                summary_parts.append(f"Elements: {counts_str}")

        return [
            DocumentSection(
                text="\n".join(summary_parts),
                section_type="diagram_svg",
                metadata={
                    "extension": ".svg",
                    "title": title_text,
                    "labels": labels,
                    "element_counts": element_counts,
                    "sanitized": True,
                },
            )
        ]
