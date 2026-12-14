"""
tests/test_knowledge/test_ocr.py
================================
Unit tests for the pluggable OCR interface and pipeline.
"""

from unittest.mock import MagicMock

import pytest
from app.knowledge.ocr.base import OCRFailure, OCRProcessingError, OCRResult
from app.knowledge.ocr.pipeline import OCRPipeline
from app.knowledge.ocr.tesseract_engine import TesseractOCREngine, _prepare_table
from app.knowledge.ocr.vision_engine import preprocess_small_ocr_image
from app.knowledge.parsers.image_parser import ImageParser
from PIL import Image


class TestOCREngine:
    def test_only_ruled_tables_are_resampled(self) -> None:
        with Image.open("eval/fixtures/ocr/table_pump_telemetry.png") as table:
            original = table.tobytes()
            prepared, config = _prepare_table(table)
            assert config == "--psm 6"
            assert prepared.size == (table.width * 2, table.height * 2)
            assert table.tobytes() == original
        for name in ("ambiguous_serial_tag", "clean_specification_plate"):
            with Image.open(f"eval/fixtures/ocr/{name}.png") as label:
                assert _prepare_table(label) == (label, "")

    def test_small_ocr_images_are_upscaled_without_changing_large_layouts(self) -> None:
        small = Image.new("RGB", (600, 240), color="white")
        table = Image.new("RGB", (650, 260), color="white")

        assert preprocess_small_ocr_image(small).size == (1200, 480)
        assert preprocess_small_ocr_image(table).size == (650, 260)

    def test_tesseract_engine_availability_check(self) -> None:
        """Tesseract engine checks binary availability without throwing unhandled exceptions."""
        engine = TesseractOCREngine()
        available = engine.is_available()
        assert isinstance(available, bool)

    def test_tesseract_graceful_handling_when_unavailable(self) -> None:
        """When Tesseract is unavailable, extract_text returns empty result gracefully."""
        engine = TesseractOCREngine()
        engine._available = False

        img = Image.new("RGB", (100, 100), color="white")
        res = engine.extract_text(img)

        assert res.text == ""
        assert res.confidence == 0.0
        assert res.engine == "tesseract_unavailable"

    def test_pipeline_with_mock_engine(self) -> None:
        """OCRPipeline correctly delegates image processing to the configured engine."""
        mock_engine = MagicMock()
        mock_engine.extract_text.return_value = OCRResult(
            text="Recognized Text 123",
            confidence=0.95,
            engine="mock_engine",
        )

        pipeline = OCRPipeline(primary_engine=mock_engine)
        img = Image.new("RGB", (50, 50), color="white")

        res = pipeline.process_image(img)
        assert res.text == "Recognized Text 123"
        assert res.confidence == 0.95
        assert res.engine == "mock_engine"
        assert pipeline.extract_text(img) == "Recognized Text 123"

    def test_primary_ocr_failure_is_not_converted_to_empty_success(self) -> None:
        primary = MagicMock()
        primary.is_available.return_value = True
        primary.extract_text.return_value = OCRResult(
            engine="paddleocr",
            error=OCRFailure(code="inference_failed", message="model load failed", retryable=True),
        )
        secondary = MagicMock()
        secondary.is_available.return_value = False

        result = OCRPipeline(primary_engine=primary, secondary_engine=secondary).process_image(
            Image.new("RGB", (50, 50), color="white")
        )

        assert result.text == ""
        assert result.confidence == 0.0
        assert result.error is not None
        assert result.error.code == "inference_failed"

    def test_image_parser_raises_structured_ocr_failure(self, tmp_path, monkeypatch) -> None:
        image_path = tmp_path / "synthetic.png"
        Image.new("RGB", (50, 50), color="white").save(image_path)
        pipeline = MagicMock()
        pipeline.process_image.return_value = OCRResult(
            engine="paddleocr",
            error=OCRFailure(code="inference_failed", message="model load failed"),
        )
        monkeypatch.setattr("app.knowledge.parsers.image_parser.get_ocr_pipeline", lambda: pipeline)

        with pytest.raises(OCRProcessingError, match="inference_failed"):
            ImageParser().extract_sections(image_path)
