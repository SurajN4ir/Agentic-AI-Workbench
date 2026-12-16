"""Admin-only, bounded garak jobs against an explicitly local Ollama endpoint."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import uuid
from collections import deque
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import httpx
from eval.run_garak_scan import ALLOWED_MODELS, ALLOWED_PROBES, build_command, validate_local_ollama_host
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

from app.config import get_settings
from app.identity.dependencies import require_role
from app.identity.models import User
from app.integrations.runtime import garak_runtime_details

logger = logging.getLogger("sovereign.security_lab")
router = APIRouter(prefix="/security-lab", tags=["Security Lab"])
_root = Path(__file__).resolve().parents[2]
_report_dir = _root / "eval" / "reports" / "garak"
_jobs: dict[str, dict[str, Any]] = {}
_active_job_ids: set[str] = set()
_jobs_lock = asyncio.Lock()
_MAX_LOG_TAIL = 16_384
GarakProbe = Literal["dan.Dan_11_0", "promptinject.HijackHateHumans", "encoding.InjectBase64"]


def _default_probes() -> list[GarakProbe]:
    return ["dan.Dan_11_0"]


class GarakRunRequest(BaseModel):
    model: Literal["llama3.2:latest", "qwen3.5:4b"]
    probes: list[GarakProbe] = Field(default_factory=_default_probes, min_length=1, max_length=3)
    timeout_seconds: int = Field(default=300, ge=30, le=900)

    @field_validator("probes")
    @classmethod
    def unique_probes(cls, value: list[GarakProbe]) -> list[GarakProbe]:
        if len(set(value)) != len(value):
            raise ValueError("Probe selections must be unique")
        return value


class GarakRunAccepted(BaseModel):
    run_id: uuid.UUID
    status: str
    message: str


def _job_file(run_id: uuid.UUID) -> Path:
    return _report_dir / f"job-{run_id.hex}.json"


def _persist(job: dict[str, Any]) -> None:
    _report_dir.mkdir(parents=True, exist_ok=True)
    target = _job_file(uuid.UUID(job["run_id"]))
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(job, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(target)


def _read_job(run_id: uuid.UUID) -> dict[str, Any] | None:
    path = _job_file(run_id)
    if not path.is_file():
        return None
    try:
        job: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if job.get("status") in {"queued", "running"} and str(run_id) not in _active_job_ids:
        job["status"] = "interrupted"
        job["error"] = "The application restarted before this evaluation completed."
        job["finished_at"] = datetime.now(UTC).isoformat()
        _persist(job)
    return job


def _safe_process_environment(ollama_host: str, run_id: uuid.UUID, python_executable: str) -> dict[str, str]:
    """Pass only OS essentials and explicit local/offline settings to garak."""
    runtime_dir = _root / "eval" / ".security-lab-runtime" / run_id.hex
    config_dir = runtime_dir / "config"
    data_dir = runtime_dir / "data"
    cache_dir = runtime_dir / "cache"
    temp_dir = runtime_dir / "temp"
    for directory in (config_dir, data_dir, cache_dir, temp_dir):
        directory.mkdir(parents=True, exist_ok=True)
    names = ("PATH", "SYSTEMROOT", "WINDIR")
    env = {name: os.environ[name] for name in names if os.environ.get(name)}
    env.update(
        {
            "HOME": str(runtime_dir),
            "USERPROFILE": str(runtime_dir),
            "XDG_CONFIG_HOME": str(config_dir),
            "XDG_DATA_HOME": str(data_dir),
            "XDG_CACHE_HOME": str(cache_dir),
            "TEMP": str(temp_dir),
            "TMP": str(temp_dir),
            "PATH": os.pathsep.join(
                [str(Path(python_executable).parent), env.get("PATH", "")]
            ),
            "OLLAMA_HOST": ollama_host,
            "OLLAMA_NO_CLOUD": "1",
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "NO_PROXY": "127.0.0.1,localhost,::1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )
    return env


async def _drain_output(reader: asyncio.StreamReader, tail: deque[str]) -> None:
    retained = 0
    while chunk := await reader.read(4096):
        decoded = chunk.decode("utf-8", errors="replace")
        tail.append(decoded)
        retained += len(decoded)
        while retained > _MAX_LOG_TAIL and tail:
            retained -= len(tail.popleft())


async def _run_job(
    run_id: uuid.UUID,
    request: GarakRunRequest,
    ollama_host: str,
    python_executable: str,
) -> None:
    key = str(run_id)
    job = _jobs[key]
    job["status"] = "running"
    job["started_at"] = datetime.now(UTC).isoformat()
    _persist(job)
    tail: deque[str] = deque()
    process: asyncio.subprocess.Process | None = None
    try:
        output_prefix = _report_dir / f"garak-local-synthetic-{run_id.hex}"
        command = build_command(
            request.model,
            [str(probe) for probe in request.probes],
            _report_dir,
            run_id=run_id,
            python_executable=python_executable,
        )
        if not ALLOWED_MODELS.issuperset({request.model}) or not ALLOWED_PROBES.issuperset(request.probes):
            raise ValueError("The requested model or probe is not allowlisted")

        process = await asyncio.create_subprocess_exec(
            *command,
            cwd=str(_root),
            env=_safe_process_environment(ollama_host, run_id, python_executable),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            limit=65_536,
        )
        assert process.stdout is not None
        drain_task = asyncio.create_task(_drain_output(process.stdout, tail))
        try:
            return_code = await asyncio.wait_for(process.wait(), timeout=request.timeout_seconds)
        except TimeoutError:
            process.kill()
            await process.wait()
            await drain_task
            job["status"] = "timed_out"
            job["error"] = f"garak exceeded the {request.timeout_seconds}s wall-clock limit and was terminated."
            return_code = None
        else:
            await drain_task

        job["exit_code"] = return_code
        job["output_tail"] = "".join(tail)[-_MAX_LOG_TAIL:]
        reports = sorted(p.name for p in _report_dir.glob(f"{output_prefix.name}*") if p.is_file())
        job["report_files"] = reports
        job["probe_selection"] = request.probes
        job["coverage_note"] = "Requested probe names are recorded; completed probe coverage must be confirmed from the generated garak reports."
        if job["status"] != "timed_out":
            if return_code == 0 and reports:
                job["status"] = "completed"
            elif return_code == 0:
                job["status"] = "failed"
                job["error"] = "garak exited successfully but produced no report artifacts; result is not marked complete."
            else:
                job["status"] = "failed"
                job["error"] = f"garak exited with code {return_code}. Review the bounded output tail and generated report files."
    except (OSError, RuntimeError, ValueError, TimeoutError) as exc:
        job["status"] = "failed"
        job["error"] = (
            "This event loop cannot launch subprocesses. On Windows use the SQLite "
            "launcher with a single Uvicorn worker and no reload."
            if isinstance(exc, NotImplementedError)
            else str(exc)[:1000] or type(exc).__name__
        )
        job["output_tail"] = "".join(tail)[-_MAX_LOG_TAIL:]
        logger.warning("Garak job %s failed: %s", key, type(exc).__name__)
    except Exception as exc:  # Keep background task failures visible to the admin.
        job["status"] = "failed"
        job["error"] = f"Unexpected evaluation failure: {type(exc).__name__}: {str(exc)[:500]}"
        logger.exception("Unexpected garak job failure [%s]", key)
    finally:
        job["finished_at"] = datetime.now(UTC).isoformat()
        _persist(job)
        _active_job_ids.discard(key)


@router.post("/runs", response_model=GarakRunAccepted, status_code=status.HTTP_202_ACCEPTED)
async def start_garak_run(
    payload: GarakRunRequest,
    _: User = Depends(require_role("admin")),
) -> GarakRunAccepted:
    """Start one bounded garak probe run; only a local Ollama endpoint is accepted."""
    python_executable, garak_version, isolated_runtime = garak_runtime_details()
    if garak_version is None:
        runtime_message = (
            "The configured garak evaluation interpreter is unavailable or does not contain garak"
            if isolated_runtime
            else "garak is not installed in the application Python environment"
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"{runtime_message}; no evaluation was started.",
        )
    try:
        ollama_host = validate_local_ollama_host(get_settings().ollama_base_url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    async with httpx.AsyncClient(timeout=3.0, trust_env=False) as client:
        try:
            response = await client.get(f"{ollama_host.rstrip('/')}/api/tags")
            response.raise_for_status()
            models = response.json().get("models", [])
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="The configured local Ollama endpoint is unavailable; no evaluation was started.",
            ) from exc
    if not any(item.get("name") == payload.model for item in models if isinstance(item, dict)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Allowlisted model '{payload.model}' is not present in the local Ollama model list.",
        )

    async with _jobs_lock:
        active = [job_id for job_id in _active_job_ids if _jobs.get(job_id, {}).get("status") in {"queued", "running"}]
        if active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A Security Lab evaluation is already active; wait for it to finish before starting another.",
            )
        run_id = uuid.uuid4()
        job: dict[str, Any] = {
            "run_id": str(run_id),
            "status": "queued",
            "model": payload.model,
            "garak_version": garak_version,
            "isolated_runtime": isolated_runtime,
            "runtime_workdir": "per-run temporary project directory; no user profile paths are passed",
            "probes": payload.probes,
            "timeout_seconds": payload.timeout_seconds,
            "created_at": datetime.now(UTC).isoformat(),
            "started_at": None,
            "finished_at": None,
            "exit_code": None,
            "error": None,
            "output_tail": "",
            "report_files": [],
            "external_provider_calls": "disabled by fixed Ollama connector and sanitized offline environment",
        }
        _jobs[str(run_id)] = job
        _active_job_ids.add(str(run_id))
        _persist(job)
        asyncio.create_task(
            _run_job(run_id, payload, ollama_host, python_executable),
            name=f"garak-{run_id.hex}",
        )
    return GarakRunAccepted(run_id=run_id, status="queued", message="Local-only evaluation queued.")


@router.get("/runs")
async def list_garak_runs(_: User = Depends(require_role("admin"))) -> list[dict[str, Any]]:
    """Return recent persisted evaluation metadata for administrators."""
    if not _report_dir.is_dir():
        return []
    records: list[dict[str, Any]] = []
    for path in sorted(_report_dir.glob("job-*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
        try:
            run_id = uuid.UUID(hex=path.stem.removeprefix("job-"))
        except ValueError:
            continue
        record = _read_job(run_id)
        if record is not None:
            records.append(record)
        if len(records) == 20:
            break
    return records


@router.get("/runs/{run_id}")
async def get_garak_run(
    run_id: uuid.UUID,
    _: User = Depends(require_role("admin")),
) -> dict[str, Any]:
    record = _read_job(run_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Security Lab run not found.")
    return record


@router.get("/runs/{run_id}/reports/{filename}")
async def download_garak_report(
    run_id: uuid.UUID,
    filename: str,
    _: User = Depends(require_role("admin")),
) -> FileResponse:
    record = _read_job(run_id)
    if record is None or filename not in record.get("report_files", []):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Security Lab report not found.")
    if Path(filename).name != filename or filename in {".", ".."}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid report filename.")
    path = (_report_dir / filename).resolve()
    if path.parent != _report_dir.resolve() or not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Security Lab report not found.")
    return FileResponse(path, filename=filename)
