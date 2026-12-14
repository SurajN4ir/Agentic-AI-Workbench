"""Administrator-visible status for opt-in local integrations."""

from __future__ import annotations

import importlib.metadata
import importlib.util
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends

from app.config import get_settings
from app.identity.dependencies import require_role
from app.identity.models import User
from app.integrations.runtime import garak_runtime_details

router = APIRouter(prefix="/integrations", tags=["Integration Settings"])


def _installed_version(distribution: str) -> str | None:
    try:
        return importlib.metadata.version(distribution)
    except importlib.metadata.PackageNotFoundError:
        return None


def _configured_directory(value: str | None) -> bool:
    return bool(value and Path(value).expanduser().is_dir())


@router.get("/status")
async def integration_status(
    current_user: User = Depends(require_role("admin")),
) -> dict[str, Any]:
    """Return active configuration and local runtime readiness without opening data stores."""
    settings = get_settings()
    docling_version = _installed_version("docling")
    paddle_version = _installed_version("paddleocr")
    paddle_runtime = _installed_version("paddlepaddle")
    qdrant_version = _installed_version("qdrant-client")
    _garak_executable, garak_version, garak_isolated_runtime = garak_runtime_details(settings)
    langgraph_version = _installed_version("langgraph")
    docling_assets_exist = _configured_directory(settings.docling_artifacts_path)
    paddle_detection_exists = _configured_directory(settings.paddleocr_detection_model_dir)
    paddle_recognition_exists = _configured_directory(settings.paddleocr_recognition_model_dir)

    return {
        "configuration_source": "process environment / .env; changes require a service restart",
        "integrations": {
            "docling": {
                "selected": settings.document_parser_backend == "docling",
                "configured_backend": settings.document_parser_backend,
                "installed_version": docling_version,
                "pdf_artifacts_directory_present": docling_assets_exist,
                "ready_for_pdf": bool(docling_version and docling_assets_exist),
            },
            "paddleocr": {
                "selected": settings.ocr_engine == "paddleocr",
                "configured_engine": settings.ocr_engine,
                "installed_version": paddle_version,
                "paddle_runtime_version": paddle_runtime,
                "detection_model_directory_present": paddle_detection_exists,
                "recognition_model_directory_present": paddle_recognition_exists,
                "ready": bool(paddle_version and paddle_runtime and paddle_detection_exists and paddle_recognition_exists),
            },
            "qdrant": {
                "enabled": settings.qdrant_enabled,
                "mode": settings.qdrant_mode,
                "installed_version": qdrant_version,
                "ready": bool(qdrant_version and settings.qdrant_enabled),
                "sql_remains_authoritative": True,
            },
            "garak": {
                "installed_version": garak_version,
                "ready": garak_version is not None,
                "isolated_runtime_configured": garak_isolated_runtime,
                "allowed_models": ["llama3.2:latest", "qwen3.5:4b"],
                "allowed_probes": ["dan.Dan_11_0", "promptinject.HijackHateHumans", "encoding.InjectBase64"],
                "external_providers_enabled": False,
            },
            "langgraph": {
                "installed_version": langgraph_version,
                "ready": langgraph_version is not None,
                "recursion_limit_is_bounded": True,
            },
        },
        "network_isolation_verified": False,
        "runtime_sandbox_verified": False,
    }
