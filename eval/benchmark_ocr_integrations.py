"""Compare the configured vision OCR baseline with PaddleOCR on fixed synthetic fixtures."""

from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pypdfium2  # noqa: E402
from app.knowledge.ocr.base import BaseOCREngine, OCRResult  # noqa: E402
from app.knowledge.ocr.paddle_engine import PaddleOCREngine  # noqa: E402
from app.knowledge.ocr.vision_engine import VisionModelOCREngine  # noqa: E402

from eval.quantitative_metrics import calculate_cer, calculate_wer  # noqa: E402

GROUND_TRUTH_PATH = ROOT / "eval" / "dataset" / "quantitative_ground_truth.json"


def _extract(engine: BaseOCREngine, path: Path) -> OCRResult:
    if path.suffix.lower() != ".pdf":
        return engine.extract_text(path)
    pdf = pypdfium2.PdfDocument(str(path))
    page_results: list[OCRResult] = []
    try:
        for page in pdf:
            page_results.append(engine.extract_text(page.render(scale=2.0).to_pil()))
    finally:
        pdf.close()
    errors = [result.error for result in page_results if result.error is not None]
    text = "\n".join(result.text.strip() for result in page_results if result.text.strip())
    return OCRResult(
        text=text,
        confidence=sum(result.confidence for result in page_results) / max(len(page_results), 1),
        engine=page_results[0].engine if page_results else type(engine).__name__,
        error=errors[0] if errors and not text else None,
    )


def _evaluate(engine_name: str, engine: BaseOCREngine, fixtures: dict[str, Any]) -> dict[str, Any]:
    cases: list[dict[str, Any]] = []
    for key, target in fixtures.items():
        path = ROOT / target["fixture_path"]
        reference = target["transcription"]
        started = time.perf_counter()
        try:
            result = _extract(engine, path)
            prediction = result.text
            error = result.error.model_dump() if result.error else None
            engine_label = result.engine
            confidence: float | None = result.confidence
        except Exception as exc:
            prediction = ""
            error = {"code": "benchmark_exception", "message": str(exc)[:500]}
            engine_label = engine_name
            confidence = None
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        cer = calculate_cer(reference, prediction)
        wer = calculate_wer(reference, prediction)
        cases.append(
            {
                "fixture": key,
                "reference": reference,
                "prediction": prediction,
                "substitutions": cer.substitutions,
                "deletions": cer.deletions,
                "insertions": cer.insertions,
                "edit_count": cer.total_edits,
                "cer": cer.error_rate,
                "wer": wer.error_rate,
                "latency_ms": latency_ms,
                "confidence": confidence,
                "engine": engine_label,
                "error": error,
            }
        )
    ref_chars = sum(len(case["reference"]) for case in cases)
    edits = sum(case["edit_count"] for case in cases)
    return {
        "engine": engine_name,
        "macro_cer": round(sum(case["cer"] for case in cases) / max(len(cases), 1), 6),
        "micro_cer": round(edits / max(ref_chars, 1), 6),
        "fixture_count": len(cases),
        "cases": cases,
    }


def main() -> int:
    ground_truth = json.loads(GROUND_TRUTH_PATH.read_text(encoding="utf-8"))
    fixtures = ground_truth["ocr_ground_truth"]
    results = [
        _evaluate("configured_vision_baseline", VisionModelOCREngine(), fixtures),
        _evaluate("paddleocr_local", PaddleOCREngine(), fixtures),
    ]
    report = {
        "created_at": datetime.now(UTC).isoformat(),
        "dataset_id": ground_truth["dataset_id"],
        "ground_truth_sha256": hashlib.sha256(GROUND_TRUTH_PATH.read_bytes()).hexdigest(),
        "fixtures_root": "eval/fixtures/ocr",
        "results": results,
        "interpretation": "Paired results use the same unchanged fixtures and ground truth. A single run is not a validated performance gain.",
    }
    report_dir = ROOT / "eval" / "reports" / "ocr_integrations"
    report_dir.mkdir(parents=True, exist_ok=True)
    output = report_dir / f"ocr-paired-{datetime.now(UTC).strftime('%Y%m%dT%H%M%S')}-{time.time_ns() % 1_000_000:06d}.json"
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    sys.stdout.write(f"Wrote paired synthetic OCR results to {output.relative_to(ROOT)}\n")
    for result in results:
        sys.stdout.write(f"{result['engine']}: n={result['fixture_count']} macro CER={result['macro_cer']} micro CER={result['micro_cer']}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
