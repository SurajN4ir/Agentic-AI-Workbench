"""Lazy adapter for local PaddleOCR 3.x inference (optional dependency)."""

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from app.knowledge.ocr.base import BaseOCREngine, OCRFailure, OCRResult


class PaddleOCREngine(BaseOCREngine):
    """PaddleOCR adapter; model initialization is deferred until first inference."""

    def __init__(self) -> None:
        self._engine: Any | None = None

    def is_available(self) -> bool:
        try:
            import paddleocr  # noqa: F401

            return True
        except ImportError:
            return False

    def _get_engine(self) -> Any:
        if self._engine is None:
            from app.config import get_settings

            settings = get_settings()
            detection_dir = settings.paddleocr_detection_model_dir
            recognition_dir = settings.paddleocr_recognition_model_dir
            if (
                not detection_dir
                or not recognition_dir
                or not Path(detection_dir).is_dir()
                or not Path(recognition_dir).is_dir()
            ):
                raise RuntimeError(
                    "PaddleOCR is configured for local-only inference. Set PADDLEOCR_DETECTION_MODEL_DIR and "
                    "PADDLEOCR_RECOGNITION_MODEL_DIR to pre-provisioned model directories; automatic downloads are disabled."
                )
            try:
                from paddleocr import PaddleOCR
            except ImportError as exc:
                raise RuntimeError(
                    "PaddleOCR was selected but its optional runtime is missing. "
                    "Install requirements-integrations-paddleocr.txt and local model assets."
                ) from exc
            self._engine = PaddleOCR(
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
                text_detection_model_name="PP-OCRv5_mobile_det",
                text_detection_model_dir=detection_dir,
                text_recognition_model_name="en_PP-OCRv5_mobile_rec",
                text_recognition_model_dir=recognition_dir,
            )
        return self._engine

    @staticmethod
    def _mapping(result: Any) -> dict[str, Any]:
        if hasattr(result, "json"):
            result = result.json
            if callable(result):
                result = result()
        if hasattr(result, "to_dict"):
            result = result.to_dict()
        if isinstance(result, dict):
            nested = result.get("res")
            return nested if isinstance(nested, dict) else result
        return {}

    def extract_text(self, image: Image.Image | Path) -> OCRResult:
        try:
            if isinstance(image, Path):
                prediction_input: Any = str(image)
            else:
                prediction_input = np.asarray(image.convert("RGB"))
            predictions = self._get_engine().predict(input=prediction_input)
            texts: list[str] = []
            scores: list[float] = []
            for prediction in predictions or []:
                data = self._mapping(prediction)
                raw_texts = data.get("rec_texts") or []
                raw_scores = data.get("rec_scores") or []
                texts.extend(str(text).strip() for text in raw_texts if str(text).strip())
                for score in raw_scores:
                    try:
                        scores.append(max(0.0, min(1.0, float(score))))
                    except (TypeError, ValueError):
                        continue
            text = "\n".join(texts).strip()
            if not text:
                return OCRResult(
                    engine="paddleocr",
                    error=OCRFailure(code="empty_output", message="PaddleOCR returned no recognized text", model="PaddleOCR 3.x"),
                )
            return OCRResult(text=text, confidence=sum(scores) / len(scores) if scores else 0.0, engine="paddleocr")
        except Exception as exc:
            return OCRResult(
                engine="paddleocr",
                error=OCRFailure(
                    code="inference_failed",
                    message="PaddleOCR inference failed; check the local runtime and model assets",
                    model="PaddleOCR 3.x",
                    details=str(exc)[:500],
                ),
            )
