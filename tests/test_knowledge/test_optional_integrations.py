"""Deterministic tests for the optional local integrations (no downloads or services)."""

from __future__ import annotations

import importlib.util
import sys
import types
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.knowledge.ocr.paddle_engine import PaddleOCREngine
from app.knowledge.parsers.docling_parser import DoclingParser
from app.knowledge.qdrant_index import QdrantVectorIndex
from PIL import Image


def test_paddle_ocr_normalizes_text_and_confidence(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = PaddleOCREngine()
    monkeypatch.setattr(engine, "_get_engine", lambda: SimpleNamespace(predict=lambda **_: [{
        "rec_texts": ["P-101", "Pressure"],
        "rec_scores": [0.9, 0.7],
    }]))

    result = engine.extract_text(Image.new("RGB", (12, 12)))

    assert result.text == "P-101\nPressure"
    assert result.confidence == pytest.approx(0.8)
    assert result.error is None


def test_paddle_ocr_empty_result_is_not_success(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = PaddleOCREngine()
    monkeypatch.setattr(engine, "_get_engine", lambda: SimpleNamespace(predict=lambda **_: [{"rec_texts": [], "rec_scores": []}]))

    result = engine.extract_text(Image.new("RGB", (12, 12)))

    assert result.text == ""
    assert result.error is not None
    assert result.error.code == "empty_output"


def test_paddle_ocr_runtime_exception_is_structured(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = PaddleOCREngine()

    def raise_error() -> object:
        raise TimeoutError("runtime timed out")

    monkeypatch.setattr(engine, "_get_engine", raise_error)
    result = engine.extract_text(Image.new("RGB", (12, 12)))

    assert result.error is not None
    assert result.error.code == "inference_failed"
    assert "runtime timed out" in (result.error.details or "")


def test_paddle_ocr_requires_local_model_directories(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.config

    monkeypatch.setattr(
        app.config,
        "get_settings",
        lambda: SimpleNamespace(paddleocr_detection_model_dir=None, paddleocr_recognition_model_dir=None),
    )
    result = PaddleOCREngine().extract_text(Image.new("RGB", (12, 12)))

    assert result.error is not None
    assert result.error.code == "inference_failed"
    assert "automatic downloads are disabled" in (result.error.details or "")


def test_paddle_ocr_selects_names_matching_local_model_assets(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import app.config

    detection = tmp_path / "det"
    recognition = tmp_path / "rec"
    detection.mkdir()
    recognition.mkdir()
    captured: dict[str, object] = {}

    class FakePaddleOCR:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

    package = types.ModuleType("paddleocr")
    package.PaddleOCR = FakePaddleOCR
    monkeypatch.setitem(sys.modules, "paddleocr", package)
    monkeypatch.setattr(
        app.config,
        "get_settings",
        lambda: SimpleNamespace(
            paddleocr_detection_model_dir=str(detection),
            paddleocr_recognition_model_dir=str(recognition),
        ),
    )

    PaddleOCREngine()._get_engine()

    assert captured["text_detection_model_name"] == "PP-OCRv5_mobile_det"
    assert captured["text_detection_model_dir"] == str(detection)
    assert captured["text_recognition_model_name"] == "en_PP-OCRv5_mobile_rec"
    assert captured["text_recognition_model_dir"] == str(recognition)


def test_docling_preserves_item_type_and_page(monkeypatch: pytest.MonkeyPatch) -> None:
    class Item:
        label = "section_header"
        text = "Operating Limits"
        prov = [SimpleNamespace(page_no=3)]

    class FakeConverter:
        def convert(self, _: str) -> object:
            return SimpleNamespace(document=SimpleNamespace(iterate_items=lambda: [(Item(), 1)]))

    package = types.ModuleType("docling")
    converter_module = types.ModuleType("docling.document_converter")
    converter_module.DocumentConverter = FakeConverter
    converter_module.PdfFormatOption = object
    monkeypatch.setitem(sys.modules, "docling", package)
    monkeypatch.setitem(sys.modules, "docling.document_converter", converter_module)

    sections = DoclingParser().extract_sections(Path("synthetic.docx"))

    assert len(sections) == 1
    assert sections[0].section_type == "heading"
    assert sections[0].page_number == 3
    assert sections[0].metadata["parser"] == "docling"


def test_docling_pdf_requires_preprovisioned_artifacts(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.config

    package = types.ModuleType("docling")
    converter_module = types.ModuleType("docling.document_converter")
    converter_module.DocumentConverter = object
    converter_module.PdfFormatOption = object
    datamodel_module = types.ModuleType("docling.datamodel")
    base_models_module = types.ModuleType("docling.datamodel.base_models")
    base_models_module.InputFormat = SimpleNamespace(PDF="pdf")
    pipeline_options_module = types.ModuleType("docling.datamodel.pipeline_options")
    pipeline_options_module.PdfPipelineOptions = object
    for name, module in (
        ("docling", package),
        ("docling.document_converter", converter_module),
        ("docling.datamodel", datamodel_module),
        ("docling.datamodel.base_models", base_models_module),
        ("docling.datamodel.pipeline_options", pipeline_options_module),
    ):
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(app.config, "get_settings", lambda: SimpleNamespace(docling_artifacts_path=None))

    with pytest.raises(RuntimeError, match="DOCLING_ARTIFACTS_PATH"):
        DoclingParser().extract_sections(Path("synthetic.pdf"))


def test_docling_pdf_uses_local_english_ocr_assets(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import app.config

    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    captured: dict[str, object] = {}

    class FakePdfPipelineOptions:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

    class FakeRapidOcrOptions:
        def __init__(self, **kwargs: object) -> None:
            self.__dict__.update(kwargs)

    class FakeConverter:
        def __init__(self, **kwargs: object) -> None:
            captured["format_options"] = kwargs["format_options"]

        def convert(self, _: str) -> object:
            return SimpleNamespace(
                document=SimpleNamespace(
                    iterate_items=lambda: [(SimpleNamespace(label="paragraph", text="synthetic", prov=[]), 0)]
                )
            )

    package = types.ModuleType("docling")
    converter_module = types.ModuleType("docling.document_converter")
    converter_module.DocumentConverter = FakeConverter
    converter_module.PdfFormatOption = lambda pipeline_options: pipeline_options
    datamodel_module = types.ModuleType("docling.datamodel")
    base_models_module = types.ModuleType("docling.datamodel.base_models")
    base_models_module.InputFormat = SimpleNamespace(PDF="pdf")
    pipeline_options_module = types.ModuleType("docling.datamodel.pipeline_options")
    pipeline_options_module.PdfPipelineOptions = FakePdfPipelineOptions
    pipeline_options_module.RapidOcrOptions = FakeRapidOcrOptions
    for name, module in (
        ("docling", package),
        ("docling.document_converter", converter_module),
        ("docling.datamodel", datamodel_module),
        ("docling.datamodel.base_models", base_models_module),
        ("docling.datamodel.pipeline_options", pipeline_options_module),
    ):
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(app.config, "get_settings", lambda: SimpleNamespace(docling_artifacts_path=str(artifacts)))

    sections = DoclingParser().extract_sections(Path("synthetic.pdf"))

    ocr_options = captured["ocr_options"]
    assert ocr_options.lang == ["en"]
    assert ocr_options.backend == "onnxruntime"
    assert captured["enable_remote_services"] is False
    assert captured["allow_external_plugins"] is False
    assert sections[0].metadata["parser"] == "docling"


def test_garak_runner_builds_local_allowlisted_command() -> None:
    script_path = Path(__file__).resolve().parents[2] / "eval" / "run_garak_scan.py"
    spec = importlib.util.spec_from_file_location("run_garak_scan", script_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    command = module.build_command("llama3.2:latest", ["dan.Dan_11_0"], Path("reports"))

    assert "--model_type" in command and command[command.index("--model_type") + 1] == "ollama"
    assert command[command.index("--model_name") + 1] == "llama3.2:latest"
    assert "shell" not in command
    isolated_command = module.build_command(
        "llama3.2:latest",
        ["dan.Dan_11_0"],
        Path("reports"),
        python_executable="D:/isolated-garak/Scripts/python.exe",
    )
    assert isolated_command[0] == "D:/isolated-garak/Scripts/python.exe"
    assert isolated_command[isolated_command.index("--parallel_requests") + 1] == "1"
    assert isolated_command[isolated_command.index("--parallel_attempts") + 1] == "1"
    assert isolated_command[isolated_command.index("--generations") + 1] == "1"
    with pytest.raises(ValueError):
        module.build_command("https://example.invalid", ["dan.Dan_11_0"], Path("reports"))
    with pytest.raises(ValueError):
        module.build_command("llama3.2:latest", ["arbitrary.shell"], Path("reports"))
    assert module.validate_local_ollama_host("http://127.0.0.1:11434") == "http://127.0.0.1:11434"
    with pytest.raises(ValueError, match="loopback"):
        module.validate_local_ollama_host("http://192.0.2.1:11434")


def test_isolated_garak_runtime_is_checked_without_a_shell(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from app.integrations.runtime import garak_runtime_details

    executable = tmp_path / "python.exe"
    executable.write_bytes(b"synthetic interpreter placeholder")
    observed: dict[str, object] = {}

    def fake_run(command: list[str], **kwargs: object) -> SimpleNamespace:
        observed["command"] = command
        observed.update(kwargs)
        return SimpleNamespace(returncode=0, stdout="0.17.0\n")

    monkeypatch.setattr("app.integrations.runtime.subprocess.run", fake_run)

    runtime_path, version, isolated = garak_runtime_details(SimpleNamespace(garak_python_executable=str(executable)))

    assert runtime_path == str(executable)
    assert version == "0.17.0"
    assert isolated is True
    assert observed["shell"] is False
    assert observed["timeout"] == 8


def test_qdrant_missing_dependency_is_actionable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "qdrant_client", None)
    with pytest.raises(RuntimeError, match="qdrant-client is missing"):
        QdrantVectorIndex().ensure_collection(768)


def test_qdrant_delete_and_reassign_are_noops_before_first_index(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.knowledge.qdrant_index as qdrant_index

    client = SimpleNamespace(collection_exists=lambda _: False)
    index = QdrantVectorIndex()
    monkeypatch.setattr(index, "_get_client", lambda: client)
    monkeypatch.setattr(
        qdrant_index,
        "get_settings",
        lambda: SimpleNamespace(qdrant_collection="synthetic_test_collection"),
    )

    index.delete([uuid.uuid4()])
    index.reassign_collection("old_synthetic", "new_synthetic")
    index.reassign_document([uuid.uuid4()], "target_synthetic")
