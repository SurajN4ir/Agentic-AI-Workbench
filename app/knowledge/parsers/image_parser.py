"""
app/knowledge/parsers/image_parser.py
=====================================
Image and diagram parser for industrial document intelligence.
Extracts OCR text and image metadata from .png, .jpg, .jpeg, .tiff, .bmp, .webp files.
Integrates with the OCR pipeline (Tesseract / local vision models).
"""

import logging
from pathlib import Path

from PIL import Image

from app.knowledge.ocr.base import OCRProcessingError
from app.knowledge.ocr.pipeline import get_ocr_pipeline
from app.knowledge.ocr.vision_engine import VisionModelOCREngine
from app.knowledge.parsers.base import BaseDocumentParser, DocumentSection

logger = logging.getLogger("sovereign.knowledge.image_parser")


class ImageParser(BaseDocumentParser):
    """Layout-aware image parser supporting optical character recognition and visual metadata extraction."""

    def __init__(self) -> None:
        self.ocr_pipeline = get_ocr_pipeline()

    def extract_sections(self, file_path: Path) -> list[DocumentSection]:
        sections: list[DocumentSection] = []

        try:
            with Image.open(file_path) as img:
                width, height = img.size
                img_format = img.format or file_path.suffix.upper().lstrip(".")
                mode = img.mode

                meta = {
                    "source_file": file_path.name,
                    "width": width,
                    "height": height,
                    "format": img_format,
                    "mode": mode,
                }

                # Attempt OCR text extraction
                ocr_text = ""
                try:
                    ocr_res = self.ocr_pipeline.process_image(img)
                    ocr_text = ocr_res.text.strip()
                    meta["ocr_engine"] = ocr_res.engine
                    meta["ocr_confidence"] = ocr_res.confidence
                    if ocr_res.error is not None:
                        raise OCRProcessingError(ocr_res.error)
                except Exception as ocr_err:
                    if isinstance(ocr_err, OCRProcessingError):
                        raise
                    logger.warning("OCR extraction error on %s: %s", file_path.name, ocr_err)
                    meta["ocr_error"] = str(ocr_err)

                if ocr_text:
                    # Split extracted text into paragraphs if multi-line
                    paragraphs = [p.strip() for p in ocr_text.split("\n\n") if p.strip()]
                    for p in paragraphs:
                        sec_type = "image_table" if ("|" in p or "\t" in p) else "image_ocr"
                        sections.append(
                            DocumentSection(
                                text=p,
                                section_type=sec_type,
                                page_number=1,
                                metadata=meta,
                            )
                        )

                # Run local VLM visual understanding (objects, labels, relationships) when available
                vision_text = ""
                try:
                    vision_engine = VisionModelOCREngine()
                    if vision_engine.is_available():
                        vres = vision_engine.describe_image(img)
                        if vres.error is None and vres.text.strip():
                            vision_text = vres.text.strip()
                            meta["vision_model"] = vision_engine.model_tag
                        elif vres.error is not None:
                            meta["vision_error"] = vres.error.code
                except Exception as vis_err:
                    logger.warning("Visual understanding skipped on %s: %s", file_path.name, vis_err)

                if vision_text:
                    sections.append(
                        DocumentSection(
                            text=f"Visual Analysis ({file_path.name}):\n{vision_text}",
                            section_type="image_vision",
                            page_number=1,
                            metadata={**meta, "visual_understanding": True},
                        )
                    )

                if not ocr_text and not vision_text:
                    # If image has no detectable text or visual description, record structural metadata
                    meta_summary = (
                        f"Visual Asset: {file_path.name} | Dimensions: {width}x{height} | "
                        f"Format: {img_format} | Color Mode: {mode}"
                    )
                    sections.append(
                        DocumentSection(
                            text=meta_summary,
                            section_type="image_metadata",
                            page_number=1,
                            metadata=meta,
                        )
                    )

        except Exception as exc:
            if isinstance(exc, OCRProcessingError):
                raise
            logger.error("Failed to parse image '%s': %s", file_path, exc)

        return sections
