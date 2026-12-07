"""
app/knowledge/ocr/pipeline.py
=============================
Composite OCR pipeline dispatching between primary engine (Tesseract)
and local open-weight vision models (e.g. Qwen 2.5/3.5 VL).
"""

import logging
from functools import lru_cache
from pathlib import Path

from PIL import Image

from app.knowledge.ocr.base import BaseOCREngine, OCRFailure, OCRProcessingError, OCRResult
from app.knowledge.ocr.tesseract_engine import TesseractOCREngine
from app.knowledge.ocr.vision_engine import VisionModelOCREngine

logger = logging.getLogger("sovereign.knowledge.ocr.pipeline")


class OCRPipeline:
    """Manages text extraction from images and scanned document pages with automatic engine fallback."""

    def __init__(
        self,
        primary_engine: BaseOCREngine | None = None,
        secondary_engine: BaseOCREngine | None = None,
    ) -> None:
        if primary_engine is None:
            from app.config import get_settings

            selected_engine = get_settings().ocr_engine
            if selected_engine == "paddleocr":
                from app.knowledge.ocr.paddle_engine import PaddleOCREngine

                primary_engine = PaddleOCREngine()
            elif selected_engine == "vision":
                primary_engine = VisionModelOCREngine()
                secondary_engine = secondary_engine or TesseractOCREngine()
        self.primary_engine = primary_engine or TesseractOCREngine()
        self.secondary_engine = secondary_engine or VisionModelOCREngine()

    def process_image(self, image: Image.Image | Path) -> OCRResult:
        """Processes an image using available OCR engines in priority order."""
        # 1. Try primary engine (Tesseract)
        primary_result: OCRResult | None = None
        if self.primary_engine.is_available():
            primary_result = self.primary_engine.extract_text(image)
            if primary_result.error is None and primary_result.text.strip():
                logger.info("OCR extracted %d characters via primary engine (%s)", len(primary_result.text), primary_result.engine)
                return primary_result

        # 2. Try secondary engine (Local Vision Model)
        secondary_available = self.secondary_engine.is_available()
        if secondary_available:
            logger.info("Primary OCR unavailable or empty; falling back to local vision engine (%s)", getattr(self.secondary_engine, "model_tag", "vision"))
            res = self.secondary_engine.extract_text(image)
            if res.error is not None:
                if primary_result is not None and primary_result.error is not None:
                    return OCRResult(
                        engine="ocr_pipeline",
                        error=OCRFailure(
                            code="ocr_engines_failed",
                            message="Primary OCR and local vision fallback both failed",
                            details=(
                                f"primary={primary_result.error.model_dump_json()}; "
                                f"fallback={res.error.model_dump_json()}"
                            ),
                        ),
                    )
                return res
            if res.text.strip():
                logger.info("OCR extracted %d characters via secondary vision engine (%s)", len(res.text), res.engine)
                return res
        else:
            if isinstance(self.secondary_engine, VisionModelOCREngine):
                if primary_result is not None and primary_result.error is not None:
                    return primary_result
                return self.secondary_engine.unavailable_result()

        # 3. Neither engine succeeded
        if primary_result is not None and primary_result.error is not None:
            return primary_result
        return OCRResult(
            text="",
            confidence=0.0,
            engine="ocr_unavailable",
        )

    def extract_text(self, image: Image.Image | Path) -> str:
        """Convenience method returning plain text string."""
        res = self.process_image(image)
        if res.error is not None:
            raise OCRProcessingError(res.error)
        return res.text


@lru_cache(maxsize=1)
def get_ocr_pipeline() -> OCRPipeline:
    """Returns singleton OCRPipeline."""
    return OCRPipeline()
