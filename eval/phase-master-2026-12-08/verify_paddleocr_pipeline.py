from __future__ import annotations

import json
import sys
from pathlib import Path
from time import perf_counter

from app.knowledge.ocr.pipeline import OCRPipeline

fixture = Path("eval/fixtures/ocr/table_pump_telemetry.png")
start = perf_counter()
result = OCRPipeline().process_image(fixture)
latency_seconds = round(perf_counter() - start, 3)
assert result.error is None, result.error
assert "P-101" in result.text and "145.2" in result.text, result.text
record = {
    "fixture": str(fixture),
    "engine": result.engine,
    "confidence": result.confidence,
    "latency_seconds": latency_seconds,
    "error": result.error.model_dump() if result.error else None,
    "text": result.text,
    "expected_visible_values_verified": ["P-101", "145.2"],
}
out = Path("eval/phase-master-2026-12-08/paddleocr-pipeline-runtime-result.json")
out.write_text(json.dumps(record, indent=2), encoding="utf-8")
sys.stdout.write(json.dumps(record, indent=2) + "\n")
