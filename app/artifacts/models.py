"""
app/artifacts/models.py
=======================
Schemas and primitives for structured report generation and artifact downloads.
"""

import base64
from io import BytesIO
from typing import Any, Literal

from PIL import Image
from pydantic import BaseModel, Field, field_validator


class TextBlock(BaseModel):
    """Section text with optional heading."""
    heading: str | None = Field(default=None, description="Optional section heading")
    body: str = Field(..., description="Paragraph body text (supports markdown bullet lines)")


class TableBlock(BaseModel):
    """Tabular grid data."""
    headers: list[str] = Field(..., description="Column header labels")
    rows: list[list[str]] = Field(..., description="2D matrix of cell values")
    caption: str | None = Field(default=None, description="Optional table caption")


class ChartAttachment(BaseModel):
    chart_png: str | None = Field(default=None, max_length=3_000_000)

    @field_validator("chart_png")
    @classmethod
    def validate_chart(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            with Image.open(BytesIO(base64.b64decode(value, validate=True)), formats=["PNG"]) as image:
                if image.width > 2400 or image.height > 1800 or getattr(image, "is_animated", False):
                    raise ValueError("Unsupported chart dimensions")
                image.load()
                clean = BytesIO()
                rgb = image.convert("RGB")
                rgb.info.clear()
                rgb.save(clean, format="PNG")
                return base64.b64encode(clean.getvalue()).decode("ascii")
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
            raise ValueError("Expected a valid static PNG chart up to 2400 x 1800") from exc

    def chart_image(self) -> BytesIO:
        return BytesIO(base64.b64decode(self.chart_png or "", validate=True))


class ReportSpec(ChartAttachment):
    """Specification for structured Word (.docx) or Markdown report generation."""
    title: str = Field(..., min_length=1, description="Document title")
    subtitle: str | None = Field(default=None, description="Optional document subtitle")
    author: str | None = Field(default="Sovereign AI Workbench", description="Author or generating system name")
    sections: list[TextBlock | TableBlock] = Field(default_factory=list, description="Ordered content blocks")
    filename: str = Field(default="report.docx", description="Target filename")


class SheetSpec(BaseModel):
    """Specification for an individual Excel worksheet."""
    name: str = Field(default="Sheet1", max_length=31, description="Worksheet tab name")
    headers: list[str] = Field(default_factory=list, description="Column headers")
    rows: list[list[Any]] = Field(default_factory=list, description="Data rows")


class SpreadsheetSpec(ChartAttachment):
    """Specification for multi-sheet Excel (.xlsx) workbook generation."""
    sheets: list[SheetSpec] = Field(..., min_length=1, description="Worksheets to create")
    filename: str = Field(default="export.xlsx", description="Target filename")


class ArtifactInfo(BaseModel):
    """Metadata describing a downloadable file deliverable."""
    filename: str
    size_bytes: int
    mime_type: str
    session_id: str
    download_url: str


class GenerateArtifactRequest(BaseModel):
    """Request payload to generate a downloadable deliverable."""
    format: Literal["docx", "xlsx", "pptx", "pdf", "markdown"] = Field(..., description="Deliverable format")
    session_id: str | None = Field(default=None, description="Workspace session UUID")
    filename: str | None = Field(default=None, description="Desired output filename")
    report_spec: ReportSpec | None = Field(default=None, description="Content spec if format is docx or markdown")
    presentation_spec: ReportSpec | None = Field(default=None, description="Ordered slide content if format is pptx")
    spreadsheet_spec: SpreadsheetSpec | None = Field(default=None, description="Content spec if format is xlsx")
