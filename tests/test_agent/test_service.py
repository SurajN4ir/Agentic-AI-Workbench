"""
tests/test_agent/test_service.py
================================
Unit tests for AgentService run and SSE stream orchestration.
"""

from unittest.mock import AsyncMock, patch

import pytest
from app.agent.service import AgentService
from app.agent.state import AgentRunRequest
from app.identity.models import User
from sqlalchemy.ext.asyncio import AsyncSession

from tests.test_agent.test_graph import MockDirectProvider, MockMathToolProvider


def test_langgraph_recursion_limit_respects_iteration_bound() -> None:
    from app.agent.service import _recursion_limit

    assert _recursion_limit(1) == 8
    assert _recursion_limit(8) == 22
    assert _recursion_limit(15) == 36


@pytest.mark.asyncio
async def test_agent_service_run_direct(db_session: AsyncSession, test_user: User):
    """Verifies AgentService.run produces valid AgentRunResponse and audit event."""
    provider = MockDirectProvider()
    service = AgentService(provider=provider)

    req = AgentRunRequest(prompt="Summarize system stability parameters")
    resp = await service.run(request=req, user=test_user, db=db_session)

    assert resp.status == "completed"
    assert resp.response == "Direct reasoning response without tool usage."
    assert resp.iterations == 0
    assert resp.duration_ms > 0
    assert resp.model_used in ("llama3.2:latest", "qwen2.5:3b")
    assert resp.route_decision.role in ("reasoning", "coding")


@pytest.mark.asyncio
async def test_agent_service_run_with_tools(db_session: AsyncSession, test_user: User):
    """Verifies AgentService.run produces tool results and increments iterations."""
    provider = MockMathToolProvider()
    service = AgentService(provider=provider)

    req = AgentRunRequest(prompt="Solve 2*x - 10 = 0", max_iterations=5)
    resp = await service.run(request=req, user=test_user, db=db_session)

    assert resp.status == "completed"
    assert "x = 5" in resp.response
    assert resp.iterations == 1
    assert resp.tool_calls_count == 1
    assert len(resp.tool_results) == 1
    assert resp.tool_results[0]["tool_name"] == "math_eval"


@pytest.mark.asyncio
async def test_agent_service_stream_events(db_session: AsyncSession, test_user: User):
    """Verifies that AgentService.stream yields typed SSE events in proper sequence."""
    provider = MockMathToolProvider()
    service = AgentService(provider=provider)

    req = AgentRunRequest(prompt="Calculate the root of 2*x - 10 = 0")
    events = []

    async for event in service.stream(request=req, user=test_user, db=db_session):
        events.append(event)

    event_types = [e["event"] for e in events]
    assert "status" in event_types
    assert "route" in event_types
    assert "thinking" in event_types
    assert "tool_call" in event_types
    assert "tool_result" in event_types
    assert "done" in event_types

    # Find the done event and verify data
    done_event = next(e for e in events if e["event"] == "done")
    assert "x = 5" in done_event["data"]["response"]
    assert done_event["data"]["status"] == "completed"


@pytest.mark.asyncio
async def test_agent_service_citation_inspector_provenance(db_session: AsyncSession, test_user: User):
    """Verifies that RAG search results populate rich CitationDetail provenance in AgentRunResponse."""
    from app.models.base import BaseModelProvider
    from app.models.schemas import ChatMessage, ChatResponse, EmbeddingResponse, ModelResponse
    from app.tools.registry import ToolResult, ToolStatus

    class MockRagModelProvider(BaseModelProvider):
        def __init__(self):
            self.step = 0

        async def generate(self, model, prompt, system=None, options=None):
            return ModelResponse(content="Done", model=model)

        async def stream(self, model, prompt, system=None, options=None):
            yield "Done"

        async def chat(self, model, messages, tools=None, options=None):
            self.step += 1
            if self.step == 1:
                return ChatResponse(
                    message=ChatMessage(
                        role="assistant",
                        content="",
                        tool_calls=[
                            {
                                "id": "call_rag_1",
                                "function": {
                                    "name": "rag_search",
                                    "arguments": {"query": "turbine operating temperature"},
                                },
                            }
                        ],
                    ),
                    model=model,
                )
            return ChatResponse(
                message=ChatMessage(
                    role="assistant",
                    content="The turbine operating temperature limit is 1250 C [Source 1: turbine_specs.docx | Page 3 | SPECS].",
                ),
                model=model,
            )

        async def stream_chat(self, model, messages, tools=None, options=None):
            yield {}

        async def embed(self, model, texts):
            return EmbeddingResponse(embeddings=[[0.1] * 768 for _ in texts], model=model, dimension=768)

        async def list_models(self):
            return ["qwen2.5:3b"]

        async def health_check(self):
            return True

    provider = MockRagModelProvider()
    service = AgentService(provider=provider)

    mock_chunk_id = "11111111-2222-3333-4444-555555555555"
    mock_doc_id = "99999999-8888-7777-6666-555555555555"
    rag_tool_result = ToolResult(
        status=ToolStatus.SUCCESS,
        output="[Source 1: turbine_specs.docx | Page 3 | SPECS] (Similarity: 0.92)\nContinuous operating temperature limit is 1250 C.",
        data={
            "results": [
                {
                    "source": "turbine_specs.docx",
                    "page": 3,
                    "similarity": 0.92,
                    "section": "SPECS",
                    "content": "Continuous operating temperature limit is 1250 C.",
                    "citation": "[Source 1: turbine_specs.docx | Page 3 | SPECS] (Similarity: 0.92)",
                    "chunk_id": mock_chunk_id,
                    "document_id": mock_doc_id,
                    "dense_similarity": 0.91,
                    "dense_rank": 1,
                    "sparse_score": 14.5,
                    "sparse_rank": 1,
                    "rrf_score": 0.032,
                    "metadata": {"section_type": "specs"},
                }
            ],
            "count": 1,
        },
    )

    with patch.object(service.tool_registry, "execute_tool", new_callable=AsyncMock) as mock_exec:
        mock_exec.return_value = rag_tool_result

        req = AgentRunRequest(prompt="What is the turbine operating temperature?", max_iterations=3)
        resp = await service.run(request=req, user=test_user, db=db_session)

        assert resp.status == "completed"
        assert resp.citations_verified is True
        assert "turbine_specs.docx" in resp.verified_citations
        assert len(resp.citation_details) == 1

        detail = resp.citation_details[0]
        assert detail.source_file == "turbine_specs.docx"
        assert detail.page_number == 3
        assert detail.status == "SUPPORTED"
        assert detail.chunk_id == mock_chunk_id
        assert detail.document_id == mock_doc_id
        assert detail.section == "SPECS"
        assert "1250" in detail.ground_truth_numbers
        assert "1250" in detail.extracted_numbers
        assert detail.dense_similarity == 0.91
        assert detail.sparse_score == 14.5
        assert detail.rrf_score == 0.032
        assert "1250 C" in (detail.chunk_content or "")


@pytest.mark.asyncio
async def test_agent_service_sanitizes_fabricated_citation_from_empty_rag(
    test_user: User,
):
    from app.routing.schemas import RouteDecision

    raw_response = (
        "I could not find information for tank T-9999, but see the "
        "Cryogenic Tank Operating Manual [Source: Cryogenic_Tank_Operating_Manual.pdf]."
    )

    class StubGraph:
        async def ainvoke(self, state, config=None):
            assert config == {"recursion_limit": 22}
            return {
                **state,
                "status": "completed",
                "model_tag": "test-model",
                "route_decision": RouteDecision(
                    role="reasoning",
                    confidence=1.0,
                    method="keyword",
                    reasoning="unit test",
                ).model_dump(),
                "final_response": raw_response,
                "tool_results": [
                    {
                        "tool_name": "rag_search",
                        "status": "success",
                        "data": {"results": []},
                        "output": "No matching knowledge base documents found.",
                    }
                ],
                "artifacts": [],
            }

    service = AgentService(provider=MockDirectProvider())
    with patch("app.agent.service.AgentGraphBuilder.build", return_value=StubGraph()):
        response = await service.run(
            AgentRunRequest(prompt="Find the T-9999 maintenance schedule in internal documents."),
            user=test_user,
        )

    assert "could not find relevant information in the internal knowledge base" in response.response.casefold()
    assert "Cryogenic_Tank_Operating_Manual.pdf" not in response.response
    assert response.citations_verified is False
    assert response.verified_citations == []
    assert response.citation_details == []
    assert response.ungrounded_citations
    assert response.evidence_fallback_used is False


@pytest.mark.asyncio
async def test_agent_service_uses_verified_excerpt_when_model_citation_fails(test_user: User):
    from app.routing.schemas import RouteDecision

    class StubGraph:
        async def ainvoke(self, state, config=None):
            assert config == {"recursion_limit": 22}
            return {
                **state,
                "status": "completed",
                "model_tag": "test-model",
                "route_decision": RouteDecision(
                    role="reasoning",
                    confidence=1.0,
                    method="keyword",
                    reasoning="unit test",
                ).model_dump(),
                "final_response": "The maximum cooling jacket temperature is 78.5 C [Source: invented_manual.pdf].",
                "tool_results": [{
                    "tool_name": "rag_search",
                    "status": "success",
                    "data": {"results": [{
                        "source": "reactor_cooling_standard.txt",
                        "page": None,
                        "similarity": 0.88,
                        "content": (
                            "Standard RS-88: Maximum allowable cooling jacket temperature on reactor R-101 is "
                            "78.5 degrees Celsius."
                        ),
                        "chunk_id": "chunk-123",
                        "document_id": "doc-123",
                    }]},
                }],
                "artifacts": [],
            }

    service = AgentService(provider=MockDirectProvider())
    with patch("app.agent.service.AgentGraphBuilder.build", return_value=StubGraph()):
        response = await service.run(
            AgentRunRequest(
                prompt="Search for the maximum allowable cooling jacket temperature on reactor R-101 and cite it."
            ),
            user=test_user,
        )

    assert response.evidence_fallback_used is True
    assert response.citations_verified is True
    assert response.verified_citations == ["reactor_cooling_standard.txt"]
    assert response.citation_details[0].status == "SUPPORTED"
    assert "78.5 degrees Celsius" in response.response
    assert "invented_manual.pdf" not in response.response


@pytest.mark.asyncio
async def test_failed_agent_run_does_not_replace_error_with_retrieved_excerpt(test_user: User):
    from app.routing.schemas import RouteDecision

    class StubGraph:
        async def ainvoke(self, state, config=None):
            return {
                **state,
                "status": "failed",
                "model_tag": "test-model",
                "route_decision": RouteDecision(
                    role="reasoning",
                    confidence=1.0,
                    method="keyword",
                    reasoning="unit test",
                ).model_dump(),
                "final_response": "I couldn't answer because code_sandbox failed: pandas is unavailable.",
                "tool_results": [
                    {
                        "tool_name": "rag_search",
                        "status": "success",
                        "output": "[Source 1: northstar.csv] pressure_psi max 145.2 PSI",
                        "data": {
                            "results": [{
                                "source": "northstar.csv",
                                "content": "pressure_psi max 145.2 PSI",
                                "citation": "[Source 1: northstar.csv]",
                            }],
                            "count": 1,
                        },
                    },
                    {
                        "tool_name": "code_sandbox",
                        "status": "error",
                        "error": "pandas is unavailable",
                    },
                ],
                "artifacts": [],
            }

    service = AgentService(provider=MockDirectProvider())
    with patch("app.agent.service.AgentGraphBuilder.build", return_value=StubGraph()):
        response = await service.run(
            AgentRunRequest(prompt="Summarize telemetry and analyze operational risk."),
            user=test_user,
        )

    assert response.status == "failed"
    assert "code_sandbox failed" in response.response
    assert "Retrieved verbatim excerpt" not in response.response
    assert response.evidence_fallback_used is False
    assert response.citations_verified is False
    assert response.verified_citations == []


@pytest.mark.asyncio
async def test_agent_service_streams_tokens_and_strips_think_tags(db_session: AsyncSession, test_user: User):
    """Verifies progressive token streaming from stream_chat without leaking <think> blocks."""
    from app.models.base import BaseModelProvider
    from app.models.schemas import ChatMessage, ChatResponse, EmbeddingResponse, ModelResponse

    class TokenStreamingProvider(BaseModelProvider):
        async def generate(self, model, prompt, system=None, options=None):
            return ModelResponse(content="ok", model=model)

        async def stream(self, model, prompt, system=None, options=None):
            yield "ok"

        async def chat(self, model, messages, tools=None, options=None):
            return ChatResponse(message=ChatMessage(role="assistant", content="fallback"), model=model)

        async def stream_chat(self, model, messages, tools=None, options=None):
            for chunk in [
                {"model": model, "message": {"role": "assistant", "content": "<think>internal "}},
                {"model": model, "message": {"role": "assistant", "content": "note</think>Hello "}},
                {"model": model, "message": {"role": "assistant", "content": "world!"}, "done": True, "total_duration": 10_000_000},
            ]:
                yield chunk

        async def embed(self, model, texts):
            return EmbeddingResponse(embeddings=[[0.1] * 384 for _ in texts], model=model, dimension=384)

        async def list_models(self):
            return ["llama3.2:latest"]

        async def health_check(self):
            return True

    service = AgentService(provider=TokenStreamingProvider())
    events = []
    async for ev in service.stream(
        request=AgentRunRequest(prompt="Say hello"),
        user=test_user,
        db=db_session,
    ):
        events.append(ev)

    tokens = [e["data"]["delta"] for e in events if e["event"] == "token"]
    assert "".join(tokens) == "Hello world!"
    assert "<think>" not in "".join(tokens)
    done_ev = next(e for e in events if e["event"] == "done")
    assert done_ev["data"]["response"] == "Hello world!"


@pytest.mark.asyncio
async def test_agent_cancel_endpoint_is_user_scoped(
    client,
    db_session: AsyncSession,
    test_user: User,
    admin_user: User,
):
    """Verifies POST /api/v1/agent/cancel cancels only the owning user's active task."""
    import asyncio

    from app.agent.router import _active_stream_tasks

    from tests.conftest import auth_headers

    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def _slow_task():
        started.set()
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    sid = "sess_cancel_test_1"
    task = asyncio.create_task(_slow_task())
    _active_stream_tasks[(str(test_user.id), sid)] = task
    await started.wait()

    try:
        # Another user cannot cancel test_user's task
        other_resp = await client.post(
            "/api/v1/agent/cancel",
            json={"session_id": sid},
            headers=auth_headers(admin_user),
        )
        assert other_resp.status_code == 200
        assert other_resp.json()["cancelled"] is False
        assert not task.done()

        # Owner cancels their active task
        owner_resp = await client.post(
            "/api/v1/agent/cancel",
            json={"session_id": sid},
            headers=auth_headers(test_user),
        )
        assert owner_resp.status_code == 200
        assert owner_resp.json()["cancelled"] is True
        await asyncio.wait_for(cancelled.wait(), timeout=2.0)
    finally:
        _active_stream_tasks.pop((str(test_user.id), sid), None)
        if not task.done():
            task.cancel()


@pytest.mark.asyncio
async def test_general_question_on_empty_kb_omits_rag_and_citation_directive(
    db_session: AsyncSession,
    test_user: User,
):
    """General questions with 0 indexed docs should not push rag_search or [Source: ...] fabrication."""
    from app.agent.citation_validator import CitationValidator
    from app.agent.graph import AgentGraphBuilder
    from app.models.base import BaseModelProvider
    from app.models.schemas import ChatMessage, ChatResponse, EmbeddingResponse, ModelResponse

    captured: dict[str, object] = {}

    class CapturingProvider(BaseModelProvider):
        async def generate(self, model, prompt, system=None, options=None):
            return ModelResponse(content="ok", model=model)

        async def stream(self, model, prompt, system=None, options=None):
            yield "ok"

        async def chat(self, model, messages, tools=None, options=None):
            captured["messages"] = messages
            captured["tools"] = tools or []
            return ChatResponse(
                message=ChatMessage(role="assistant", content="Security depends on deployment controls."),
                model=model,
            )

        async def stream_chat(self, model, messages, tools=None, options=None):
            yield {}

        async def embed(self, model, texts):
            return EmbeddingResponse(embeddings=[[0.1] * 384 for _ in texts], model=model, dimension=384)

        async def list_models(self):
            return ["llama3.2:latest"]

        async def health_check(self):
            return True

    builder = AgentGraphBuilder(provider=CapturingProvider(), db=db_session)
    state = await builder.route_node({"prompt": "is this safe and secure?", "user_id": str(test_user.id)})
    assert "cite every factual sentence using [Source: filename.ext]" not in state["messages"][0]["content"]
    await builder.reason_node(state)
    tool_names = {t["function"]["name"] for t in captured["tools"]}  # type: ignore[index]
    assert "rag_search" not in tool_names

    res = CitationValidator().validate(
        "Fake [Source: missing.txt].",
        [{"tool_name": "rag_search", "status": "success", "data": {"results": []}}],
    )
    assert "> [!CAUTION]\n> **Ungrounded Citation & Evidence Warning**" in res.sanitized_response
    assert "\n> Remaining statements" in res.sanitized_response

