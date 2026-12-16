"""
app/tools/registry.py
=====================
Central tool registry for Sovereign Workbench.
Enforces Role-Based Access Control (RBAC) on all tool invocations
and logs every execution to the append-only audit trail.
"""

import inspect
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import emit_event
from app.identity.models import User
from app.sandbox.docker_sandbox import DockerSandbox
from app.tools.interface import ToolResult, ToolStatus
from app.tools.math_eval import MathEvalInput, evaluate_math

logger = logging.getLogger("sovereign.tools.registry")


@dataclass
class ToolDefinition:
    name: str
    description: str
    schema: dict[str, Any] = field(default_factory=dict)
    required_roles: set[str] = field(default_factory=lambda: {"admin", "developer", "analyst", "user"})
    handler: Callable[..., Any] = field(default=lambda *args, **kwargs: ToolResult(status=ToolStatus.ERROR))


class ToolRegistry:
    """Registry managing available tools, access permissions, and audited execution."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}
        from app.config import get_settings

        self._register_default_tools()
        settings = get_settings()
        if not settings.allow_sandbox:
            self._tools.pop("code_sandbox", None)

    def _register_default_tools(self) -> None:
        # 1. Safe symbolic mathematics (available to all users)
        self.register(
            ToolDefinition(
                name="math_eval",
                description="Exact symbolic formula evaluation, calculus, and equation solving using SymPy.",
                schema={
                    "type": "function",
                    "function": {
                        "name": "math_eval",
                        "description": "Exact symbolic formula evaluation, calculus, and equation solving using SymPy.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "expression": {
                                    "type": "string",
                                    "description": "Mathematical expression (e.g. '2*x + 5 = 15', 'diff(sin(x)*exp(x), x)', 'integrate(x**2, x)', 'sqrt(144) + 12')",
                                },
                                "operation": {
                                    "type": "string",
                                    "enum": ["eval", "simplify", "diff", "integrate", "solve"],
                                    "description": "The mathematical operation to execute. Default is 'eval'.",
                                },
                                "variable": {
                                    "type": "string",
                                    "description": "Variable with respect to which to differentiate, integrate, or solve (default 'x').",
                                },
                            },
                            "required": ["expression"],
                        },
                    },
                },
                required_roles={"admin", "developer", "analyst", "user"},
                handler=self._execute_math,
            )
        )

        # 2. Isolated Docker Code Sandbox (restricted to admin, developer, analyst)
        self.register(
            ToolDefinition(
                name="code_sandbox",
                description="Isolated Docker container sandbox for untrusted Python code execution. The configured python:3.11-slim image has Python's standard library only; third-party packages such as numpy, pandas, scipy, sympy, openpyxl, and matplotlib are not guaranteed.",
                schema={
                    "type": "function",
                    "function": {
                        "name": "code_sandbox",
                        "description": "Execute untrusted Python code inside the configured Docker container. Assume only the Python standard library is installed unless the configured image has been separately provisioned and verified.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "code": {
                                    "type": "string",
                                    "description": "Complete Python script to execute using standard-library modules only unless optional packages are known to be installed in the configured image. Write to stdout for text results, or save output files directly into the workspace.",
                                },
                                "timeout_s": {
                                    "type": "integer",
                                    "description": "Execution timeout in seconds (default: 30, maximum: 60).",
                                },
                            },
                            "required": ["code"],
                        },
                    },
                },
                required_roles={"admin", "developer", "analyst"},
                handler=self._execute_code_sandbox,
            )
        )

        # 3. Private Sovereign RAG Knowledge Base Search
        self.register(
            ToolDefinition(
                name="rag_search",
                description="Query the private sovereign document knowledge base using pgvector semantic vector search.",
                schema={
                    "type": "function",
                    "function": {
                        "name": "rag_search",
                        "description": "Query the private sovereign document knowledge base using pgvector semantic vector search to retrieve authoritative facts, specifications, and procedures.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "query": {
                                    "type": "string",
                                    "description": "Natural language search query to retrieve relevant facts from ingested documents.",
                                },
                                "top_k": {
                                    "type": "integer",
                                    "minimum": 1,
                                    "maximum": 8,
                                    "description": "Maximum number of relevant chunks to retrieve (default: 5; evidence searches return at least 3 chunks when available).",
                                },
                                "collection_id": {
                                    "type": "string",
                                    "description": "Optional collection filter. Omit or leave empty to search across all authorized collections.",
                                },
                            },
                            "required": ["query"],
                        },
                    },
                },
                required_roles={"admin", "developer", "analyst", "user"},
                handler=self._execute_rag_search,
            )
        )

        # 4. Deliverable Document Generator (Word, Excel, PowerPoint, PDF, Markdown)
        self.register(
            ToolDefinition(
                name="doc_gen",
                description="Generate downloadable DOCX, XLSX, PPTX, PDF, or Markdown files inside the session workspace.",
                schema={
                    "type": "function",
                    "function": {
                        "name": "doc_gen",
                        "description": "Generate a downloadable DOCX report, XLSX workbook, PPTX presentation, PDF report, or Markdown document from the supplied content.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "format": {
                                    "type": "string",
                                    "enum": ["docx", "xlsx", "pptx", "pdf", "markdown"],
                                    "description": "The output file format.",
                                },
                                "title": {
                                    "type": "string",
                                    "description": "Title of the document or report.",
                                },
                                "filename": {
                                    "type": "string",
                                    "description": "Desired filename (e.g. 'summary_report.docx', 'financial_model.xlsx').",
                                },
                                "sections": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "heading": {"type": "string"},
                                            "body": {"type": "string"},
                                        },
                                        "required": ["body"],
                                    },
                                    "description": "Required content blocks for docx, pdf, pptx, or markdown. Supply sections as objects with non-empty heading/body text, or provide a table with headers and at least one row.",
                                },
                                "content": {
                                    "type": "string",
                                    "description": "Legacy single-body alias; use sections when possible. Must not be empty.",
                                },
                                "table": {
                                    "type": "object",
                                    "properties": {
                                        "headers": {"type": "array", "items": {"type": "string"}, "description": "Column labels, for example [\"Asset\", \"Maximum Pressure\"]."},
                                        "rows": {
                                            "type": "array",
                                            "items": {"type": "array", "items": {"type": "string"}},
                                            "description": "Array of data rows; each row must have one string per header.",
                                        },
                                    },
                                    "required": ["headers", "rows"],
                                    "additionalProperties": False,
                                    "description": "An object with headers and rows (not a list). For XLSX, both must be non-empty and each row must match the headers.",
                                },
                            },
                            "required": ["format", "title"],
                            "additionalProperties": False,
                        },
                    },
                },
                required_roles={"admin", "developer", "analyst", "user"},
                handler=self._execute_doc_gen,
            )
        )

        # 5. High-performance tabular data and spreadsheet analytics
        self.register(
            ToolDefinition(
                name="spreadsheet",
                description="Analyze, inspect, filter, aggregate, or compute columns on CSV and Excel datasets.",
                schema={
                    "type": "function",
                    "function": {
                        "name": "spreadsheet",
                        "description": "Analyze, filter, aggregate, or compute columns on CSV/Excel files in the session workspace.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "file_path": {
                                    "type": "string",
                                    "description": "Path to the CSV or Excel file within the session workspace.",
                                },
                                "operation": {
                                    "type": "string",
                                    "enum": ["read", "filter", "aggregate", "compute"],
                                    "description": "Tabular operation: 'read' (preview rows), 'filter' (filter by condition), 'aggregate' (sum, mean, count, min, max), or 'compute' (calculate new column).",
                                },
                                "params": {
                                    "type": "object",
                                    "description": "Parameters for the operation (e.g. limit, column, value, operator, group_by, function, target_column, formula).",
                                },
                            },
                            "required": ["file_path"],
                        },
                    },
                },
                required_roles={"admin", "developer", "analyst", "user"},
                handler=self._execute_spreadsheet,
            )
        )

        # 6. Scoped Workspace File System Tool
        self.register(
            ToolDefinition(
                name="file_io",
                description="Read, write, or list files strictly within the session workspace.",
                schema={
                    "type": "function",
                    "function": {
                        "name": "file_io",
                        "description": "Read, write, or list files inside the session workspace. Deletion is prohibited.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "operation": {
                                    "type": "string",
                                    "enum": ["read", "write", "list"],
                                    "description": "File operation: 'read', 'write', or 'list'.",
                                },
                                "path": {
                                    "type": "string",
                                    "description": "Relative file or directory path in the workspace.",
                                },
                                "content": {
                                    "type": "string",
                                    "description": "Content to write when operation is 'write'.",
                                },
                            },
                            "required": ["operation"],
                        },
                    },
                },
                required_roles={"admin", "developer", "analyst", "user"},
                handler=self._execute_file_io,
            )
        )

        # 7. Optical Character Recognition (OCR) Tool
        self.register(
            ToolDefinition(
                name="ocr_extract",
                description="Extract text, numbers, and tabular data from images or scanned PDF documents using the local OCR pipeline.",
                schema={
                    "type": "function",
                    "function": {
                        "name": "ocr_extract",
                        "description": "Extract text, labels, and numbers from an image (.png, .jpg, .webp, .tiff) or scanned document page in the session workspace.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "file_path": {
                                    "type": "string",
                                    "description": "Relative file path of the image or PDF in the workspace.",
                                },
                                "page_number": {
                                    "type": "integer",
                                    "description": "Optional page number for multi-page documents (1-indexed).",
                                },
                            },
                            "required": ["file_path"],
                        },
                    },
                },
                required_roles={"admin", "developer", "analyst", "user"},
                handler=self._execute_ocr,
            )
        )

        # 8. Structured, escaped engineering and software diagrams.
        diagram_properties = {
            "title": {"type": "string", "minLength": 1, "maxLength": 180},
            "diagram_type": {
                "type": "string",
                "enum": [
                    "engineering", "equipment", "system_architecture", "software_architecture",
                    "flowchart", "process_workflow", "electrical_conceptual", "data_pipeline",
                    "entity_relationship", "agent_workflow", "network_topology", "uml",
                ],
            },
            "nodes": {
                "type": "array",
                "minItems": 1,
                "maxItems": 60,
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string", "pattern": "^[A-Za-z][A-Za-z0-9_]*$"},
                        "label": {"type": "string", "minLength": 1, "maxLength": 240},
                        "kind": {"type": "string", "maxLength": 48},
                    },
                    "required": ["id", "label"],
                    "additionalProperties": False,
                },
            },
            "connections": {
                "type": "array",
                "maxItems": 120,
                "items": {
                    "type": "object",
                    "properties": {
                        "source": {"type": "string"},
                        "target": {"type": "string"},
                        "label": {"type": "string", "maxLength": 120},
                    },
                    "required": ["source", "target"],
                    "additionalProperties": False,
                },
            },
            "classification": {"type": "string", "enum": ["conceptual", "source_verified"]},
            "evidence": {
                "type": "array",
                "maxItems": 30,
                "items": {
                    "type": "object",
                    "properties": {
                        "source": {"type": "string", "maxLength": 240},
                        "excerpt": {"type": "string", "maxLength": 1000},
                    },
                    "required": ["source", "excerpt"],
                    "additionalProperties": False,
                },
            },
        }
        self.register(
            ToolDefinition(
                name="schematic_gen",
                description="Create a general structured diagram. Always mark it conceptual unless every listed source excerpt is taken verbatim from a successful Knowledge Hub search.",
                schema={
                    "type": "function",
                    "function": {
                        "name": "schematic_gen",
                        "description": "Render a validated structured diagram as sanitized SVG preview, Mermaid source, and preserved JSON spec. Use source_verified only with verbatim retrieved excerpts. Diagrams are conceptual and not engineering-certified.",
                        "parameters": {
                            "type": "object",
                            "properties": {"spec": {"type": "object", "properties": diagram_properties, "required": ["title", "diagram_type", "nodes"], "additionalProperties": False}},
                            "required": ["spec"],
                        },
                    },
                },
                required_roles={"admin", "developer", "analyst", "user"},
                handler=self._execute_schematic_gen,
            )
        )



    def register(self, tool_def: ToolDefinition) -> None:
        self._tools[tool_def.name] = tool_def
        logger.info("Registered tool '%s' with required roles %s", tool_def.name, tool_def.required_roles)

    def get_tool(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)

    def list_tools_for_role(self, role: str) -> list[dict[str, Any]]:
        """Returns metadata for tools the given role is authorized to use."""
        result: list[dict[str, Any]] = []
        for name, tool in self._tools.items():
            if role in tool.required_roles:
                result.append(
                    {
                        "name": name,
                        "description": tool.description,
                        "required_roles": sorted(tool.required_roles),
                    }
                )
        return result

    def get_tool_schemas_for_role(self, role: str) -> list[dict[str, Any]]:
        """Returns Ollama/OpenAI-compatible tool schemas permitted for user's role."""
        schemas: list[dict[str, Any]] = []
        for tool in self._tools.values():
            if role in tool.required_roles and tool.schema:
                schemas.append(tool.schema)
        return schemas

    async def _execute_rag_search(
        self,
        input_data: dict[str, Any],
        session_id: str,
        db: AsyncSession | None = None,
    ) -> ToolResult:
        query = str(input_data.get("query", "")).strip()
        if not query:
            return ToolResult(status=ToolStatus.ERROR, error="Search query cannot be empty.")
        requested_top_k = int(input_data.get("top_k", 5))
        # A single heading often ranks above the paragraph/table that contains
        # the answer. Keep enough context for grounded synthesis even when a
        # small model asks for only one result.
        top_k = max(3, min(requested_top_k, 8))
        raw_col = input_data.get("collection_id")
        collection_id = str(raw_col).strip() if raw_col else None
        owner_user_id = input_data.get("_owner_user_id")

        if db is None:
            from app.database import AsyncSessionLocal
            async with AsyncSessionLocal() as session:
                return await self._execute_rag_search(input_data, session_id, db=session)

        from app.knowledge.service import KnowledgeService

        service = KnowledgeService()
        results = await service.search(
            db=db,
            query=query,
            top_k=top_k,
            collection_id=collection_id,
            user_id=owner_user_id,
        )
        # Small local models often pass collection_id="default" even when user docs live in named collections.
        if not results and collection_id and collection_id.lower() == "default":
            results = await service.search(
                db=db,
                query=query,
                top_k=top_k,
                collection_id=None,
                user_id=owner_user_id,
            )

        if not results:
            return ToolResult(
                status=ToolStatus.SUCCESS,
                data={"results": [], "summary": "No matching knowledge base documents found."},
                output="No matching knowledge base documents found for query. Insufficient internal evidence.",
            )

        formatted_chunks = []
        for i, r in enumerate(results, start=1):
            formatted_chunks.append(
                {
                    "source": r.filename,
                    "page": r.page_number,
                    "similarity": round(r.similarity, 4),
                    "section": r.section_type,
                    "content": r.content,
                    "citation": r.citation_header(i),
                    "chunk_id": str(r.chunk_id),
                    "document_id": str(r.document_id),
                    "dense_similarity": round(getattr(r, "dense_similarity", 0.0), 4),
                    "dense_rank": getattr(r, "dense_rank", 1),
                    "sparse_score": round(getattr(r, "sparse_score", 0.0), 4),
                    "sparse_rank": getattr(r, "sparse_rank", 1),
                    "rrf_score": round(getattr(r, "rrf_score", 0.0), 6),
                    "metadata": getattr(r, "metadata", {}) or {},
                }
            )

        output_text = "\n\n".join([f"{c['citation']}\n{c['content']}" for c in formatted_chunks])
        return ToolResult(
            status=ToolStatus.SUCCESS,
            data={"results": formatted_chunks, "count": len(formatted_chunks)},
            output=output_text,
        )

    def _execute_math(self, input_data: dict[str, Any], session_id: str) -> ToolResult:
        typed_input = MathEvalInput(**input_data)
        return evaluate_math(typed_input)

    def _execute_code_sandbox(self, input_data: dict[str, Any], session_id: str) -> ToolResult:
        code = str(input_data.get("code", ""))
        timeout_s = input_data.get("timeout_s")
        timeout_int = int(timeout_s) if timeout_s else None

        sandbox = DockerSandbox()
        res = sandbox.execute(code=code, session_id=session_id, timeout_s=timeout_int)

        status = ToolStatus.SUCCESS if res.success else ToolStatus.ERROR
        return ToolResult(
            status=status,
            output=res.stdout or res.stderr,
            data={
                "stdout": res.stdout,
                "exit_code": res.exit_code,
                "generated_files": res.generated_files,
                "execution_time_ms": res.execution_time_ms,
                "steps": res.steps,
            },
            error=res.stderr if not res.success else None,
            metadata={"isolated": res.isolated, "execution_time_ms": res.execution_time_ms},
        )

    def _execute_doc_gen(self, input_data: dict[str, Any], session_id: str) -> ToolResult:
        from app.artifacts.generator import ArtifactGenerator
        from app.artifacts.models import ReportSpec, SheetSpec, SpreadsheetSpec, TableBlock, TextBlock
        from app.tools.doc_gen_validation import normalize_doc_gen_input

        normalized, validation_error = normalize_doc_gen_input(input_data)
        if validation_error or normalized is None:
            return ToolResult(status=ToolStatus.ERROR, error=validation_error or "Invalid doc_gen request.")

        fmt = normalized["format"]
        title = normalized["title"]
        filename = normalized.get("filename") or f"{title.lower().replace(' ', '_')}.{fmt}"

        sections_raw = normalized["sections"]
        table_raw = normalized.get("table")

        blocks: list[TextBlock | TableBlock] = []
        for s in sections_raw:
            if isinstance(s, dict) and "body" in s:
                blocks.append(TextBlock(heading=s.get("heading"), body=s["body"]))

        if isinstance(table_raw, dict) and "headers" in table_raw and "rows" in table_raw:
            blocks.append(TableBlock(headers=table_raw["headers"], rows=table_raw["rows"], caption=table_raw.get("caption")))

        try:
            if fmt == "docx":
                spec = ReportSpec(title=title, sections=blocks, filename=filename)
                out_path = ArtifactGenerator.generate_docx(spec, session_id)
            elif fmt == "xlsx":
                headers = table_raw.get("headers", []) if isinstance(table_raw, dict) else []
                rows = table_raw.get("rows", []) if isinstance(table_raw, dict) else []
                sheet = SheetSpec(name=title[:31], headers=headers, rows=rows)
                sheet_spec = SpreadsheetSpec(sheets=[sheet], filename=filename)
                out_path = ArtifactGenerator.generate_xlsx(sheet_spec, session_id)
            elif fmt == "markdown":
                spec = ReportSpec(title=title, sections=blocks, filename=filename)
                out_path = ArtifactGenerator.generate_markdown(spec, session_id)
            elif fmt == "pdf":
                spec = ReportSpec(title=title, sections=blocks, filename=filename)
                out_path = ArtifactGenerator.generate_pdf(spec, session_id)
            elif fmt == "pptx":
                spec = ReportSpec(title=title, sections=blocks, filename=filename)
                out_path = ArtifactGenerator.generate_pptx(spec, session_id)
            else:
                return ToolResult(status=ToolStatus.ERROR, error=f"Unsupported deliverable format: '{fmt}'")

            return ToolResult(
                status=ToolStatus.SUCCESS,
                output=f"Successfully generated deliverable '{out_path.name}' ({out_path.stat().st_size} bytes).",
                data={
                    "generated_files": [str(out_path)],
                    "filename": out_path.name,
                    "size_bytes": out_path.stat().st_size,
                    "session_id": session_id,
                },
            )
        except Exception as exc:
            logger.exception("Deliverable generation failed: %s", exc)
            return ToolResult(status=ToolStatus.ERROR, error=f"Document generation failed: {exc}")

    def _execute_schematic_gen(self, input_data: dict[str, Any], session_id: str) -> ToolResult:
        from pydantic import ValidationError

        from app.diagrams.models import DiagramSpec
        from app.diagrams.renderer import DiagramGenerator

        raw_spec = input_data.get("spec")
        if not isinstance(raw_spec, dict):
            return ToolResult(status=ToolStatus.ERROR, error="A structured diagram 'spec' object is required.")
        try:
            spec = DiagramSpec.model_validate(raw_spec)
        except ValidationError as exc:
            return ToolResult(status=ToolStatus.ERROR, error=f"Invalid diagram specification: {exc}")
        try:
            files = DiagramGenerator.generate(spec, session_id)
        except Exception as exc:
            logger.exception("Diagram generation failed")
            return ToolResult(status=ToolStatus.ERROR, error=f"Diagram generation failed safely: {exc}")

        names = [path.name for path in files.values()]
        status_text = "source-verified" if spec.classification == "source_verified" else "conceptual"
        return ToolResult(
            status=ToolStatus.SUCCESS,
            output=(
                f"Created {status_text} {spec.diagram_type.replace('_', ' ')} diagram '{spec.title}'. "
                f"Files: {', '.join(names)}. Diagram output is not engineering-certified."
            ),
            data={
                "generated_files": names,
                "classification": spec.classification,
                "diagram_type": spec.diagram_type,
                "title": spec.title,
                "node_count": len(spec.nodes),
                "connection_count": len(spec.connections),
                "evidence_sources": sorted({item.source for item in spec.evidence}),
            },
        )

    def _execute_spreadsheet(self, input_data: dict[str, Any], session_id: str) -> ToolResult:
        from app.tools.spreadsheet import execute_spreadsheet

        file_path = str(input_data.get("file_path", ""))
        operation = str(input_data.get("operation", "read"))
        raw_params = input_data.get("params")
        params = dict(raw_params) if isinstance(raw_params, dict) else {}

        # Merge top-level parameters if model provided them directly
        for k in ("column", "function", "value", "operator", "limit", "group_by", "formula", "target_column"):
            if k in input_data and k not in params:
                params[k] = input_data[k]

        return execute_spreadsheet(
            file_path=file_path,
            operation=operation,
            params=params,
            session_id=session_id,
            knowledge_path=input_data.get("_resolved_knowledge_path"),
        )

    def _execute_file_io(self, input_data: dict[str, Any], session_id: str) -> ToolResult:
        from app.tools.file_io import execute_file_io

        operation = str(input_data.get("operation", "read"))
        path = str(input_data.get("path", ""))
        content = input_data.get("content")
        return execute_file_io(
            operation=operation,
            path=path,
            content=content,
            session_id=session_id,
        )

    def _execute_ocr(
        self,
        input_data: dict[str, Any],
        session_id: str,
    ) -> ToolResult:
        """Executes OCR extraction on an image or PDF file within the session workspace."""
        from pathlib import Path

        import pypdfium2 as pdfium
        from PIL import Image

        from app.knowledge.ocr.pipeline import get_ocr_pipeline
        from app.tools.interface import validate_workspace_path

        file_path_str = str(input_data.get("file_path", "")).strip()
        if not file_path_str:
            return ToolResult(
                status=ToolStatus.ERROR,
                error="Missing required parameter: 'file_path'.",
            )

        page_number = int(input_data.get("page_number", 1))

        try:
            # Resolve workspace path safely
            resolved_path = validate_workspace_path(file_path_str, session_id=session_id)
            if not resolved_path.exists():
                alt_path = validate_workspace_path(f"uploads/{file_path_str}", session_id, create_parents=False)
                if alt_path.exists():
                    resolved_path = alt_path
                else:
                    knowledge_path_str = input_data.get("_resolved_knowledge_path")
                    if isinstance(knowledge_path_str, str) and Path(knowledge_path_str).exists():
                        resolved_path = Path(knowledge_path_str)
                    else:
                        return ToolResult(
                            status=ToolStatus.ERROR,
                            error=f"File not found within workspace: {file_path_str}",
                        )

            suffix = resolved_path.suffix.lower()
            pil_image: Image.Image

            if suffix == ".pdf":
                try:
                    pdf = pdfium.PdfDocument(resolved_path)
                    total_pages = len(pdf)
                    if page_number < 1 or page_number > total_pages:
                        return ToolResult(
                            status=ToolStatus.ERROR,
                            error=f"Page number {page_number} is out of range for document (1 to {total_pages}).",
                        )
                    page = pdf[page_number - 1]
                    pil_image = page.render(scale=2.0).to_pil()
                except Exception as pdf_err:
                    return ToolResult(
                        status=ToolStatus.ERROR,
                        error=f"Failed to render PDF page for OCR: {pdf_err}",
                    )
            elif suffix in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}:
                try:
                    pil_image = Image.open(resolved_path)
                except Exception as img_err:
                    return ToolResult(
                        status=ToolStatus.ERROR,
                        error=f"Failed to open image file: {img_err}",
                    )
            else:
                return ToolResult(
                    status=ToolStatus.ERROR,
                    error=f"Unsupported file format for OCR: '{suffix}'. Expected an image (.png, .jpg, .webp, .tiff) or PDF (.pdf).",
                )

            pipeline = get_ocr_pipeline()
            ocr_res = pipeline.process_image(pil_image)

            if ocr_res.error is not None:
                return ToolResult(
                    status=ToolStatus.ERROR,
                    error=f"OCR processing failed [{ocr_res.error.code}]: {ocr_res.error.message}",
                    data={"ocr_error": ocr_res.error.model_dump(), "file_path": str(resolved_path)},
                )

            if ocr_res.engine in ("ocr_unavailable", "tesseract_unavailable", "vision_model_unavailable") and not ocr_res.text.strip():
                return ToolResult(
                    status=ToolStatus.ERROR,
                    error="OCR processing failed: No OCR engine is available (Tesseract is not installed and no local vision model is reachable).",
                    data={"engine": ocr_res.engine, "file_path": str(resolved_path)},
                )

            if not ocr_res.text.strip():
                return ToolResult(
                    status=ToolStatus.SUCCESS,
                    output="No readable text detected in the provided file.",
                    data={
                        "text": "",
                        "confidence": 0.0,
                        "engine": ocr_res.engine,
                        "file_path": str(resolved_path),
                        "page_number": page_number,
                    },
                )

            return ToolResult(
                status=ToolStatus.SUCCESS,
                output=ocr_res.text,
                data={
                    "text": ocr_res.text,
                    "confidence": ocr_res.confidence,
                    "engine": ocr_res.engine,
                    "file_path": str(resolved_path),
                    "source_filename": Path(file_path_str).name,
                    "page_number": page_number,
                },
            )
        except Exception as exc:
            logger.exception("OCR execution failed on file '%s': %s", file_path_str, exc)
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"OCR execution failed: {exc}",
            )

    async def execute_tool(
        self,
        name: str,
        input_data: dict[str, Any],
        user: User,
        session_id: str,
        db: AsyncSession | None = None,
    ) -> ToolResult:
        """Executes a tool with strict RBAC permission check and audit event emission."""
        start_time = time.perf_counter()
        tool = self.get_tool(name)

        if tool is None:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"Tool '{name}' not found in registry.",
            )

        # RBAC Permission Check
        if user.role not in tool.required_roles:
            logger.warning(
                "Access denied: User '%s' (role='%s') attempted to execute tool '%s' (required: %s)",
                user.username,
                user.role,
                name,
                tool.required_roles,
            )
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"Permission denied: Tool '{name}' requires one of the following roles: {sorted(tool.required_roles)}. Your role is '{user.role}'.",
            )

        result: ToolResult
        try:
            if name == "rag_search":
                handler_input = {**input_data, "_owner_user_id": None if user.role == "admin" else user.id}
            elif name in {"ocr_extract", "spreadsheet"}:
                handler_input = dict(input_data)
                handler_input.pop("_resolved_knowledge_path", None)
                file_path_str = str(input_data.get("file_path", "")).strip()
                if file_path_str and db is not None:
                    from sqlalchemy import desc, select

                    from app.knowledge.models import KnowledgeDocument

                    stmt = (
                        select(KnowledgeDocument)
                        .where(KnowledgeDocument.filename == Path(file_path_str).name)
                        .order_by(desc(KnowledgeDocument.created_at))
                    )
                    if user.role != "admin":
                        stmt = stmt.where(KnowledgeDocument.user_id == user.id)
                    doc = (await db.execute(stmt)).scalars().first()
                    if doc and doc.source_path:
                        handler_input["_resolved_knowledge_path"] = doc.source_path
            else:
                handler_input = input_data
            if inspect.iscoroutinefunction(tool.handler):
                raw_res = await tool.handler(handler_input, session_id, db=db)
            else:
                raw_res = tool.handler(handler_input, session_id)
            result = raw_res if isinstance(raw_res, ToolResult) else ToolResult(status=ToolStatus.SUCCESS, data=raw_res)
        except Exception as exc:
            logger.exception("Error executing tool '%s': %s", name, exc)
            result = ToolResult(
                status=ToolStatus.ERROR,
                error=f"Internal tool execution error: {exc}",
            )



        duration_ms = (time.perf_counter() - start_time) * 1000
        result.metadata["duration_ms"] = round(duration_ms, 2)
        result.metadata["tool_name"] = name
        result.metadata["session_id"] = session_id

        # Record audit event
        if db is not None:
            await emit_event(
                db=db,
                event_type="tool_executed",
                user_id=str(user.id),
                resource_type="tool",
                resource_id=name,
                outcome=result.status.value,
                detail={
                    "tool": name,
                    "session_id": session_id,
                    "duration_ms": round(duration_ms, 2),
                    "status": result.status.value,
                },
                summary=f"Executed tool '{name}' -> {result.status.value}",
            )

        return result


_registry_instance: ToolRegistry | None = None


def get_tool_registry() -> ToolRegistry:
    """Returns singleton ToolRegistry instance."""
    global _registry_instance
    if _registry_instance is None:
        _registry_instance = ToolRegistry()
    return _registry_instance
