"""
tests/test_routing/test_phase_b_multi_intent.py
===============================================
Phase B verification tests for multi-intent classification and execution planning.
"""

from app.routing.schemas import FileMetadata
from app.routing.service import TaskRouter


def test_multi_intent_image_knowledge_math_schematic():
    router = TaskRouter()
    decision = router.route(
        prompt="Analyze this motor image, identify components, search its specifications, calculate power requirements, and generate a schematic.",
        file_metadata=[FileMetadata(filename="motor.png", extension=".png")],
    )
    assert decision.is_supported is True
    assert decision.is_multimodal is True
    assert "image_understanding" in decision.intents
    assert "knowledge_retrieval" in decision.intents
    assert "mathematical_reasoning" in decision.intents
    assert "schematic_generation" in decision.intents
    assert "multi_step_investigation" in decision.intents
    assert "rag_search" in decision.target_tools
    assert "math_eval" in decision.target_tools
    assert "schematic_gen" in decision.target_tools
    assert len(decision.execution_plan) >= 4


def test_multi_intent_csv_python_and_report():
    router = TaskRouter()
    decision = router.route(
        prompt="Write Python code to analyze this CSV, calculate mean and exceedance, and generate a report.",
        file_metadata=[FileMetadata(filename="telemetry.csv", extension=".csv")],
    )
    assert decision.is_supported is True
    assert "dataset_analysis" in decision.intents
    assert "coding_debugging" in decision.intents
    assert "mathematical_reasoning" in decision.intents
    assert "document_generation" in decision.intents
    assert "multi_step_investigation" in decision.intents
    assert "spreadsheet" in decision.target_tools
    assert "code_sandbox" in decision.target_tools
    assert "math_eval" in decision.target_tools
    assert "doc_gen" in decision.target_tools


def test_html_and_svg_file_metadata_supported():
    router = TaskRouter()
    d_html = router.route(
        prompt="Summarize the safety thresholds in this uploaded HTML page.",
        file_metadata=[FileMetadata(filename="notice.html", extension=".html")],
    )
    assert d_html.is_supported is True
    assert "rag_search" in d_html.target_tools

    d_svg = router.route(
        prompt="What labels appear in this uploaded SVG diagram?",
        file_metadata=[FileMetadata(filename="loop.svg", extension=".svg")],
    )
    assert d_svg.is_supported is True
    assert "rag_search" in d_svg.target_tools
