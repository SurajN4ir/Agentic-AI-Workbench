"""
app/knowledge/ocr/tesseract_engine.py
=====================================
Tesseract OCR engine implementation using pytesseract.
Gracefully handles environments where the native Tesseract binary is not installed.
"""

import logging
from pathlib import Path

import numpy as np
import pytesseract
from PIL import Image

from app.knowledge.ocr.base import BaseOCREngine, OCRResult

logger = logging.getLogger("sovereign.knowledge.ocr.tesseract")


def _prepare_table(image: Image.Image) -> tuple[Image.Image, str]:
    """Remove thin, near-continuous grid lines in small table scans."""
    if max(image.size) > 1600 or min(image.size) < 64:
        return image, ""
    pixels = np.array(image.convert("L"))
    ink = pixels < 128
    rows = ink.mean(axis=1) > 0.6
    columns = ink.mean(axis=0) > 0.6
    for mask in (rows, columns):
        edges = np.flatnonzero(np.diff(np.pad(mask.astype(int), 1)))
        if len(edges) < 6 or np.max(edges[1::2] - edges[::2]) > 3 or mask.mean() > 0.08:
            return image, ""
        # Double borders on nameplates do not form distinct table cells.
        if np.min(edges[2::2] - edges[1:-1:2]) < 8:
            return image, ""
    pixels[rows, :] = 255
    pixels[:, columns] = 255
    return Image.fromarray(pixels).resize(
        (image.width * 2, image.height * 2), Image.Resampling.LANCZOS
    ), "--psm 6"


class TesseractOCREngine(BaseOCREngine):
    """Tesseract-based OCR extractor."""

    def __init__(self) -> None:
        self._available: bool | None = None

    def is_available(self) -> bool:
        if self._available is None:
            try:
                pytesseract.get_tesseract_version()
                self._available = True
            except Exception:
                self._available = False
        return self._available

    def extract_text(self, image: Image.Image | Path) -> OCRResult:
        if not self.is_available():
            logger.debug("Tesseract binary is not available on host system.")
            return OCRResult(text="", confidence=0.0, engine="tesseract_unavailable")

        try:
            pil_img = Image.open(image) if isinstance(image, Path) else image

            # Extract full text
            prepared, config = _prepare_table(pil_img)
            text = pytesseract.image_to_string(prepared, config=config).strip()

            # Attempt confidence estimation via image_to_data
            conf = 0.0
            try:
                data = pytesseract.image_to_data(prepared, config=config, output_type=pytesseract.Output.DICT)
                confs = [float(c) for c in data.get("conf", []) if float(c) >= 0]
                if confs:
                    conf = min(max(sum(confs) / (len(confs) * 100.0), 0.0), 1.0)
            except Exception as conf_err:
                logger.debug("Tesseract conf calculation error: %s", conf_err)

            return OCRResult(
                text=text,
                confidence=round(conf, 2),
                engine="tesseract",
            )
        except Exception as e:
            logger.warning("Tesseract extraction error: %s", e)
            return OCRResult(text="", confidence=0.0, engine="tesseract_error")
