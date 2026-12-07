"""Opt-in Docling adapter. The native parsers remain the default."""

from pathlib import Path

from app.knowledge.parsers.base import BaseDocumentParser, DocumentSection


class DoclingParser(BaseDocumentParser):
    """Convert PDF/DOCX with Docling while retaining item type and page provenance."""

    def extract_sections(self, file_path: Path) -> list[DocumentSection]:
        from app.config import get_settings

        try:
            from docling.document_converter import DocumentConverter, PdfFormatOption
        except ImportError as exc:
            raise RuntimeError(
                "Docling parsing was selected but the optional 'docling' extra is not installed. "
                "Install requirements-integrations-docling.txt or select DOCUMENT_PARSER_BACKEND=native."
            ) from exc

        if file_path.suffix.lower() == ".pdf":
            artifacts_path = get_settings().docling_artifacts_path
            if not artifacts_path or not Path(artifacts_path).is_dir():
                raise RuntimeError(
                    "Offline Docling PDF parsing requires pre-downloaded model artifacts. "
                    "Set DOCLING_ARTIFACTS_PATH to the provisioned local models directory."
                )
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions

            pipeline_options = PdfPipelineOptions(
                artifacts_path=artifacts_path,
                enable_remote_services=False,
                allow_external_plugins=False,
                ocr_options=RapidOcrOptions(lang=["en"], backend="onnxruntime"),
            )
            converter = DocumentConverter(
                format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
            )
        else:
            converter = DocumentConverter()
        result = converter.convert(str(file_path))
        document = result.document
        sections: list[DocumentSection] = []
        for item, _level in document.iterate_items():
            label = getattr(item, "label", "paragraph")
            section_type = str(getattr(label, "value", label)).lower()
            if "table" in section_type:
                section_type = "table"
            elif "title" in section_type or "heading" in section_type or "section_header" in section_type:
                section_type = "heading"
            else:
                section_type = "paragraph"

            text = getattr(item, "text", None)
            if not text and section_type == "table":
                export = getattr(item, "export_to_markdown", None)
                if callable(export):
                    try:
                        text = export(doc=document)
                    except TypeError:
                        text = export()
            text = str(text or "").strip()
            if not text:
                continue

            prov = getattr(item, "prov", None) or []
            page_number = getattr(prov[0], "page_no", None) if prov else None
            sections.append(
                DocumentSection(
                    text=text,
                    section_type=section_type,
                    page_number=page_number,
                    metadata={"parser": "docling", "source_page": page_number} if page_number else {"parser": "docling"},
                )
            )
        if not sections:
            raise ValueError(f"Docling produced no text sections for {file_path.name}")
        return sections
