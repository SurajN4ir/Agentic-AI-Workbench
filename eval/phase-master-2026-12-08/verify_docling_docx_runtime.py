from __future__ import annotations

import json
import sys
from pathlib import Path

from app.knowledge.parsers.docling_parser import DoclingParser

root = Path("eval/phase-master-2026-12-08")
fixture = root / "synthetic_docling_inspection.docx"
if not fixture.exists():
    from docx import Document

    doc = Document()
    doc.add_heading("Synthetic Turbine Inspection", 0)
    doc.add_paragraph("Asset: ST-04. Bearing vibration: 2.4 mm/s. Status: acceptable.")
    table = doc.add_table(rows=1, cols=3)
    for cell, value in zip(table.rows[0].cells, ["Component", "Reading", "Limit"], strict=True):
        cell.text = value
    for values in [("Exhaust pressure", "0.08 bar", "0.10 bar"), ("Oil temperature", "72 C", "90 C")]:
        cells = table.add_row().cells
        for cell, value in zip(cells, values, strict=True):
            cell.text = value
    doc.save(fixture)
sections = DoclingParser().extract_sections(fixture)
assert any(s.section_type == "heading" and "Synthetic Turbine Inspection" in s.text for s in sections)
assert any(s.section_type == "table" and "Exhaust pressure" in s.text and "0.08 bar" in s.text for s in sections)
result = {
    "fixture": str(fixture),
    "sections": [{"type": s.section_type, "text": s.text, "metadata": s.metadata} for s in sections],
    "heading_verified": True,
    "paragraph_verified": any("ST-04" in s.text for s in sections),
    "table_values_verified": True,
}
(root / "docling-docx-runtime-result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
sys.stdout.write(json.dumps(result, indent=2) + "\n")
