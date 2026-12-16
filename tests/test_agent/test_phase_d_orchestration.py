"""
tests/test_agent/test_phase_d_orchestration.py
==============================================
Phase D verification tests:
  - Multi-intent execution plan propagated into WorkbenchState & system prompt
  - Bounded 1-shot citation self-correction in synthesize_node without bypassing CitationValidator
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
from app.agent.graph import AgentGraphBuilder
from app.models.schemas import ChatMessage, ChatResponse
from app.routing.service import TaskRouter
from app.tools.registry import ToolRegistry


@pytest.mark.asyncio
async def test_investigation_tools_are_read_only_even_for_admin():
    provider = MagicMock()
    provider.chat = AsyncMock(return_value=ChatResponse(
        message=ChatMessage(role="assistant", content="Review needed."), model="llama3.2:latest",
    ))
    builder = AgentGraphBuilder(provider=provider, tool_registry=ToolRegistry())
    await builder.reason_node({"investigation_only": True, "user_role": "admin", "prompt": "Compare readings"})
    tools = provider.chat.await_args.kwargs["tools"]
    assert {schema["function"]["name"] for schema in tools} == {"rag_search"}
    with pytest.raises(PermissionError, match="Investigation mode"):
        await builder.tool_node({
            "investigation_only": True, "user_role": "admin",
            "tool_calls": [{"function": {"name": "doc_gen", "arguments": {}}}],
        })


@pytest.mark.asyncio
async def test_phase_d_plan_propagation_and_bounded_citation_correction():
    provider = MagicMock()
    provider.chat = AsyncMock(
        return_value=ChatResponse(
            message=ChatMessage(
                role="assistant",
                content="The motor ID is M-204 and the temperature is 112.5 C [Source: motor_gauge.png].",
            ),
            model="llama3.2:latest",
        )
    )
    builder = AgentGraphBuilder(
        provider=provider,
        tool_registry=ToolRegistry(),
        task_router=TaskRouter(),
    )

    state = await builder.route_node(
        {
            "session_id": "sess_pd_1",
            "user_id": "u1",
            "user_role": "user",
            "prompt": "Analyze this image, search specifications, and calculate power requirements.",
            "file_metadata": [{"filename": "motor.png", "extension": ".png"}],
        }
    )
    assert "multi_step_investigation" in state["intents"]
    assert len(state["execution_plan"]) >= 3
    assert "[ADAPTIVE EXECUTION PLAN]" in state["messages"][0]["content"]

    # Simulate an uncited draft after ocr_extract -> synthesize_node triggers 1-shot self-correction
    synth_out = await builder.synthesize_node(
        {
            "model_tag": "llama3.2:latest",
            "final_response": "The motor ID is M-204 and the temperature is 112.5 C.",
            "messages": state["messages"],
            "tool_results": [
                {
                    "tool_name": "ocr_extract",
                    "status": "success",
                    "output": "MOTOR M-204 INSPECTION\nTEMP: 112.5 C STATUS: ALARM",
                    "data": {
                        "text": "MOTOR M-204 INSPECTION\nTEMP: 112.5 C STATUS: ALARM",
                        "source_filename": "motor_gauge.png",
                        "file_path": "motor_gauge.png",
                    },
                }
            ],
            "iteration_count": 1,
            "max_iterations": 8,
        }
    )
    assert synth_out["status"] == "completed"
    assert "M-204" in synth_out["final_response"]
    assert "112.5" in synth_out["final_response"]
    assert "[Source: motor_gauge.png]" in synth_out["final_response"]
    provider.chat.assert_awaited_once()


@pytest.mark.asyncio
async def test_repeated_invalid_tool_arguments_stop_even_when_other_tool_succeeds():
    builder = AgentGraphBuilder(
        provider=MagicMock(),
        tool_registry=ToolRegistry(),
        task_router=TaskRouter(),
    )
    state = {
        "tool_calls": [{"function": {"name": "code_sandbox", "arguments": {}}}],
        "tool_results": [
            {
                "tool_name": "code_sandbox",
                "status": "error",
                "error": "'code' parameter is required",
                "metadata": {"validation_failed": True},
            },
            {"tool_name": "spreadsheet", "status": "success", "output": "summary stats"},
            {
                "tool_name": "code_sandbox",
                "status": "error",
                "error": "'code' parameter is required",
                "metadata": {"validation_failed": True},
            },
        ],
        "iteration_count": 3,
        "max_iterations": 8,
    }

    assert builder.should_continue(state) == "synthesize_node"
    outcome = await builder.synthesize_node(state)
    assert outcome["status"] == "failed"
    assert "code_sandbox" in outcome["final_response"]
    assert "No deliverable was created" in outcome["final_response"]


@pytest.mark.asyncio
async def test_empty_synthesis_with_tool_error_is_failed_not_successful():
    builder = AgentGraphBuilder(
        provider=MagicMock(),
        tool_registry=ToolRegistry(),
        task_router=TaskRouter(),
    )

    outcome = await builder.synthesize_node(
        {
            "final_response": "",
            "tool_results": [
                {"tool_name": "spreadsheet", "status": "success", "output": "computed stats"},
                {"tool_name": "code_sandbox", "status": "error", "error": "pandas missing"},
            ],
        }
    )

    assert outcome["status"] == "failed"
    assert "code_sandbox" in outcome["final_response"]
    assert "pandas missing" in outcome["final_response"]


@pytest.mark.asyncio
async def test_document_lookup_is_read_only_and_never_requires_calibration_code():
    prompt = "According to data.pdf what is the calibration interval?"
    route = TaskRouter().route(prompt=prompt)
    assert route.target_tools == ["rag_search"]
    builder = AgentGraphBuilder(provider=MagicMock(), tool_registry=ToolRegistry())
    state = {"prompt": prompt, "user_role": "admin", "route_decision": route.model_dump(),
             "tool_results": [{"tool_name": "rag_search", "status": "success"}]}
    assert builder.determine_unsatisfied_tool_requirement(state) is None
    with pytest.raises(PermissionError):
        await builder.tool_node({**state, "tool_calls": [{"function": {"name": "code_sandbox", "arguments": {}}}]})


@pytest.mark.asyncio
async def test_vision_respects_session_directory(tmp_path, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "workspace_dir", str(tmp_path))
    outside = tmp_path / "label.png"
    outside.write_bytes(b"synthetic")
    builder = AgentGraphBuilder(provider=MagicMock(), tool_registry=ToolRegistry())
    state = {"prompt": "Inspect image", "session_id": "owned",
             "file_metadata": [{"filename": "label.png", "filepath": str(outside), "extension": "png"}]}
    result = await builder.route_node(state)
    assert "images" not in result["messages"][-1]
    (tmp_path / "owned").mkdir()
    (tmp_path / "owned" / "label.png").write_bytes(b"synthetic")
    result = await builder.route_node(state)
    assert result["messages"][-1]["images"]


@pytest.mark.asyncio
async def test_fallback_records_actual_model_and_preserves_failure():
    provider = MagicMock()
    provider.chat = AsyncMock(side_effect=[
        RuntimeError("unavailable"),
        ChatResponse(message=ChatMessage(role="assistant", content="Hello"), model="secondary"),
    ])
    builder = AgentGraphBuilder(provider=provider)
    state = {"prompt": "hello", "model_tag": "primary", "route_decision": {"fallback_model": "secondary"}}
    result = await builder.reason_node(state)
    assert result["model_tag"] == "secondary" and provider.chat.await_count == 2
    provider.chat = AsyncMock(side_effect=RuntimeError("private diagnostic"))
    failed = await builder.reason_node(state)
    assert provider.chat.await_count == 2 and builder.should_continue(failed) == "synthesize_node"
    final = await builder.synthesize_node(failed)
    assert final["status"] == "error" and "private diagnostic" not in final["final_response"]
    provider.chat.reset_mock()
    failed = await builder.reason_node({**state, "messages": [{"role": "user", "images": ["synthetic"]}]})
    assert failed["status"] == "error" and provider.chat.await_count == 2
    assert not any(m.get("images") for m in provider.chat.await_args.kwargs["messages"])
    assert provider.chat.await_args.kwargs["tools"] is None
    assert (await builder.synthesize_node({"final_response": ""}))["status"] == "error"
