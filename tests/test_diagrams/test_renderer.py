from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from app.agent.graph import AgentGraphBuilder
from app.agent.service import AgentService
from app.diagrams.models import DiagramSpec
from app.diagrams.renderer import DiagramGenerator
from app.routing.service import TaskRouter
from app.sessions.service import append_exchange
from app.tools.registry import ToolRegistry
from pydantic import ValidationError


def _spec(**overrides: object) -> DiagramSpec:
    data: dict[str, object] = {
        "title": "Cooling System Concept",
        "diagram_type": "equipment",
        "nodes": [
            {"id": "reservoir", "label": "Coolant reservoir", "kind": "equipment"},
            {"id": "pump", "label": "Circulation pump", "kind": "equipment"},
            {"id": "motor", "label": "Motor jacket", "kind": "component"},
        ],
        "connections": [
            {"source": "reservoir", "target": "pump", "label": "supply"},
            {"source": "pump", "target": "motor", "label": "coolant flow"},
        ],
    }
    data.update(overrides)
    return DiagramSpec.model_validate(data)


def test_diagram_spec_rejects_duplicate_ids_and_dangling_connections() -> None:
    duplicate = [
        {"id": "x", "label": "one"},
        {"id": "x", "label": "two"},
    ]
    with pytest.raises(ValidationError, match="unique"):
        _spec(nodes=duplicate, connections=[])
    with pytest.raises(ValidationError, match="existing source and target"):
        _spec(connections=[{"source": "pump", "target": "missing"}])


def test_source_verified_spec_requires_evidence() -> None:
    with pytest.raises(ValidationError, match="verbatim evidence"):
        _spec(classification="source_verified")


def test_conceptual_model_output_drops_unverified_evidence() -> None:
    raw = _spec().model_dump()
    raw["evidence"] = [{"source": "Conceptual Architecture | Source Verified", "excerpt": "Invented model summary."}]

    normalized = DiagramSpec.model_validate(raw)

    assert normalized.classification == "conceptual"
    assert normalized.evidence == []


def test_diagram_spec_accepts_json_encoded_arrays_and_normalizes_ids() -> None:
    spec = DiagramSpec.model_validate(
        {
            "title": "Synthetic Architecture",
            "diagram_type": "software_architecture",
            "nodes": '[{"id":"Authenticated API","label":"Authenticated API"},{"id":"2 Outputs","label":"Reports"}]',
            "connections": '[{"source":"Authenticated API","target":"2 Outputs"}]',
        }
    )
    assert [node.id for node in spec.nodes] == ["Authenticated_API", "node_2_Outputs"]
    assert spec.nodes[0].label == "Authenticated API"
    assert spec.connections[0].source == "Authenticated_API"
    assert spec.connections[0].target == "node_2_Outputs"


def test_diagram_spec_rejects_malformed_json_array_fields() -> None:
    with pytest.raises(ValidationError, match="must be an array or JSON-encoded array"):
        DiagramSpec.model_validate(
            {"title": "Broken", "diagram_type": "flowchart", "nodes": "not an array", "connections": []}
        )


def test_diagram_spec_fills_missing_model_title_from_diagram_type() -> None:
    spec = DiagramSpec.model_validate(
        {"title": "", "diagram_type": "conceptual", "nodes": [{"id": "api", "label": "API"}]}
    )
    assert spec.title == "Flowchart Diagram"
    assert spec.diagram_type == "flowchart"


def test_svg_and_mermaid_escape_hostile_label_content() -> None:
    spec = _spec(
        title="Cooling <script>alert(1)</script>",
        nodes=[
            {"id": "pump", "label": 'Pump <svg onload="x">', "kind": "equipment"},
            {"id": "motor", "label": "Motor"},
        ],
        connections=[{"source": "pump", "target": "motor", "label": "flow | --> |"}],
    )

    svg = DiagramGenerator.render_svg(spec)
    parsed = ET.fromstring(svg)
    tags = [element.tag.rsplit("}", 1)[-1].casefold() for element in parsed.iter()]
    assert "script" not in tags
    assert "image" not in tags
    assert "foreignobject" not in tags
    assert all(not any(key.casefold().startswith("on") for key in element.attrib) for element in parsed.iter())
    assert all(not any(key.casefold().endswith("href") for key in element.attrib) for element in parsed.iter())
    assert "<script>" not in svg.casefold()

    mermaid = DiagramGenerator.render_mermaid(spec)
    assert "flowchart LR" in mermaid
    assert "-->" not in mermaid.splitlines()[-1].split("|")[1]
    assert "<svg" not in mermaid.casefold()
    assert "%%{init" not in mermaid.casefold()


def test_schematic_tool_generates_json_svg_and_mermaid_in_session_workspace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace = tmp_path / "synthetic-workspace"
    monkeypatch.setattr("app.tools.interface.get_settings", lambda: SimpleNamespace(workspace_dir=str(workspace)))
    registry = ToolRegistry()
    assert "schematic_gen" in {tool["name"] for tool in registry.list_tools_for_role("user")}

    result = registry._execute_schematic_gen({"spec": _spec().model_dump()}, "diagram_synthetic_user")
    assert result.status.value == "success"
    generated = result.data["generated_files"]
    assert {Path(name).suffix for name in generated} == {".json", ".svg", ".mmd"}
    session_dir = workspace / "diagram_synthetic_user"
    assert {path.name for path in session_dir.iterdir()} == set(generated)
    spec_file = next(session_dir.glob("*.json"))
    assert DiagramSpec.model_validate_json(spec_file.read_text(encoding="utf-8")).title == "Cooling System Concept"
    ET.parse(next(session_dir.glob("*.svg")))


@pytest.mark.asyncio
async def test_source_verified_diagram_requires_matching_retrieved_excerpt() -> None:
    builder = AgentGraphBuilder(provider=SimpleNamespace(), tool_registry=ToolRegistry(), task_router=TaskRouter())
    spec = _spec(
        classification="source_verified",
        evidence=[{"source": "synthetic_manual.txt", "excerpt": "Coolant return path is shown through the bypass valve."}],
    )
    state = {
        "user_id": str(uuid4()),
        "user_role": "analyst",
        "username": "synthetic-analyst",
        "session_id": "diagram-grounding-test",
        "tool_calls": [{"id": "call_diagram", "function": {"name": "schematic_gen", "arguments": {"spec": spec.model_dump()}}}],
        "tool_results": [],
    }

    result = await builder.tool_node(state)
    assert result["tool_results"][0]["status"] == "error"
    assert result["tool_results"][0]["metadata"]["validation_failed"] is True
    assert "successful rag_search" in result["tool_results"][0]["error"]


@pytest.mark.asyncio
async def test_successful_diagram_tool_finishes_without_another_model_call(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace = tmp_path / "diagram-workflow-workspace"
    monkeypatch.setattr("app.tools.interface.get_settings", lambda: SimpleNamespace(workspace_dir=str(workspace)))
    builder = AgentGraphBuilder(provider=SimpleNamespace(), tool_registry=ToolRegistry(), task_router=TaskRouter())
    state = {
        "user_id": str(uuid4()),
        "user_role": "analyst",
        "username": "synthetic-analyst",
        "session_id": "diagram-workflow-test",
        "prompt": "Create a conceptual diagram.",
        "route_decision": {"target_tools": ["schematic_gen"]},
        "tool_calls": [
            {
                "id": "call_diagram_success",
                "function": {
                    "name": "schematic_gen",
                    "arguments": {"spec": _spec().model_dump()},
                },
            }
        ],
        "tool_results": [],
        "artifacts": [],
        "iteration_count": 0,
        "max_iterations": 4,
    }

    result = await builder.tool_node(state)
    completed_state = {**state, **result}
    assert result["status"] == "completed"
    assert "Created conceptual equipment diagram" in result["final_response"]
    assert builder.should_continue(completed_state) == "synthesize_node"
    synthesized = await builder.synthesize_node(completed_state)
    assert synthesized["status"] == "completed"
    assert "Created conceptual equipment diagram" in synthesized["final_response"]


@pytest.mark.asyncio
async def test_same_session_history_restores_prior_diagram_spec(
    db_session: object,
    test_user: object,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.sessions.service import ensure_session

    workspace = tmp_path / "history-workspace"
    monkeypatch.setattr("app.tools.interface.get_settings", lambda: SimpleNamespace(workspace_dir=str(workspace)))
    session_id = "diagram_followup_synthetic"
    spec = _spec()
    generated = DiagramGenerator.generate(spec, session_id)
    await ensure_session(
        db=db_session,  # type: ignore[arg-type]
        session_id=session_id,
        user_id=test_user.id,
        is_admin=False,
    )
    await append_exchange(
        db=db_session,  # type: ignore[arg-type]
        session_id=session_id,
        user_id=test_user.id,
        is_admin=False,
        user_prompt="Create a conceptual cooling diagram.",
        assistant_response="Created a conceptual cooling diagram.",
        tool_results=[{
            "tool_name": "schematic_gen",
            "status": "success",
            "data": {"generated_files": [generated["spec"].name]},
        }],
    )

    history = await AgentService._load_session_history(db_session, session_id, test_user)  # type: ignore[arg-type]
    assert [item["role"] for item in history] == ["user", "assistant"]
    assert generated["spec"].name in history[-1]["content"]
    assert '"Coolant reservoir"' in history[-1]["content"]
