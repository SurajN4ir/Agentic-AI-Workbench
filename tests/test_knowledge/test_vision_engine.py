"""Deterministic request and error-handling tests for the local vision OCR client."""

import base64
import io
import json
from typing import Any
from unittest.mock import MagicMock

import httpx
import pytest
from app.knowledge.ocr.base import OCRProcessingError
from app.knowledge.ocr.pipeline import OCRPipeline
from app.knowledge.ocr.vision_engine import VisionModelOCREngine
from PIL import Image

MODEL_TAG = "qwen3.5:4b"
BASE_URL = "http://127.0.0.1:11434"


def _engine(handler: Any, *, timeout: float = 1.0) -> VisionModelOCREngine:
    return VisionModelOCREngine(
        model_tag=MODEL_TAG,
        base_url=BASE_URL,
        transport=httpx.MockTransport(handler),
        timeout=timeout,
    )


def _tags_response() -> httpx.Response:
    return httpx.Response(200, json={"models": [{"name": MODEL_TAG}]})


def _image() -> Image.Image:
    return Image.new("RGB", (100, 50), color="white")


def test_vision_request_validates_and_parses_success_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return _tags_response()

        assert request.url.path == "/api/generate"
        payload = json.loads(request.content)
        assert payload["model"] == MODEL_TAG
        assert payload["stream"] is False
        assert len(payload["images"]) == 1
        png = base64.b64decode(payload["images"][0], validate=True)
        with Image.open(io.BytesIO(png)) as sent_image:
            assert sent_image.format == "PNG"
            assert sent_image.size == (200, 100)
        assert payload["options"]["temperature"] == 0.0
        assert payload["options"]["num_predict"] == 1024
        return httpx.Response(200, json={"response": "PRESSURE GAUGE PG-101"})

    result = _engine(handler).extract_text(_image())

    assert result.text == "PRESSURE GAUGE PG-101"
    assert result.confidence == 0.9
    assert result.engine == f"ollama_vision:{MODEL_TAG}"
    assert result.error is None


def test_oom_retries_once_with_partial_gpu_offload() -> None:
    post_payloads: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return _tags_response()
        payload = json.loads(request.content)
        post_payloads.append(payload)
        if len(post_payloads) == 1:
            return httpx.Response(500, json={"error": "cudaMalloc failed: out of memory"})
        assert payload["options"]["num_gpu"] == 28
        return httpx.Response(200, json={"response": "PRESSURE GAUGE PG-101"})

    result = _engine(handler).extract_text(_image())

    assert len(post_payloads) == 2
    assert "num_gpu" not in post_payloads[0]["options"]
    assert result.text == "PRESSURE GAUGE PG-101"
    assert result.confidence == 0.9
    assert result.error is None


def test_repeated_oom_stops_after_one_retry_and_returns_failure() -> None:
    post_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal post_count
        if request.url.path == "/api/tags":
            return _tags_response()
        post_count += 1
        return httpx.Response(500, json={"error": "out of memory"})

    result = _engine(handler).extract_text(_image())

    assert post_count == 2
    assert result.text == ""
    assert result.confidence == 0.0
    assert result.error is not None
    assert result.error.code == "ollama_http_error"
    assert result.error.status_code == 500
    assert result.error.retryable is True
    assert "out of memory" in (result.error.details or "")


def test_non_oom_http_500_is_not_retried_and_is_actionable() -> None:
    post_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal post_count
        if request.url.path == "/api/tags":
            return _tags_response()
        post_count += 1
        return httpx.Response(500, json={"error": "invalid vision request"})

    result = _engine(handler).extract_text(_image())

    assert post_count == 1
    assert result.error is not None
    assert result.error.code == "ollama_http_error"
    assert result.error.status_code == 500
    assert result.error.details == "invalid vision request"
    assert result.confidence == 0.0


@pytest.mark.parametrize(
    ("response_body", "expected_code"),
    [
        (b"not-json", "ollama_invalid_response"),
        (b'{"model":"qwen3.5:4b"}', "ollama_invalid_response"),
        (b'{"response":42}', "ollama_invalid_response"),
    ],
)
def test_malformed_or_missing_response_fields_are_errors(response_body: bytes, expected_code: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return _tags_response()
        return httpx.Response(200, content=response_body, headers={"content-type": "application/json"})

    result = _engine(handler).extract_text(_image())

    assert result.text == ""
    assert result.confidence == 0.0
    assert result.error is not None
    assert result.error.code == expected_code


def test_empty_ocr_output_is_not_reported_as_success() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return _tags_response()
        return httpx.Response(200, json={"response": " \n "})

    result = _engine(handler).extract_text(_image())

    assert result.text == ""
    assert result.confidence == 0.0
    assert result.error is not None
    assert result.error.code == "ocr_empty_output"


def test_model_unavailable_returns_structured_failure_without_generation() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/tags"
        return httpx.Response(200, json={"models": [{"name": "llama3.2:latest"}]})

    result = _engine(handler).extract_text(_image())

    assert result.text == ""
    assert result.confidence == 0.0
    assert result.engine == "vision_model_unavailable"
    assert result.error is not None
    assert result.error.code == "vision_model_unavailable"
    assert "ollama pull qwen3.5:4b" in result.error.message


def test_ollama_timeout_returns_structured_retryable_failure() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return _tags_response()
        raise httpx.ReadTimeout("synthetic timeout", request=request)

    result = _engine(handler).extract_text(_image())

    assert result.text == ""
    assert result.confidence == 0.0
    assert result.error is not None
    assert result.error.code == "ollama_timeout"
    assert result.error.retryable is True


def test_pipeline_propagates_structured_vision_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return _tags_response()
        return httpx.Response(500, json={"error": "invalid vision request"})

    primary = MagicMock()
    primary.is_available.return_value = False
    pipeline = OCRPipeline(primary_engine=primary, secondary_engine=_engine(handler))

    with pytest.raises(OCRProcessingError) as exc:
        pipeline.extract_text(_image())

    assert exc.value.failure.code == "ollama_http_error"
    assert exc.value.failure.status_code == 500
