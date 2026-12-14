"""
app/knowledge/parsers/text_parser.py
====================================
Parses plain text, Markdown, code, and structured text files.
"""

import ast
import logging
import re
from pathlib import Path

from app.knowledge.parsers.base import BaseDocumentParser, DocumentSection

logger = logging.getLogger("sovereign.knowledge.text_parser")

CODE_LANGUAGES: dict[str, str] = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript-react",
    ".js": "javascript",
    ".jsx": "javascript-react",
    ".sql": "sql",
    ".sh": "shell",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".css": "css",
}


def _extract_code_structure(ext: str, content: str, filename: str) -> tuple[str, dict[str, object]]:
    """Extracts language and structural symbols (imports, classes, functions)."""
    lang = CODE_LANGUAGES.get(ext, "text")
    meta: dict[str, object] = {"extension": ext, "language": lang}
    if ext != ".py":
        return f"Code File: {filename} | Language: {lang} | Lines: {len(content.splitlines())}", meta

    imports: list[str] = []
    classes: list[str] = []
    functions: list[str] = []
    try:
        tree = ast.parse(content)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)
            elif isinstance(node, ast.ClassDef):
                classes.append(node.name)
            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                functions.append(node.name)
    except SyntaxError:
        pass

    meta.update({"imports": sorted(set(imports)), "classes": classes, "functions": functions})
    parts = [f"Code File: {filename} | Language: python | Lines: {len(content.splitlines())}"]
    if imports:
        parts.append("Imports: " + ", ".join(sorted(set(imports))[:20]))
    if classes:
        parts.append("Classes: " + ", ".join(classes[:20]))
    if functions:
        parts.append("Functions: " + ", ".join(functions[:30]))
    return "\n".join(parts), meta


class TextParser(BaseDocumentParser):
    """Parses text, markdown, code, and configuration files into coherent blocks."""

    def extract_sections(self, file_path: Path) -> list[DocumentSection]:
        sections: list[DocumentSection] = []
        try:
            content = file_path.read_text(encoding="utf-8", errors="replace").strip()
        except Exception as e:
            logger.error("Failed to read text file %s: %s", file_path, e)
            return sections

        if not content:
            return sections

        ext = file_path.suffix.lower()
        is_code = ext in CODE_LANGUAGES
        sec_type = "code" if is_code else "paragraph"
        base_meta: dict[str, object] = {"extension": ext}

        if is_code:
            struct_text, code_meta = _extract_code_structure(ext, content, file_path.name)
            base_meta = code_meta
            sections.append(
                DocumentSection(
                    text=struct_text,
                    section_type="code_structure",
                    metadata=code_meta,
                )
            )

        # Split by double newlines or markdown headers
        raw_blocks = re.split(r"\n\s*\n", content)
        for block in raw_blocks:
            clean_block = block.strip()
            if not clean_block:
                continue

            current_type = sec_type
            if not is_code and clean_block.startswith("#") and len(clean_block.splitlines()[0]) < 100:
                current_type = "heading"

            sections.append(
                DocumentSection(
                    text=clean_block,
                    section_type=current_type,
                    metadata=dict(base_meta),
                )
            )

        return sections
