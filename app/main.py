"""
app/main.py — Sovereign Workbench FastAPI Application Entry Point
=================================================================
Creates the FastAPI app with:
  - Structured JSON logging
  - Security headers middleware
  - CORS restricted to configured origins
  - Rate limiting via slowapi
  - Audit middleware (logs every request)
  - Health + readiness endpoints (no sensitive data exposed unauthenticated)
  - All API routers mounted under /api/v1
"""

import logging
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.agent.router import router as agent_router
from app.analytics.router import router as analytics_router
from app.approvals.router import router as approvals_router
from app.artifacts.router import router as artifacts_router
from app.assets.router import router as assets_router
from app.audit.router import router as audit_router
from app.benchmarks.router import router as benchmarks_router
from app.config import get_settings
from app.dashboard.router import router as dashboard_router
from app.database import check_database_health, engine, init_db
from app.identity.admin_router import router as admin_users_router
from app.identity.dependencies import get_current_user
from app.identity.router import router as auth_router
from app.integrations.router import router as integrations_router
from app.investigations.router import router as investigations_router
from app.knowledge.router import router as knowledge_router
from app.models.router import router as model_ops_router
from app.routing.router import router as routing_router
from app.security_lab.router import router as security_lab_router
from app.sessions.router import router as sessions_router
from app.tenancy.router import router as tenancy_router
from app.tools.router import router as tools_router

# ─── Logging setup ───────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("sovereign")

settings = get_settings()

# ─── Rate limiter ─────────────────────────────────────────────────────────────
limiter = Limiter(key_func=get_remote_address, default_limits=["200/minute"])


# ─── Lifespan (startup / shutdown) ───────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    logger.info("Sovereign Workbench starting up (env=%s)", settings.app_env)

    # Verify DB connectivity on startup — fail fast if misconfigured
    db_ok = await check_database_health()
    if not db_ok:
        if settings.app_env == "production":
            raise RuntimeError("Production database failed its startup check.")
        logger.error("Database health check failed on startup. Check database configuration.")
    else:
        try:
            await init_db()
            if settings.database_backend == "sqlite":
                # The local launcher uses one process. Jobs cannot outlive its event loop.
                from sqlalchemy import update

                from app.database import AsyncSessionLocal
                from app.knowledge.jobs import IngestionJob

                async with AsyncSessionLocal() as db:
                    await db.execute(update(IngestionJob).where(
                        IngestionJob.status.in_(["queued", "processing"])
                    ).values(status="failed", stage="Interrupted",
                             error_message="Service restarted during indexing. Upload the file again."))
                    await db.commit()
        except Exception as e:
            if settings.app_env == "production":
                raise
            logger.warning("Auto schema init notice: %s", e)

    if settings.strict_offline:
        logger.warning(
            "STRICT_OFFLINE is set, but this setting does not install an application-wide or host egress policy. "
            "Do not rely on it for network isolation; enforce and verify controls outside the application."
        )

    logger.info("Startup complete.")
    yield
    logger.info("Sovereign Workbench shutting down.")
    await engine.dispose()


# ─── App factory ─────────────────────────────────────────────────────────────
def create_app() -> FastAPI:
    app = FastAPI(
        title="Sovereign On-Premise Agentic AI Workbench",
        version="1.0.0-phase1",
        description="Secure, local-first agentic AI for confidential industrial workflows.",
        # Disable OpenAPI docs in production (avoids exposing schema externally)
        docs_url="/docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
        openapi_url="/openapi.json" if settings.debug else None,
        lifespan=lifespan,
    )

    # ─── Rate limiter ────────────────────────────────────────────────
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore[arg-type]

    # ─── CORS ────────────────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

    # ─── Security headers middleware ─────────────────────────────────
    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        response: Response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; "
            "connect-src 'self'; "
            "frame-ancestors 'none';"
        )
        if settings.app_env == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    # ─── Request timing middleware ────────────────────────────────────
    @app.middleware("http")
    async def add_request_timing(request: Request, call_next):  # type: ignore[no-untyped-def]
        start = time.perf_counter()
        response: Response = await call_next(request)
        duration_ms = (time.perf_counter() - start) * 1000
        response.headers["X-Response-Time-Ms"] = f"{duration_ms:.1f}"
        return response

    # ─── Routers ─────────────────────────────────────────────────────
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(routing_router, prefix="/api/v1")
    app.include_router(tools_router, prefix="/api/v1")
    app.include_router(knowledge_router, prefix="/api/v1")
    app.include_router(agent_router, prefix="/api/v1")
    app.include_router(artifacts_router, prefix="/api/v1")
    app.include_router(benchmarks_router, prefix="/api/v1")
    app.include_router(integrations_router, prefix="/api/v1")
    app.include_router(security_lab_router, prefix="/api/v1")
    app.include_router(audit_router, prefix="/api/v1")
    app.include_router(sessions_router, prefix="/api/v1")
    app.include_router(approvals_router, prefix="/api/v1")
    app.include_router(assets_router, prefix="/api/v1")
    app.include_router(analytics_router, prefix="/api/v1")
    app.include_router(investigations_router, prefix="/api/v1")
    app.include_router(dashboard_router, prefix="/api/v1")
    app.include_router(model_ops_router, prefix="/api/v1")
    app.include_router(admin_users_router, prefix="/api/v1")
    app.include_router(tenancy_router, prefix="/api/v1")



    # ─── Health endpoints ─────────────────────────────────────────────
    @app.get("/health", include_in_schema=False)
    async def health() -> dict[str, str]:
        """
        Basic liveness probe. Returns 200 if the process is running.
        Does NOT expose model names, service topology, or configuration.
        """
        return {"status": "ok"}

    @app.get("/ready", include_in_schema=False)
    async def ready() -> Response:
        """
        Readiness probe. Returns 200 only if the database is reachable.
        Returns 503 if the DB is down. Also probes local Ollama status.
        """
        db_ok = await check_database_health()
        ollama_ok = False
        try:
            import httpx
            async with httpx.AsyncClient(timeout=1.0) as client:
                res = await client.get(f"{get_settings().ollama_base_url}/api/tags")
                ollama_ok = (res.status_code == 200)
        except Exception:
            ollama_ok = False

        status_data = {
            "status": "ready" if db_ok else "not_ready",
            "database": "ok" if db_ok else "unreachable",
            "ollama": "ok" if ollama_ok else "unreachable",
        }
        if db_ok:
            return JSONResponse(status_data)
        return JSONResponse(
            status_data,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    @app.get("/api/v1/models/lifecycle", tags=["Models"])
    async def model_lifecycle_status(
        _user: Any = Depends(get_current_user),
    ) -> dict[str, Any]:
        """Returns GPU VRAM telemetry, loaded Ollama models (/api/ps), and active inference counts."""
        from app.models.lifecycle import get_model_lifecycle_manager

        mgr = get_model_lifecycle_manager()
        gpu = await mgr.get_gpu_memory()
        loaded = await mgr.list_loaded_models(get_settings().ollama_base_url)
        return {
            "gpu": {
                "total_mb": gpu.total_mb,
                "used_mb": gpu.used_mb,
                "free_mb": gpu.free_mb,
                "source": gpu.source,
            },
            "loaded_models": [
                {
                    "name": m.name,
                    "size_bytes": m.size_bytes,
                    "size_vram_bytes": m.size_vram_bytes,
                    "expires_at": m.expires_at,
                }
                for m in loaded
            ],
            "active_inference": mgr.active_models(),
            "single_heavy_model": mgr.single_heavy_model,
        }

    # ─── Mount Frontend Static Build (SPA) ───────────────────────────
    frontend_dist = Path("frontend/dist")
    if frontend_dist.exists() and (frontend_dist / "index.html").exists():
        if (frontend_dist / "assets").exists():
            app.mount("/assets", StaticFiles(directory=str(frontend_dist / "assets")), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str) -> Response:
            if full_path.startswith("api/") or full_path in ("health", "ready", "docs", "redoc", "openapi.json"):
                return JSONResponse({"detail": "Not Found"}, status_code=404)
            return FileResponse(frontend_dist / "index.html")

    return app


app = create_app()
