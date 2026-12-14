"""
tests/test_artifacts/test_generator.py
======================================
Unit tests for ArtifactGenerator (Word .docx, Excel .xlsx, and Markdown).
"""

import uuid

import docx
import openpyxl
import pypdfium2
import pytest
from app.artifacts.generator import ArtifactGenerator
from app.artifacts.models import ReportSpec, SheetSpec, SpreadsheetSpec, TableBlock, TextBlock
from pptx import Presentation


@pytest.fixture
def session_id() -> str:
    return f"test_art_{uuid.uuid4().hex[:12]}"


def test_generate_docx_report(session_id: str):
    """Verifies Word .docx creation with headings, text, bullets, and tables."""
    spec = ReportSpec(
        title="Distillation Column Inspection Report",
        subtitle="Unit 4 Crude Distillation - Quarterly Integrity Audit",
        author="Sovereign AI Inspector",
        sections=[
            TextBlock(
                heading="Executive Summary",
                body="Visual and ultrasonic inspection completed successfully.\n- Tray 14 shows minor scaling.\n- Reflux pump bearing vibration within limits.",
            ),
            TableBlock(
                caption="Operational Pressure & Temperature Readings",
                headers=["Tray No.", "Temp (C)", "Pressure (kPa)", "Status"],
                rows=[
                    ["1", "345.2", "140.5", "Normal"],
                    ["14", "280.1", "125.0", "Inspect"],
                    ["28", "165.4", "102.3", "Normal"],
                ],
            ),
        ],
        filename="column_inspection.docx",
    )

    out_path = ArtifactGenerator.generate_docx(spec, session_id)
    assert out_path.exists()
    assert out_path.is_file()
    assert out_path.stat().st_size > 0
    assert out_path.suffix == ".docx"

    # Verify document readable by python-docx
    doc = docx.Document(str(out_path))
    assert len(doc.paragraphs) > 0
    assert any("Distillation Column Inspection Report" in p.text for p in doc.paragraphs)
    assert len(doc.tables) == 1
    table = doc.tables[0]
    assert len(table.rows) == 4  # Header + 3 data rows
    assert table.rows[0].cells[0].text == "Tray No."
    assert table.rows[2].cells[3].text == "Inspect"


def test_generate_xlsx_workbook(session_id: str):
    """Verifies Excel .xlsx workbook creation with styled headers and auto column widths."""
    spec = SpreadsheetSpec(
        sheets=[
            SheetSpec(
                name="Reactor Readings",
                headers=["Timestamp", "Reactor ID", "Pressure (bar)", "Temp (C)", "Flow Rate (L/min)"],
                rows=[
                    ["2026-10-18T00:00:00Z", "R-101", 12.4, 215.3, 450.0],
                    ["2026-10-18T01:00:00Z", "R-101", 12.6, 216.1, 448.5],
                    ["2026-10-18T02:00:00Z", "R-101", 12.5, 215.8, 451.2],
                ],
            ),
            SheetSpec(
                name="Safety Thresholds",
                headers=["Parameter", "Warning Level", "Trip Limit"],
                rows=[
                    ["Max Temperature", 230.0, 250.0],
                    ["Max Pressure", 15.0, 18.0],
                ],
            ),
        ],
        filename="reactor_telemetry.xlsx",
    )

    out_path = ArtifactGenerator.generate_xlsx(spec, session_id)
    assert out_path.exists()
    assert out_path.is_file()
    assert out_path.stat().st_size > 0
    assert out_path.suffix == ".xlsx"

    # Verify readable by openpyxl
    wb = openpyxl.load_workbook(str(out_path))
    assert len(wb.sheetnames) == 2
    assert "Reactor Readings" in wb.sheetnames
    assert "Safety Thresholds" in wb.sheetnames

    ws = wb["Reactor Readings"]
    assert ws.cell(row=1, column=1).value == "Timestamp"
    assert ws.cell(row=2, column=2).value == "R-101"
    assert float(ws.cell(row=2, column=3).value) == 12.4


def test_generate_markdown_report(session_id: str):
    """Verifies GitHub-flavored markdown report generation."""
    spec = ReportSpec(
        title="Refinery Operations Log",
        subtitle="Shift Handover Summary",
        sections=[
            TextBlock(heading="Shift Highlights", body="All process units steady state."),
            TableBlock(
                headers=["Unit", "Status"],
                rows=[["CDU-1", "Online"], ["VDU-2", "Online"]],
            ),
        ],
        filename="handover.md",
    )

    out_path = ArtifactGenerator.generate_markdown(spec, session_id)
    assert out_path.exists()
    assert out_path.is_file()

    content = out_path.read_text(encoding="utf-8")
    assert "# Refinery Operations Log" in content
    assert "## Shift Highlights" in content
    assert "| CDU-1 | Online |" in content


def test_generate_pptx_and_pdf_from_report_content(tmp_path, monkeypatch):
    import app.artifacts.generator as generator

    real_validate = generator.validate_workspace_path
    monkeypatch.setattr(
        generator,
        "validate_workspace_path",
        lambda path, session_id, create_parents=True: real_validate(
            path, session_id, create_parents=create_parents, base_override=tmp_path
        ),
    )
    spec = ReportSpec(
        title="Synthetic Pump Verification",
        subtitle="Controlled demo output",
        author="Acceptance Test",
        sections=[
            TextBlock(heading="Finding", body="Asset NS-P101 maximum discharge pressure is 145.2 PSI [Source: synthetic-dossier.docx]."),
            TableBlock(headers=["Asset", "Maximum Pressure"], rows=[["NS-P101", "145.2 PSI"]]),
        ],
        filename="pump-verification",
    )
    pptx_path = ArtifactGenerator.generate_pptx(spec, "format-test")
    deck = Presentation(str(pptx_path))
    assert pptx_path.suffix == ".pptx"
    assert len(deck.slides) == 3
    slide_text = "\n".join(shape.text for slide in deck.slides for shape in slide.shapes if shape.has_text_frame)
    assert "Synthetic Pump Verification" in slide_text
    assert "145.2 PSI" in slide_text
    assert "synthetic-dossier.docx" in slide_text
    table = next(shape.table for slide in deck.slides for shape in slide.shapes if shape.has_table)
    assert table.cell(1, 0).text == "NS-P101"

    pdf_path = ArtifactGenerator.generate_pdf(spec, "format-test")
    pdf = pypdfium2.PdfDocument(str(pdf_path))
    assert pdf_path.suffix == ".pdf"
    assert len(pdf) >= 1
    text = "\n".join(pdf[index].get_textpage().get_text_range() for index in range(len(pdf)))
    assert "Synthetic Pump Verification" in text
    assert "145.2 PSI" in text
    assert "synthetic-dossier.docx" in text
