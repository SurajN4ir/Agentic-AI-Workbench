"""
app/knowledge/ocr/vision_engine.py
==================================
Multimodal vision-model OCR engine using local open-weight vision models (e.g. Qwen 2.5/3.5 VL)
via the sovereign local Ollama inference provider.
Serves as an on-premise alternative or fallback when native Tesseract binaries are absent.
"""

import base64
import io
import logging
import time
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

from app.config import get_settings
from app.knowledge.ocr.base import BaseOCREngine, OCRFailure, OCRResult
from app.models.registry import get_model_for_role

logger = logging.getLogger("sovereign.knowledge.ocr.vision")
SMALL_IMAGE_UPSCALE_MAX_DIM = 600
SMALL_IMAGE_UPSCALE_FACTOR = 2
OCR_MAX_IMAGE_PIXELS = 40_000_000
OCR_MAX_PNG_BYTES = 20 * 1024 * 1024
OCR_REQUEST_TIMEOUT_SECONDS = 60.0
OCR_AVAILABILITY_CACHE_SECONDS = 2.0
OCR_OOM_RETRY_GPU_LAYERS = 28
OCR_CPU_FALLBACK_GPU_LAYERS = 0
OCR_CPU_FALLBACK_TIMEOUT_SECONDS = 120.0


def preprocess_small_ocr_image(image: Image.Image) -> Image.Image:
    """Upscale low-resolution OCR inputs while leaving larger layouts untouched."""
    if max(image.size) > SMALL_IMAGE_UPSCALE_MAX_DIM:
        return image
    return image.resize(
        (image.width * SMALL_IMAGE_UPSCALE_FACTOR, image.height * SMALL_IMAGE_UPSCALE_FACTOR),
        Image.Resampling.LANCZOS,
    )


class VisionModelOCREngine(BaseOCREngine):
    """Extracts text and numeric telemetry from industrial images using a local vision model."""

    def __init__(
        self,
        model_tag: str | None = None,
        base_url: str | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: float = OCR_REQUEST_TIMEOUT_SECONDS,
    ) -> None:
        self.model_tag = model_tag or get_model_for_role("vision", default="qwen3.5:4b")
        raw_url = base_url or get_settings().ollama_base_url
        self.base_url = raw_url.rstrip("/")
        self._available: bool | None = None
        self._availability_checked_at = 0.0
        self._availability_failure: OCRFailure | None = None
        self._transport = transport
        self._timeout = timeout

    def is_available(self) -> bool:
        """Checks if Ollama is reachable and has a vision-capable model available."""
        if (
            self._available is not None
            and time.monotonic() - self._availability_checked_at < OCR_AVAILABILITY_CACHE_SECONDS
        ):
            return self._available

        self._availability_checked_at = time.monotonic()
        try:
            with httpx.Client(transport=self._transport, timeout=2.0) as client:
                resp = client.get(f"{self.base_url}/api/tags")
            if resp.status_code != 200:
                self._available = False
                self._availability_failure = OCRFailure(
                    code="ollama_availability_check_failed",
                    message=f"Ollama model discovery returned HTTP {resp.status_code}.",
                    model=self.model_tag,
                    status_code=resp.status_code,
                    retryable=resp.status_code >= 500,
                    details=_response_detail(resp),
                )
                return False

            data = resp.json()
            raw_models = data.get("models") if isinstance(data, dict) else None
            if not isinstance(raw_models, list):
                self._available = False
                self._availability_failure = OCRFailure(
                    code="ollama_invalid_model_list",
                    message="Ollama returned an invalid model-list response.",
                    model=self.model_tag,
                )
                return False

            models = [entry.get("name", "") for entry in raw_models if isinstance(entry, dict)]
            tag_base = self.model_tag.split(":")[0]
            self._available = any(tag_base in name for name in models if isinstance(name, str))
            if self._available:
                self._availability_failure = None
            else:
                self._availability_failure = OCRFailure(
                    code="vision_model_unavailable",
                    message=(
                        f"Configured vision model '{self.model_tag}' is not installed in Ollama. "
                        f"Install it with `ollama pull {self.model_tag}` or configure an available vision model."
                    ),
                    model=self.model_tag,
                )
            return self._available
        except httpx.TimeoutException as exc:
            self._available = False
            self._availability_failure = OCRFailure(
                code="ollama_timeout",
                message="Timed out while checking whether the local Ollama service is available.",
                model=self.model_tag,
                retryable=True,
                details=type(exc).__name__,
            )
        except (httpx.HTTPError, ValueError) as exc:
            self._available = False
            self._availability_failure = OCRFailure(
                code="ollama_unavailable",
                message="Could not query the local Ollama model list.",
                model=self.model_tag,
                retryable=True,
                details=type(exc).__name__,
            )
        except Exception as exc:
            self._available = False
            self._availability_failure = OCRFailure(
                code="ollama_availability_check_failed",
                message="Unexpected error while checking local OCR model availability.",
                model=self.model_tag,
                details=type(exc).__name__,
            )
        logger.debug("Vision engine availability check failed (%s)", self._availability_failure.code)
        return False

    def unavailable_result(self) -> OCRResult:
        """Builds a failed result from the latest model-discovery check."""
        failure = self._availability_failure or OCRFailure(
            code="vision_model_unavailable",
            message=f"Configured vision model '{self.model_tag}' is unavailable.",
            model=self.model_tag,
        )
        return _failed_result(failure, engine="vision_model_unavailable")

    def extract_text(self, image: Image.Image | Path) -> OCRResult:
        """Sends image to local vision model for optical text and numeric transcription."""
        return self._run_vision_prompt(
            image=image,
            system_prompt="You are an OCR engine. Output only the verbatim text found in the image. Do not explain, describe, or converse.",
            user_prompt="Extract and transcribe all text from this image verbatim. Output ONLY the extracted text with no other words, no greetings, no descriptions.",
            engine_name=f"ollama_vision:{self.model_tag}",
            num_predict=1024,
            confidence=0.90,
        )

    def describe_image(self, image: Image.Image | Path) -> OCRResult:
        """Extracts visual understanding (objects, labels, relationships, anomalies) from an image."""
        return self._run_vision_prompt(
            image=image,
            system_prompt=(
                "You are an industrial visual analysis assistant. Describe only what is directly visible in the image. "
                "Do not invent unseen readings, part numbers, or specifications."
            ),
            user_prompt=(
                "Analyze this image concisely. List: "
                "1) Visible objects/components and equipment, "
                "2) Readable labels, gauges, or markings, "
                "3) Spatial/functional relationships between visible elements, and "
                "4) Any visible anomalies or condition notes."
            ),
            engine_name=f"ollama_vision_describe:{self.model_tag}",
            num_predict=512,
            confidence=0.88,
        )

    def _run_vision_prompt(
        self,
        image: Image.Image | Path,
        *,
        system_prompt: str,
        user_prompt: str,
        engine_name: str,
        num_predict: int,
        confidence: float,
    ) -> OCRResult:
        """Executes a local Ollama vision prompt with validation and CUDA/OOM fallback."""
        if not self.is_available():
            return self.unavailable_result()

        # VRAM coordination: evict idle heavy models (e.g. a resident 8B coding
        # model) so vision inference does not OOM on an 8 GB GPU.
        try:
            from app.models.lifecycle import get_model_lifecycle_manager

            get_model_lifecycle_manager().evict_other_heavy_sync(self.model_tag, self.base_url)
        except Exception as exc:  # coordination is best-effort
            logger.debug("VRAM eviction before OCR skipped: %s", exc)

        try:
            pil_img = _load_and_validate_image(image)
            pil_img = preprocess_small_ocr_image(pil_img)

            buf = io.BytesIO()
            pil_img.save(buf, format="PNG")
            image_bytes = buf.getvalue()
            if not image_bytes or len(image_bytes) > OCR_MAX_PNG_BYTES:
                return _failed_result(
                    OCRFailure(
                        code="ocr_image_payload_invalid",
                        message=(
                            f"Prepared OCR image must contain 1 to {OCR_MAX_PNG_BYTES} bytes; "
                            f"received {len(image_bytes)}."
                        ),
                        model=self.model_tag,
                    )
                )
            b64_image = base64.b64encode(image_bytes).decode("ascii")

            payload: dict[str, Any] = {
                "model": self.model_tag,
                "system": system_prompt,
                "prompt": user_prompt,
                "images": [b64_image],
                "stream": False,
                "think": False,
                "options": {
                    "temperature": 0.0,
                    "num_predict": num_predict,
                },
            }

            if not self.model_tag.strip() or not b64_image or not b64_image.isascii():
                return _failed_result(
                    OCRFailure(
                        code="ocr_request_invalid",
                        message="OCR request validation failed: model tag or encoded image is empty/invalid.",
                        model=self.model_tag or None,
                    )
                )

            with httpx.Client(transport=self._transport, timeout=self._timeout) as client:
                resp = client.post(f"{self.base_url}/api/generate", json=payload)
                if _is_cuda_init_failure(resp):
                    retry_payload = {**payload, "options": {**payload["options"], "num_gpu": OCR_CPU_FALLBACK_GPU_LAYERS}}
                    logger.warning(
                        "Ollama reported CUDA/server failure for %s; retrying once with num_gpu=%d (CPU fallback)",
                        self.model_tag,
                        OCR_CPU_FALLBACK_GPU_LAYERS,
                    )
                    with httpx.Client(
                        transport=self._transport,
                        timeout=max(self._timeout, OCR_CPU_FALLBACK_TIMEOUT_SECONDS),
                    ) as retry_client:
                        resp = retry_client.post(f"{self.base_url}/api/generate", json=retry_payload)
                elif _is_oom_response(resp):
                    retry_payload = {**payload, "options": {**payload["options"], "num_gpu": OCR_OOM_RETRY_GPU_LAYERS}}
                    logger.warning(
                        "Ollama reported model-load OOM for %s; retrying once with %d GPU layers",
                        self.model_tag,
                        OCR_OOM_RETRY_GPU_LAYERS,
                    )
                    resp = client.post(f"{self.base_url}/api/generate", json=retry_payload)

            if resp.status_code >= 400:
                return _failed_result(
                    OCRFailure(
                        code="ollama_http_error",
                        message=f"Ollama OCR generation failed with HTTP {resp.status_code} for model '{self.model_tag}'.",
                        model=self.model_tag,
                        status_code=resp.status_code,
                        retryable=resp.status_code >= 500,
                        details=_response_detail(resp),
                    )
                )

            try:
                data = resp.json()
            except ValueError:
                return _failed_result(
                    OCRFailure(
                        code="ollama_invalid_response",
                        message="Ollama returned a successful status with malformed JSON.",
                        model=self.model_tag,
                        status_code=resp.status_code,
                        details=resp.text[:500],
                    )
                )

            if not isinstance(data, dict) or not isinstance(data.get("response"), str):
                return _failed_result(
                    OCRFailure(
                        code="ollama_invalid_response",
                        message="Ollama response is missing the string 'response' field.",
                        model=self.model_tag,
                        status_code=resp.status_code,
                        details=_response_detail(resp),
                    )
                )

            extracted = data["response"].strip()
            if not extracted:
                return _failed_result(
                    OCRFailure(
                        code="ocr_empty_output",
                        message="Ollama completed OCR but returned no transcription text.",
                        model=self.model_tag,
                        status_code=resp.status_code,
                    )
                )

            return OCRResult(
                text=extracted,
                confidence=confidence,
                engine=engine_name,
            )

        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            return _failed_result(
                OCRFailure(
                    code="invalid_ocr_image",
                    message="Could not prepare the supplied image for OCR.",
                    model=self.model_tag,
                    details=type(exc).__name__,
                )
            )
        except httpx.TimeoutException as exc:
            logger.warning("Vision model OCR request timed out for %s", self.model_tag)
            return _failed_result(
                OCRFailure(
                    code="ollama_timeout",
                    message=f"Ollama OCR generation exceeded the {self._timeout:g}-second timeout.",
                    model=self.model_tag,
                    retryable=True,
                    details=type(exc).__name__,
                )
            )
        except httpx.HTTPError as exc:
            logger.warning("Vision model OCR request failed for %s (%s)", self.model_tag, type(exc).__name__)
            return _failed_result(
                OCRFailure(
                    code="ollama_connection_error",
                    message="Could not complete the local Ollama OCR request.",
                    model=self.model_tag,
                    retryable=True,
                    details=type(exc).__name__,
                )
            )
        except Exception as exc:
            logger.exception("Unexpected vision OCR failure for %s", self.model_tag)
            return _failed_result(
                OCRFailure(
                    code="ocr_internal_error",
                    message="An unexpected error prevented OCR from completing.",
                    model=self.model_tag,
                    details=type(exc).__name__,
                )
            )


def _load_and_validate_image(image: Image.Image | Path) -> Image.Image:
    if isinstance(image, Path):
        with Image.open(image) as opened:
            if opened.width <= 0 or opened.height <= 0 or opened.width * opened.height > OCR_MAX_IMAGE_PIXELS:
                raise ValueError(f"OCR image exceeds the {OCR_MAX_IMAGE_PIXELS}-pixel safety limit or is empty")
            pil_img = opened.copy()
    elif isinstance(image, Image.Image):
        if image.width <= 0 or image.height <= 0 or image.width * image.height > OCR_MAX_IMAGE_PIXELS:
            raise ValueError(f"OCR image exceeds the {OCR_MAX_IMAGE_PIXELS}-pixel safety limit or is empty")
        pil_img = image.copy()
    else:
        raise ValueError("OCR input must be a Pillow image or filesystem path")

    if pil_img.mode not in ("RGB", "L"):
        pil_img = pil_img.convert("RGB")
    return pil_img


def _response_detail(response: httpx.Response) -> str | None:
    try:
        data = response.json()
    except ValueError:
        detail = response.text.strip()
    else:
        if isinstance(data, dict):
            detail = str(data.get("error", data))
        else:
            detail = str(data)
    detail = " ".join(detail.split())
    return detail[:1000] or None


def _is_oom_response(response: httpx.Response) -> bool:
    if response.status_code < 500:
        return False
    detail = (_response_detail(response) or "").lower()
    return any(marker in detail for marker in ("out of memory", "out-of-memory", "failed to allocate", "cudamalloc failed"))


def _is_cuda_init_failure(response: httpx.Response) -> bool:
    if response.status_code < 500:
        return False
    detail = (_response_detail(response) or "").lower()
    return any(
        marker in detail
        for marker in (
            "cuda error",
            "shared object initialization failed",
            "llama-server process has terminated",
        )
    )


def _failed_result(failure: OCRFailure, engine: str = "vision_model_error") -> OCRResult:
    return OCRResult(text="", confidence=0.0, engine=engine, error=failure)
