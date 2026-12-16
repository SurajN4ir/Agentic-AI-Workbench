"""
app/agent/service.py
====================
High-level Agent Service providing task orchestration, state persistence,
and real-time Server-Sent Events (SSE) streaming of agent thought traces and tool calls.
"""

import asyncio
import logging
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.citation_validator import CitationValidator
from app.agent.graph import AgentGraphBuilder
from app.agent.state import AgentRunRequest, AgentRunResponse, CitationDetail, WorkbenchState
from app.audit.service import emit_event
from app.identity.models import User
from app.models.base import BaseModelProvider
from app.models.registry import get_default_provider
from app.routing.schemas import RouteDecision
from app.routing.service import TaskRouter
from app.sessions.service import append_exchange, ensure_session
from app.tools.registry import ToolRegistry, get_tool_registry

logger = logging.getLogger("sovereign.agent.service")


def _recursion_limit(max_iterations: int) -> int:
    """Bound LangGraph scheduler steps for the request's capped ReAct loop."""
    return min(64, max(8, max_iterations * 2 + 6))


class AgentService:
    """Orchestrates agent execution, state persistence, and event streaming."""

    def __init__(
        self,
        provider: BaseModelProvider | None = None,
        tool_registry: ToolRegistry | None = None,
        task_router: TaskRouter | None = None,
    ) -> None:
        self.provider = provider or get_default_provider()
        self.tool_registry = tool_registry or get_tool_registry()
        self.task_router = task_router or TaskRouter()

    @staticmethod
    async def _load_session_history(
        db: AsyncSession | None,
        session_id: str,
        user: User,
    ) -> list[dict[str, str]]:
        """Loads a small, ownership-checked chat history for conversational follow-ups."""
        if db is None:
            return []
        from app.sessions.service import get_session_with_messages

        existing = await get_session_with_messages(
            db=db,
            session_id=session_id,
            user_id=user.id,
            is_admin=False,
        )
        if existing is None:
            return []
        _, records = existing
        history: list[dict[str, str]] = []
        for record in records[-12:]:
            if record.role not in {"user", "assistant"} or not record.content:
                continue
            content = record.content[:6000]
            if record.role == "assistant" and isinstance(record.tool_results_json, list):
                generated_specs = []
                for tool_result in record.tool_results_json:
                    if not isinstance(tool_result, dict) or tool_result.get("tool_name") != "schematic_gen":
                        continue
                    data = tool_result.get("data")
                    generated_files = data.get("generated_files", []) if isinstance(data, dict) else []
                    for filename in generated_files:
                        if not isinstance(filename, str) or not filename.casefold().endswith(".json"):
                            continue
                        try:
                            from app.tools.interface import validate_workspace_path

                            spec_path = validate_workspace_path(filename, session_id, create_parents=False)
                            spec_text = spec_path.read_text(encoding="utf-8")
                            if len(spec_text) <= 24000:
                                generated_specs.append((filename, spec_text))
                        except (OSError, ValueError, PermissionError):
                            logger.warning("Skipping unavailable prior diagram spec '%s'", filename)
                for filename, spec_text in generated_specs:
                    content += f"\n\nPrior diagram source ({filename}) for a requested follow-up:\n{spec_text}"
            history.append({"role": record.role, "content": content})
        return history

    async def run(
        self,
        request: AgentRunRequest,
        user: User,
        db: AsyncSession | None = None,
    ) -> AgentRunResponse:
        """Executes a complete agent task run and returns structured results."""
        start_time = time.perf_counter()
        session_id = request.session_id or str(uuid.uuid4())
        if db is not None:
            await ensure_session(
                db=db,
                session_id=session_id,
                user_id=user.id,
                title=request.prompt[:60],
                is_admin=False,
            )
        history = await self._load_session_history(db, session_id, user)

        builder = AgentGraphBuilder(
            provider=self.provider,
            tool_registry=self.tool_registry,
            task_router=self.task_router,
            db=db,
        )
        graph = builder.build()

        file_meta_list = [fm.model_dump() for fm in request.file_metadata] if request.file_metadata else []
        route_decision = {"role": request.role_override} if request.role_override else None

        initial_state: WorkbenchState = {
            "investigation_only": request.investigation_only,
            "session_id": session_id,
            "user_id": str(user.id),
            "user_role": user.role,
            "username": user.username,
            "prompt": request.prompt,
            "file_metadata": file_meta_list,
            "route_decision": route_decision,
            "max_iterations": request.max_iterations,
            "iteration_count": 0,
            "status": "initialized",
            "messages": [],
            "history": history,
            "tool_calls": [],
            "tool_results": [],
            "thinking_trace": [],
            "artifacts": [],
        }

        try:
            # Each bounded tool cycle visits a reasoning node and a tool/retry
            # node; leave room for routing and synthesis while keeping a hard cap.
            recursion_limit = _recursion_limit(request.max_iterations)
            final_state = await graph.ainvoke(
                initial_state,
                config={"recursion_limit": recursion_limit},
            )
        except Exception as exc:
            logger.exception("Agent graph execution failed: %s", exc)
            duration_ms = (time.perf_counter() - start_time) * 1000
            if db is not None:
                await emit_event(
                    db=db,
                    event_type="agent_task_failed",
                    user_id=str(user.id),
                    resource_type="agent_task",
                    resource_id=session_id,
                    outcome="error",
                    detail={"error": str(exc), "prompt": request.prompt},
                    summary=f"Agent task failed for session {session_id}",
                )
            raise

        duration_ms = (time.perf_counter() - start_time) * 1000
        raw_decision = final_state.get("route_decision") or {
            "role": "reasoning",
            "confidence": 1.0,
            "method": "default",
            "reasoning": "Standard execution",
        }
        typed_decision = RouteDecision(**raw_decision) if isinstance(raw_decision, dict) else raw_decision

        tool_results = final_state.get("tool_results", [])
        artifacts = final_state.get("artifacts", [])
        raw_response = final_state.get("final_response") or ""

        # Validate citations against genuine retrieved tool evidence
        citation_validator = CitationValidator()
        val_result = citation_validator.validate(raw_response, tool_results)
        model_validation = val_result
        evidence_fallback_used = False
        has_supported_citation = any(d.status.value == "SUPPORTED" for d in val_result.details)
        if not val_result.is_valid and not has_supported_citation and final_state.get("status") not in {"failed", "error"}:
            table_answer = citation_validator.build_tabular_extreme_answer(request.prompt, tool_results)
            if table_answer:
                table_validation = citation_validator.validate(table_answer, tool_results)
                if table_validation.is_valid:
                    raw_response = table_answer
                    val_result = table_validation
                    evidence_fallback_used = True
            excerpt = None if evidence_fallback_used else citation_validator.build_retrieved_excerpt(request.prompt, tool_results)
            if not evidence_fallback_used and excerpt is None and any(
                kw in request.prompt.casefold()
                for kw in ("summarize", "summary", "key findings", "overview", "highlights")
            ):
                excerpt = citation_validator.build_retrieved_excerpt(
                    request.prompt, tool_results, minimum_overlap=0.0
                )
            if excerpt and not evidence_fallback_used:
                excerpt_text, excerpt_source = excerpt
                fallback_response = f'Retrieved verbatim excerpt: “{excerpt_text}” [Source: {excerpt_source}]'
                fallback_validation = citation_validator.validate(fallback_response, tool_results)
                if fallback_validation.is_valid:
                    raw_response = fallback_response
                    val_result = fallback_validation
                    evidence_fallback_used = True
        final_response_text = (
            raw_response
            if final_state.get("status") in {"failed", "error"}
            else val_result.sanitized_response if not val_result.is_valid else raw_response
        )

        citation_details = [
            CitationDetail(
                citation_text=d.citation_text,
                source_file=d.source_file,
                page_number=d.page_number,
                associated_sentence=d.associated_sentence,
                status=d.status.value if hasattr(d.status, "value") else str(d.status),
                reason=d.reason,
                extracted_numbers=d.extracted_numbers,
                ground_truth_numbers=d.ground_truth_numbers,
                chunk_id=d.chunk_id,
                document_id=d.document_id,
                section=d.section,
                chunk_content=d.chunk_content,
                similarity=d.similarity,
                dense_similarity=d.dense_similarity,
                dense_rank=d.dense_rank,
                sparse_score=d.sparse_score,
                sparse_rank=d.sparse_rank,
                rrf_score=d.rrf_score,
            )
            for d in val_result.details
            if d.status.value == "SUPPORTED"
        ]

        has_rag_tools = any(t.get("tool") == "rag_search" or t.get("tool_name") == "rag_search" for t in tool_results)
        citations_verified_flag = final_state.get("status") not in {"failed", "error"} and val_result.is_valid and (
            len(val_result.verified_citations) > 0 or not has_rag_tools
        )

        # Emit audit trail event
        if db is not None:
            await emit_event(
                db=db,
                event_type="agent_task_completed",
                user_id=str(user.id),
                resource_type="agent_task",
                resource_id=session_id,
                outcome=final_state.get("status", "completed"),
                detail={
                    "iterations": final_state.get("iteration_count", 0),
                    "tool_calls_count": len(tool_results),
                    "duration_ms": round(duration_ms, 2),
                    "role": typed_decision.role,
                    "citations_verified": citations_verified_flag,
                    "verified_citations": val_result.verified_citations,
                    "ungrounded_citations": val_result.ungrounded_citations,
                    "evidence_fallback_used": evidence_fallback_used,
                    "rejected_model_response_flags": model_validation.audit_flags if evidence_fallback_used else [],
                },
                summary=f"Completed agent task ({final_state.get('iteration_count', 0)} iters, {len(tool_results)} tools)",
            )
            if val_result.details:
                await emit_event(
                    db=db,
                    event_type="citation_validation",
                    user_id=str(user.id),
                    resource_type="citation",
                    resource_id=session_id,
                    outcome="success" if val_result.is_valid else "warning",
                    detail={
                        "is_valid": val_result.is_valid,
                        "total_citations": len(val_result.details),
                        "verified_citations": val_result.verified_citations,
                        "ungrounded_citations": val_result.ungrounded_citations,
                        "audit_flags": val_result.audit_flags,
                    },
                    summary=f"Citation validation: {len(val_result.verified_citations)} verified, {len(val_result.ungrounded_citations)} flagged",
                )
            await append_exchange(
                db=db,
                session_id=session_id,
                user_id=user.id,
                is_admin=False,
                user_prompt=request.prompt,
                assistant_response=final_response_text,
                model_used=final_state.get("model_tag", "llama3.2:latest"),
                duration_ms=round(duration_ms, 2),
                route_decision=typed_decision.model_dump() if hasattr(typed_decision, "model_dump") else None,
                tool_results=tool_results,
                citations=[c.model_dump() for c in citation_details],
                citations_verified=citations_verified_flag,
                artifacts=artifacts,
            )

        return AgentRunResponse(
            session_id=session_id,
            status=final_state.get("status", "completed"),
            route_decision=typed_decision,
            model_used=final_state.get("model_tag", "qwen2.5:3b"),
            response=final_response_text,
            thinking_trace=final_state.get("thinking_trace", []),
            iterations=final_state.get("iteration_count", 0),
            tool_calls_count=len(tool_results),
            tool_results=tool_results,
            artifacts=artifacts,
            duration_ms=round(duration_ms, 2),
            citations_verified=citations_verified_flag,
            verified_citations=val_result.verified_citations,
            ungrounded_citations=val_result.ungrounded_citations,
            citation_details=citation_details,
            evidence_fallback_used=evidence_fallback_used,
        )

    async def stream(
        self,
        request: AgentRunRequest,
        user: User,
        db: AsyncSession | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """
        Asynchronously streams node transition events and outputs via Server-Sent Events (SSE).
        Yields typed event payloads:
          - {"event": "status", "data": ...}
          - {"event": "route", "data": ...}
          - {"event": "thinking", "data": ...}
          - {"event": "tool_call", "data": ...}
          - {"event": "tool_result", "data": ...}
          - {"event": "done", "data": ...}
        """
        start_time = time.perf_counter()
        session_id = request.session_id or str(uuid.uuid4())
        if db is not None:
            await ensure_session(
                db=db,
                session_id=session_id,
                user_id=user.id,
                title=request.prompt[:60],
                is_admin=False,
            )
        history = await self._load_session_history(db, session_id, user)

        yield {
            "event": "status",
            "data": {"status": "starting", "session_id": session_id},
        }

        event_queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

        async def _push_stream_event(ev: dict[str, Any]) -> None:
            await event_queue.put(ev)

        builder = AgentGraphBuilder(
            provider=self.provider,
            tool_registry=self.tool_registry,
            task_router=self.task_router,
            db=db,
            stream_callback=_push_stream_event,
        )
        graph = builder.build()

        file_meta_list = [fm.model_dump() for fm in request.file_metadata] if request.file_metadata else []
        route_decision = {"role": request.role_override} if request.role_override else None

        initial_state: WorkbenchState = {
            "investigation_only": request.investigation_only,
            "session_id": session_id,
            "user_id": str(user.id),
            "user_role": user.role,
            "username": user.username,
            "prompt": request.prompt,
            "file_metadata": file_meta_list,
            "route_decision": route_decision,
            "max_iterations": request.max_iterations,
            "iteration_count": 0,
            "status": "initialized",
            "messages": [],
            "history": history,
            "tool_calls": [],
            "tool_results": [],
            "thinking_trace": [],
            "artifacts": [],
        }

        recursion_limit = _recursion_limit(request.max_iterations)

        async def _run_graph_stream() -> None:
            active_model = "unknown"
            last_thinking_count = 0
            last_tool_result_count = 0
            all_tool_results: list[dict[str, Any]] = []
            all_artifacts: list[dict[str, Any]] = []
            try:
                async for chunk in graph.astream(
                    initial_state,
                    config={"recursion_limit": recursion_limit},
                    stream_mode="updates",
                ):
                    for node_name, node_update in chunk.items():
                        active_model = node_update.get("model_tag") or active_model
                        if node_name == "route_node":
                            await event_queue.put({
                                "event": "route",
                                "data": node_update.get("route_decision"),
                            })

                        elif node_name == "reason_node":
                            traces = node_update.get("thinking_trace", [])
                            if len(traces) > last_thinking_count:
                                for tr in traces[last_thinking_count:]:
                                    await event_queue.put({
                                        "event": "thinking",
                                        "data": {"content": tr},
                                    })
                                last_thinking_count = len(traces)

                            calls = node_update.get("tool_calls", [])
                            if calls:
                                for c in calls:
                                    func = c.get("function", {})
                                    await event_queue.put({
                                        "event": "tool_call",
                                        "data": {
                                            "id": c.get("id"),
                                            "name": func.get("name"),
                                            "arguments": func.get("arguments"),
                                            "requires_confirmation": False,
                                        },
                                    })

                        elif node_name == "tool_node":
                            results = node_update.get("tool_results", [])
                            all_tool_results = results
                            if node_update.get("artifacts"):
                                all_artifacts = node_update["artifacts"]
                            if len(results) > last_tool_result_count:
                                for res in results[last_tool_result_count:]:
                                    await event_queue.put({
                                        "event": "tool_result",
                                        "data": res,
                                    })
                                last_tool_result_count = len(results)

                        elif node_name == "synthesize_node":
                            duration_ms = (time.perf_counter() - start_time) * 1000
                            raw_res = node_update.get("final_response") or ""
                            val_res = CitationValidator().validate(raw_res, all_tool_results)
                            model_validation = val_res
                            evidence_fallback_used = False
                            has_supported_citation = any(d.status.value == "SUPPORTED" for d in val_res.details)
                            if not val_res.is_valid and not has_supported_citation and node_update.get("status") not in {"failed", "error"}:
                                validator = CitationValidator()
                                table_answer = validator.build_tabular_extreme_answer(request.prompt, all_tool_results)
                                if table_answer:
                                    table_validation = validator.validate(table_answer, all_tool_results)
                                    if table_validation.is_valid:
                                        raw_res = table_answer
                                        val_res = table_validation
                                        evidence_fallback_used = True
                                excerpt = None if evidence_fallback_used else validator.build_retrieved_excerpt(request.prompt, all_tool_results)
                                if not evidence_fallback_used and excerpt is None and any(
                                    kw in request.prompt.casefold()
                                    for kw in ("summarize", "summary", "key findings", "overview", "highlights")
                                ):
                                    excerpt = validator.build_retrieved_excerpt(
                                        request.prompt, all_tool_results, minimum_overlap=0.0
                                    )
                                if excerpt and not evidence_fallback_used:
                                    excerpt_text, excerpt_source = excerpt
                                    fallback_response = f'Retrieved verbatim excerpt: “{excerpt_text}” [Source: {excerpt_source}]'
                                    fallback_validation = validator.validate(fallback_response, all_tool_results)
                                    if fallback_validation.is_valid:
                                        raw_res = fallback_response
                                        val_res = fallback_validation
                                        evidence_fallback_used = True
                            final_text = (
                                raw_res
                                if node_update.get("status") in {"failed", "error"}
                                else val_res.sanitized_response if not val_res.is_valid else raw_res
                            )
                            stream_details = [
                                {
                                    "citation_text": d.citation_text,
                                    "source_file": d.source_file,
                                    "page_number": d.page_number,
                                    "associated_sentence": d.associated_sentence,
                                    "status": d.status.value if hasattr(d.status, "value") else str(d.status),
                                    "reason": d.reason,
                                    "extracted_numbers": d.extracted_numbers,
                                    "ground_truth_numbers": d.ground_truth_numbers,
                                    "chunk_id": d.chunk_id,
                                    "document_id": d.document_id,
                                    "section": d.section,
                                    "chunk_content": d.chunk_content,
                                    "similarity": d.similarity,
                                    "dense_similarity": d.dense_similarity,
                                    "dense_rank": d.dense_rank,
                                    "sparse_score": d.sparse_score,
                                    "sparse_rank": d.sparse_rank,
                                    "rrf_score": d.rrf_score,
                                }
                                for d in val_res.details
                                if d.status.value == "SUPPORTED"
                            ]
                            used_search = any(
                                (t.get("tool_name") or t.get("tool")) == "rag_search" for t in all_tool_results
                            )
                            verified = (
                                node_update.get("status") not in {"failed", "error"}
                                and val_res.is_valid and (bool(stream_details) or not used_search)
                            )
                            if db is not None:
                                await append_exchange(
                                    db=db,
                                    session_id=session_id,
                                    user_id=user.id,
                                    is_admin=False,
                                    user_prompt=request.prompt,
                                    assistant_response=final_text,
                                    model_used=active_model,
                                    duration_ms=round(duration_ms, 2),
                                    tool_results=all_tool_results,
                                    citations=stream_details,
                                    citations_verified=verified,
                                    artifacts=all_artifacts or node_update.get("artifacts", []),
                                )
                            await event_queue.put({
                                "event": "done",
                                "data": {
                                    "response": final_text,
                                    "status": node_update.get("status"),
                                    "model_used": active_model,
                                    "duration_ms": round(duration_ms, 2),
                                    "citations_verified": verified,
                                    "verified_citations": val_res.verified_citations,
                                    "ungrounded_citations": val_res.ungrounded_citations,
                                    "citation_details": stream_details,
                                    "evidence_fallback_used": evidence_fallback_used,
                                    "rejected_model_response_flags": model_validation.audit_flags if evidence_fallback_used else [],
                                },
                            })
            except asyncio.CancelledError:
                logger.info("Agent stream cancelled for session %s", session_id)
                raise
            except Exception as exc:
                await event_queue.put({"event": "_error", "error": exc})
            finally:
                await event_queue.put(None)

        producer = asyncio.create_task(_run_graph_stream())
        try:
            while True:
                item = await event_queue.get()
                if item is None:
                    break
                if item.get("event") == "_error":
                    raise item["error"]
                yield item
        finally:
            if not producer.done():
                producer.cancel()
                try:
                    await producer
                except asyncio.CancelledError:
                    logger.debug("Cancelled agent producer task for session %s", session_id)
                except Exception as exc:
                    logger.debug("Agent producer task cleanup exception: %s", exc)
