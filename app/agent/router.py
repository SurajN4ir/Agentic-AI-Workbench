"""
app/agent/router.py
===================
FastAPI endpoints for sovereign agent task execution and real-time SSE streaming.
Strictly requires authenticated session (Authorization: Bearer <token>) and enforces RBAC.
"""

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.agent.service import AgentService
from app.agent.state import AgentRunRequest, AgentRunResponse
from app.audit.service import emit_event
from app.database import get_db
from app.identity.dependencies import get_current_user
from app.identity.models import User
from app.models.registry import load_models_config

router = APIRouter(prefix="/agent", tags=["Agent Orchestration"])


_agent_service: AgentService | None = None
_active_stream_tasks: dict[tuple[str, str], asyncio.Task[Any]] = {}


class AgentCancelRequest(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=128)


def get_agent_service() -> AgentService:
    global _agent_service
    if _agent_service is None:
        _agent_service = AgentService()
    return _agent_service



@router.post(
    "/run",
    response_model=AgentRunResponse,
    status_code=status.HTTP_200_OK,
    summary="Execute bounded agent task workflow",
    description="Synchronously executes the ReAct LangGraph loop with tool dispatch and RBAC bounds.",
)
async def run_agent_task(
    request: AgentRunRequest,
    current_user: User = Depends(get_current_user),

    db: AsyncSession = Depends(get_db),
    service: AgentService = Depends(get_agent_service),
) -> AgentRunResponse:
    """Executes a bounded multi-step agent task."""
    try:
        return await service.run(request=request, user=current_user, db=db)
    except PermissionError as perm_err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(perm_err),
        ) from perm_err
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Agent execution failed. Check local model availability and retry.",
        ) from exc


@router.post(
    "/stream",
    summary="Stream agent reasoning and tool executions via SSE",
    description="Streams Server-Sent Events (SSE) representing agent thoughts, tool dispatches, and final response.",
)
async def stream_agent_task(
    request: AgentRunRequest,
    http_request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: AgentService = Depends(get_agent_service),
) -> EventSourceResponse:
    """Streams live thought traces, tool invocations, token deltas, and synthesized responses."""
    session_id = request.session_id or str(uuid.uuid4())
    scoped_request = request.model_copy(update={"session_id": session_id})
    task_key = (str(current_user.id), session_id)

    async def event_generator() -> AsyncIterator[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

        async def _pump() -> None:
            try:
                async for item in service.stream(request=scoped_request, user=current_user, db=db):
                    await queue.put(item)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                await queue.put({"event": "_exc", "error": exc})
            finally:
                await queue.put(None)

        prior = _active_stream_tasks.get(task_key)
        if prior and not prior.done():
            prior.cancel()

        pump_task = asyncio.create_task(_pump())
        _active_stream_tasks[task_key] = pump_task

        try:
            while True:
                if await http_request.is_disconnected():
                    pump_task.cancel()
                    break
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=0.25)
                except TimeoutError:
                    continue
                if item is None:
                    break
                if item.get("event") == "_exc":
                    exc = item["error"]
                    logging.getLogger(__name__).exception("Agent stream failed", exc_info=exc)
                    message = (
                        "Session access denied."
                        if isinstance(exc, PermissionError)
                        else "Agent stream interrupted. Check the service and retry."
                    )
                    yield {
                        "event": "error",
                        "data": json.dumps({"error": message}),
                    }
                    break
                yield {
                    "event": item["event"],
                    "data": json.dumps(item["data"]),
                }
        except asyncio.CancelledError:
            pump_task.cancel()
            raise
        finally:
            if _active_stream_tasks.get(task_key) is pump_task:
                _active_stream_tasks.pop(task_key, None)
            if not pump_task.done():
                pump_task.cancel()
                try:
                    await pump_task
                except asyncio.CancelledError:
                    logging.getLogger(__name__).debug("Cancelled agent pump task for session %s", session_id)
                except Exception as exc:
                    logging.getLogger(__name__).debug("Agent pump task cleanup exception: %s", exc)

    return EventSourceResponse(event_generator())


@router.post(
    "/cancel",
    response_model=dict[str, Any],
    summary="Cancel an active streaming agent execution for the current user's session",
)
async def cancel_agent_task(
    body: AgentCancelRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Terminates an active server-side agent stream task owned by the authenticated user."""
    task_key = (str(current_user.id), body.session_id)
    task = _active_stream_tasks.get(task_key)
    cancelled = False
    if task is not None and not task.done():
        task.cancel()
        cancelled = True
        try:
            await emit_event(
                db=db,
                event_type="agent_task_cancelled",
                user_id=str(current_user.id),
                resource_type="agent_task",
                resource_id=body.session_id,
                outcome="cancelled",
                detail={"session_id": body.session_id},
                summary=f"Cancelled active agent stream for session {body.session_id}",
            )
            await db.commit()
        except Exception:
            await db.rollback()
    return {"cancelled": cancelled, "session_id": body.session_id}


@router.get(
    "/models",
    response_model=dict[str, Any],
    summary="List configured local agent models and live Ollama models",
)
async def list_agent_models(
    current_user: User = Depends(get_current_user),
    service: AgentService = Depends(get_agent_service),
) -> dict[str, Any]:
    """Returns live installed Ollama models and configured role assignments."""
    cfg = load_models_config()
    installed: list[str] = []
    try:
        installed = await service.provider.list_models()
    except Exception:
        installed = []
    return {**cfg, "installed_models": installed}

