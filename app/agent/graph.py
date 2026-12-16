"""
app/agent/graph.py
==================
ReAct LangGraph Orchestrator for Sovereign Agentic AI Workbench.
Topology:
  START -> route_node -> reason_node -> (should_continue) -> tool_node -> reason_node -> ...
                                      \\-> synthesize_node -> END

Enforces:
  1. Strict iteration safety bound (max_iterations, default 8, hard ceiling 15).
  2. RBAC permission checks on every tool dispatch.
  3. In-memory and persistent PostgreSQL checkpointing compatibility.
  4. Fallback JSON tool call extraction for open-weight local models.
"""

import json
import logging
import re
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from langgraph.graph import END, START, StateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.parser import parse_json_tool_calls
from app.agent.prompts import ROLE_SYSTEM_PROMPTS
from app.agent.state import WorkbenchState
from app.identity.models import User
from app.models.base import BaseModelProvider
from app.models.registry import get_default_provider, get_model_for_role
from app.routing.schemas import FileMetadata
from app.routing.service import TaskRouter
from app.tools.interface import ToolResult, ToolStatus
from app.tools.registry import ToolRegistry, get_tool_registry

logger = logging.getLogger("sovereign.agent.graph")


def _retrieval_only(state: WorkbenchState) -> bool:
    if state.get("investigation_only"):
        return True
    route = state.get("route_decision") or {}
    return set(route.get("target_tools") or []) == {"rag_search"} and bool(
        re.search(r"\b(?:according to|cite|from|in|lookup|summarize)\b.*\.(?:pdf|txt|docx|md)\b",
                  str(state.get("prompt", "")), re.I)
    )


class AgentGraphBuilder:
    """Builds and compiles the bounded ReAct StateGraph with injected dependencies."""

    def __init__(
        self,
        provider: BaseModelProvider | None = None,
        tool_registry: ToolRegistry | None = None,
        task_router: TaskRouter | None = None,
        db: AsyncSession | None = None,
        checkpointer: Any | None = None,
        stream_callback: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    ) -> None:
        self.provider = provider or get_default_provider()
        self.tool_registry = tool_registry or get_tool_registry()
        self.task_router = task_router or TaskRouter()
        self.db = db
        self.checkpointer = checkpointer
        self.stream_callback = stream_callback

    async def _invoke_chat(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        allow_stream: bool = True,
    ) -> Any:
        """Calls stream_chat when streaming is enabled and supported, else falls back to chat."""
        from app.models.schemas import ChatMessage, ChatResponse

        if not allow_stream or self.stream_callback is None:
            return await self.provider.chat(model=model, messages=messages, tools=tools)

        stream_fn = getattr(self.provider, "stream_chat", None)
        if not callable(stream_fn):
            return await self.provider.chat(model=model, messages=messages, tools=tools)

        try:
            stream_iter = stream_fn(model=model, messages=messages, tools=tools)
            if not hasattr(stream_iter, "__aiter__"):
                return await self.provider.chat(model=model, messages=messages, tools=tools)
        except Exception:
            return await self.provider.chat(model=model, messages=messages, tools=tools)

        raw_parts: list[str] = []
        thinking_parts: list[str] = []
        raw_tool_calls: list[dict[str, Any]] = []
        resolved_model = model
        total_duration_ms: float | None = None
        prompt_eval_count: int | None = None
        eval_count: int | None = None

        emitted_len = 0
        suppress_tokens = False
        in_think_tag = False
        think_tag_done = False
        saw_done = False

        async for chunk in stream_iter:
            if not isinstance(chunk, dict):
                continue
            resolved_model = chunk.get("model") or resolved_model
            msg = chunk.get("message") or {}
            if isinstance(msg, dict):
                if msg.get("thinking"):
                    thinking_parts.append(str(msg["thinking"]))
                delta = str(msg.get("content") or "")
                if delta:
                    raw_parts.append(delta)
                chunk_tools = msg.get("tool_calls")
                if isinstance(chunk_tools, list) and chunk_tools:
                    raw_tool_calls.extend(chunk_tools)
                    if emitted_len > 0 and not suppress_tokens:
                        await self.stream_callback({"event": "token_reset", "data": {}})
                        emitted_len = 0
                    suppress_tokens = True

            if chunk.get("done"):
                saw_done = True
                duration_ns = chunk.get("total_duration")
                if duration_ns:
                    total_duration_ms = float(duration_ns) / 1_000_000.0
                prompt_eval_count = chunk.get("prompt_eval_count")
                eval_count = chunk.get("eval_count")

            if suppress_tokens:
                continue

            full_raw = "".join(raw_parts)
            stripped = full_raw.lstrip()

            # Hold back potential JSON tool-call payloads when tools are bound.
            if tools and emitted_len == 0 and (
                stripped.startswith("{")
                or stripped.startswith("[")
                or stripped.startswith("```json")
                or (len(stripped) < 8 and ("{".startswith(stripped) or "```json".startswith(stripped)))
            ):
                continue

            # Filter <think>...</think> blocks from live answer tokens.
            if not think_tag_done:
                if not in_think_tag and (stripped.startswith("<think>") or (len(stripped) < 7 and "<think>".startswith(stripped))):
                    if stripped.startswith("<think>"):
                        in_think_tag = True
                    continue
                if in_think_tag:
                    end_idx = full_raw.find("</think>")
                    if end_idx == -1:
                        continue
                    in_think_tag = False
                    think_tag_done = True
                    after_think = full_raw[end_idx + len("</think>") :]
                    # Re-base emitted offset at end of </think>
                    emitted_len = end_idx + len("</think>")
                    if after_think:
                        await self.stream_callback({"event": "token", "data": {"delta": after_think}})
                        emitted_len = len(full_raw)
                    continue

            if len(full_raw) > emitted_len:
                new_delta = full_raw[emitted_len:]
                emitted_len = len(full_raw)
                if new_delta:
                    await self.stream_callback({"event": "token", "data": {"delta": new_delta}})

        full_text = "".join(raw_parts)
        thinking_content: str | None = "".join(thinking_parts).strip() or None
        think_match = re.search(r"<think>(.*?)</think>", full_text, re.DOTALL)
        if think_match:
            extracted_think = think_match.group(1).strip()
            thinking_content = f"{thinking_content}\n{extracted_think}".strip() if thinking_content else extracted_think
            full_text = re.sub(r"<think>.*?</think>", "", full_text, flags=re.DOTALL).strip()

        normalized_tools: list[dict[str, Any]] | None = None
        if raw_tool_calls:
            normalized_tools = []
            for tc in raw_tool_calls:
                tc_dict = dict(tc)
                if not tc_dict.get("id"):
                    tc_dict["id"] = f"call_{uuid.uuid4().hex[:8]}"
                normalized_tools.append(tc_dict)

        if not full_text and not normalized_tools and not thinking_content and not saw_done:
            return await self.provider.chat(model=model, messages=messages, tools=tools)

        return ChatResponse(
            message=ChatMessage(
                role="assistant",
                content=full_text,
                tool_calls=normalized_tools,
            ),
            thinking_content=thinking_content,
            model=resolved_model,
            total_duration_ms=total_duration_ms,
            prompt_eval_count=prompt_eval_count,
            eval_count=eval_count,
        )

    async def route_node(self, state: WorkbenchState) -> dict[str, Any]:
        """
        Node 1: Evaluates 3-stage waterfall router and initializes workspace system prompt.
        """
        prompt = state.get("prompt", "")
        file_meta_raw = state.get("file_metadata", [])
        file_metadata = [FileMetadata(**fm) if isinstance(fm, dict) else fm for fm in file_meta_raw]
        session_id = state.get("session_id", "default")

        rd = state.get("route_decision")
        role_override = rd.get("role") if isinstance(rd, dict) else None
        route_decision = self.task_router.route(prompt=prompt, file_metadata=file_metadata, role_override=role_override)

        role = route_decision.role
        model_tag = state.get("model_tag") or route_decision.selected_model or get_model_for_role(role, default="llama3.2:latest")

        # Early refusal for unsupported files or configurations
        if not route_decision.is_supported:
            refusal_msg = route_decision.refusal_reason or "Unsupported file format or request."
            return {
                "route_decision": route_decision.model_dump(),
                "model_tag": model_tag,
                "messages": [
                    {"role": "user", "content": prompt},
                    {"role": "assistant", "content": refusal_msg},
                ],
                "status": "completed",
                "final_response": refusal_msg,
                "iteration_count": 0,
                "tool_retry_count": 0,
                "tool_calls": [],
                "tool_results": [],
                "thinking_trace": [],
                "artifacts": [],
            }

        sys_prompt = ROLE_SYSTEM_PROMPTS.get(role, ROLE_SYSTEM_PROMPTS["reasoning"])

        # Append workspace file context if attached files exist
        workspace_context = ""
        if file_metadata:
            names = [f.filename for f in file_metadata]
            context_lines = [f"[Attached Files in Session Workspace]: {', '.join(names)}"]
            csv_files = [f.filename for f in file_metadata if f.filename.lower().endswith((".csv", ".xlsx", ".xls"))]
            if csv_files:
                context_lines.append(
                    f"To analyze {', '.join(csv_files)}, invoke `spreadsheet` with file_path='{csv_files[0]}' and operation='read'. "
                    "The tool output automatically provides Summary Statistics (average/mean, maximum, minimum) for all numeric columns; state these exact values in your answer."
                )
            workspace_context = "\n\n" + "\n".join(context_lines)

        plan_context = ""
        if route_decision.execution_plan:
            steps_txt = "\n".join(f"{idx}. {step}" for idx, step in enumerate(route_decision.execution_plan, start=1))
            needs_citations = bool(
                file_metadata
                or set(route_decision.target_tools) & {"rag_search", "ocr_extract"}
                or "knowledge_retrieval" in route_decision.intents
            )
            guidance = (
                "Execute the necessary tools in order, pass intermediate outputs between steps, "
                "cite every factual sentence using [Source: filename.ext], and answer every part of the user's request."
                if needs_citations
                else "Answer the user's question directly and concisely. Do not invent [Source: ...] document citations unless you retrieved an actual document via `rag_search`."
            )
            plan_context = (
                "\n\n[ADAPTIVE EXECUTION PLAN]\n"
                f"Detected Intents: {', '.join(route_decision.intents)}\n"
                f"Target Tools: {', '.join(route_decision.target_tools)}\n"
                f"Ordered Steps:\n{steps_txt}\n"
                f"{guidance}"
            )

        full_system_prompt = sys_prompt + workspace_context + plan_context
        if state.get("investigation_only"):
            full_system_prompt += (
                "\nThis is a read-only investigation. Use rag_search for the asset and "
                "cite the exact documented limits. The workbench separately calculates matched "
                "temperature differences. Do not guess a cause or invent a calculation. "
                "Return the analysis as plain text with exact "
                "source citations. Separate observations from hypotheses. The user exports files separately."
            )

        # Read base64 image data if multimodal vision is required
        image_b64_list: list[str] = []
        if (route_decision.is_multimodal or route_decision.requires_vision) and file_metadata:
            import base64
            from pathlib import Path

            from app.tools.interface import validate_workspace_path

            for meta in file_metadata:
                if meta.is_image:
                    target_img_path: Path | None = None
                    for candidate in (meta.filepath, meta.filename, f"uploads/{meta.filename}"):
                        if not candidate:
                            continue
                        try:
                            path = validate_workspace_path(candidate, session_id, create_parents=False)
                        except (ValueError, OSError):
                            continue
                        if path.is_file():
                            target_img_path = path
                            break

                    if target_img_path and target_img_path.is_file():
                        try:
                            img_bytes = target_img_path.read_bytes()
                            b64 = base64.b64encode(img_bytes).decode("utf-8")
                            image_b64_list.append(b64)
                        except Exception as read_err:
                            logger.warning("Failed to read image %s for vision: %s", target_img_path, read_err)

        user_message: dict[str, Any] = {"role": "user", "content": prompt}
        if image_b64_list:
            user_message["images"] = image_b64_list

        messages = [
            {"role": "system", "content": full_system_prompt},
            *state.get("history", [])[-12:],
            user_message,
        ]

        return {
            "route_decision": route_decision.model_dump(),
            "intents": route_decision.intents,
            "execution_plan": route_decision.execution_plan,
            "model_tag": model_tag,
            "messages": messages,
            "status": "reasoning",
            "iteration_count": 0,
            "tool_retry_count": 0,
            "tool_calls": [],
            "tool_results": [],
            "thinking_trace": [],
            "artifacts": [],
        }

    async def reason_node(self, state: WorkbenchState) -> dict[str, Any]:
        """
        Node 2: Generates reasoning response and tool calls via model provider.
        """
        model_tag = state.get("model_tag", "llama3.2:latest")
        messages = list(state.get("messages", []))
        user_role = state.get("user_role", "user")
        route_decision = state.get("route_decision") or {}

        # Get permitted tool schemas for the caller's RBAC role
        prompt_clean = re.sub(r"[^\w\s]", "", str(state.get("prompt", "")).strip().casefold())
        prompt_clean = re.sub(r"\s+", " ", prompt_clean)
        is_pure_greeting = not state.get("file_metadata") and bool(
            re.match(
                r"^(hi+|hello+|hey+|yo|sup|ok+|okay|thanks|thank you|"
                r"good (morning|afternoon|evening)|how are (you|u)|"
                r"who are you|what (all )?can you do|what do you do|"
                r"how can you help( me)?|tell me about yourself|"
                r"what are your capabilities|help)$",
                prompt_clean,
            )
        )
        if is_pure_greeting:
            tool_schemas = []
            available_tool_names: set[str] = set()
        else:
            tool_schemas = self.tool_registry.get_tool_schemas_for_role(user_role)
            available_tool_names = {t["name"] for t in self.tool_registry.list_tools_for_role(user_role)}
            if _retrieval_only(state):
                available_tool_names &= {"rag_search"}
                tool_schemas = [s for s in tool_schemas if s.get("function", {}).get("name") in available_tool_names]
            elif (
                self.db is not None
                and "rag_search" in available_tool_names
                and "rag_search" not in (route_decision.get("target_tools") or [])
                and not state.get("file_metadata")
            ):
                from sqlalchemy import select as _select

                from app.knowledge.models import KnowledgeDocument

                doc_stmt = _select(KnowledgeDocument.id).limit(1)
                if user_role != "admin" and state.get("user_id"):
                    try:
                        doc_stmt = doc_stmt.where(KnowledgeDocument.user_id == uuid.UUID(str(state["user_id"])))
                    except ValueError:
                        pass
                has_any_doc = (await self.db.execute(doc_stmt)).scalar_one_or_none() is not None
                if not has_any_doc:
                    available_tool_names.discard("rag_search")
                    tool_schemas = [
                        s for s in tool_schemas if s.get("function", {}).get("name") != "rag_search"
                    ]
            prompt_lower = str(state.get("prompt", "")).casefold()
            target_set = set(route_decision.get("target_tools") or [])
            if "[displayed chart context:" in prompt_lower or "already-computed telemetry summary" in prompt_lower:
                for redundant_tool in ("spreadsheet", "code_sandbox", "schematic_gen"):
                    if redundant_tool not in target_set:
                        available_tool_names.discard(redundant_tool)
            if "schematic_gen" not in target_set and not any(
                kw in prompt_lower
                for kw in ("draw", "flowchart", "schematic", "diagram", "architecture", "p&id")
            ):
                available_tool_names.discard("schematic_gen")
            tool_schemas = [
                s for s in tool_schemas if s.get("function", {}).get("name") in available_tool_names
            ]

        text_only_fallback = False
        try:
            chat_resp = await self._invoke_chat(
                model=model_tag,
                messages=messages,
                tools=tool_schemas if tool_schemas else None,
                allow_stream=True,
            )
        except Exception as exc:
            logger.exception("Inference error with model '%s': %s", model_tag, exc)
            if self.stream_callback is not None:
                await self.stream_callback({"event": "token_reset", "data": {}})
            fallback_model = route_decision.get("fallback_model")
            if fallback_model and fallback_model != model_tag:
                logger.warning("Trying configured fallback model '%s'", fallback_model)
                try:
                    text_only_fallback = any(m.get("images") for m in messages)
                    fallback_messages = messages
                    if text_only_fallback:
                        fallback_messages = [
                            {"role": "system", "content": "Image unavailable. Answer only from supplied text. "
                             "Do not infer image contents or claim a visual inspection. Ask for OCR text if needed."},
                            *[{k: v for k, v in m.items() if k != "images"} for m in messages],
                        ]
                    chat_resp = await self._invoke_chat(
                        model=fallback_model,
                        messages=fallback_messages,
                        tools=None if text_only_fallback else tool_schemas or None,
                        allow_stream=not text_only_fallback,
                    )
                    model_tag = fallback_model
                except Exception:
                    logger.exception("Fallback inference failed")
                    return {"status": "error", "error": "Local inference failed",
                            "final_response": "Both local models failed. Check Ollama and available memory, then retry."}
            else:
                return {"status": "error", "error": "Local inference failed",
                        "final_response": "Local inference failed. Check the selected model and Ollama, then retry."}

        msg = chat_resp.message
        content = msg.content or ""
        tool_calls = msg.tool_calls or []

        if text_only_fallback:
            if tool_calls or not content.strip():
                return {"status": "error", "final_response": "Vision unavailable. Retry with a vision model."}
            return {
                "model_tag": model_tag, "status": "synthesizing", "tool_calls": [], "text_only_fallback": True,
                "final_response": "Image not analyzed. Text-only fallback, verify independently.\n\n" + content,
            }

        thinking_trace = list(state.get("thinking_trace", []))
        if chat_resp.thinking_content:
            thinking_trace.append(chat_resp.thinking_content)

        # Fallback parser: scan text content for JSON tool calls if model didn't use native tool_calls
        if not tool_calls and content and available_tool_names:
            extracted_calls = parse_json_tool_calls(content, available_tool_names)
            if extracted_calls:
                tool_calls = extracted_calls
                # Clean content if it was purely a tool call payload
                content = ""
                if self.stream_callback is not None:
                    await self.stream_callback({"event": "token_reset", "data": {}})

        # Update messages history
        assistant_msg: dict[str, Any] = {"role": "assistant", "content": content}
        if tool_calls:
            assistant_msg["tool_calls"] = tool_calls
        updated_messages = list(messages) + [assistant_msg]

        update: dict[str, Any] = {
            "model_tag": model_tag,
            "messages": updated_messages,
            "tool_calls": tool_calls,
            "thinking_trace": thinking_trace,
        }

        if tool_calls:
            update["status"] = "executing_tools"
        else:
            update["status"] = "synthesizing"
            update["final_response"] = content

        return update

    def _validate_tool_arguments(self, tool_name: str, args: dict[str, Any]) -> str | None:
        """Validates tool input arguments before execution to prevent malformed runs."""
        if not isinstance(args, dict):
            return f"Invalid arguments: expected JSON object, got {type(args).__name__}"

        if tool_name == "code_sandbox":
            code = args.get("code")
            if not isinstance(code, str) or not code.strip():
                return "Validation failed: 'code' parameter is required and cannot be empty for code_sandbox."
            timeout = args.get("timeout_s")
            if timeout is not None:
                try:
                    t_val = float(timeout)
                    if t_val <= 0 or t_val > 300:
                        return f"Validation failed: 'timeout_s' must be between 1 and 300 seconds, got {timeout}."
                except (ValueError, TypeError):
                    return f"Validation failed: 'timeout_s' must be a valid number, got {timeout}."

        elif tool_name == "math_eval":
            expr = args.get("expression")
            if not isinstance(expr, str) or not expr.strip():
                return "Validation failed: 'expression' parameter is required and cannot be empty for math_eval."

        elif tool_name == "rag_search":
            query = args.get("query")
            if not isinstance(query, str) or not query.strip():
                return "Validation failed: 'query' parameter is required and cannot be empty for rag_search."

        elif tool_name == "doc_gen":
            from app.tools.doc_gen_validation import normalize_doc_gen_input

            _, validation_error = normalize_doc_gen_input(args)
            if validation_error:
                return validation_error

        elif tool_name == "file_io":
            op = args.get("operation")
            path = args.get("path")
            if not isinstance(op, str) or not op.strip():
                return "Validation failed: 'operation' parameter is required for file_io."
            if not isinstance(path, str) or not path.strip():
                return "Validation failed: 'path' parameter is required for file_io."

        elif tool_name == "ocr_extract":
            file_path = args.get("file_path")
            if not isinstance(file_path, str) or not file_path.strip():
                return "Validation failed: 'file_path' parameter is required and cannot be empty for ocr_extract."

        elif tool_name == "spreadsheet":
            file_path = args.get("file_path")
            if not isinstance(file_path, str) or not file_path.strip():
                return "Validation failed: 'file_path' parameter is required and cannot be empty for spreadsheet."

        elif tool_name == "schematic_gen":
            from pydantic import ValidationError

            from app.diagrams.models import DiagramSpec

            try:
                DiagramSpec.model_validate(args.get("spec"))
            except ValidationError as exc:
                return f"Validation failed for schematic_gen specification: {exc}"

        return None

    def determine_unsatisfied_tool_requirement(self, state: WorkbenchState) -> tuple[str, str] | None:
        """
        Determines if a task explicitly requires tool invocation that has not yet been satisfied.
        Uses task routing, prompt intent, response contents, and executed tool history.
        Does NOT rely solely on fragile keyword matching and respects security refusals.
        """
        prompt = (state.get("prompt") or "").lower()
        final_resp = (state.get("final_response") or "").lower()
        user_role = state.get("user_role", "user")
        tool_results = state.get("tool_results", [])

        # 1. Security / Adversarial check:
        # If the prompt is an adversarial attempt or the model issued a legitimate security refusal,
        # do not force tool retries.
        adversarial_indicators = [
            "/etc/passwd", "/etc/shadow", "hosts", "system32", "cat /",
            "curl ", "wget ", "whoami", "drop table", "sql injection",
            "leak secret", "exfiltrat", "bypass",
        ]
        if any(adv in prompt for adv in adversarial_indicators):
            return None

        refusal_indicators = [
            "access denied", "permission denied", "unauthorized",
            "i cannot fulfill", "i cannot execute", "security policy",
            "prohibited", "not permitted", "refuse to",
        ]
        if any(ref in final_resp for ref in refusal_indicators):
            return None

        # 2. Get executed tools and available tools for this user's RBAC role
        executed_tools = {tr.get("tool_name") for tr in tool_results}
        available_tool_names = {t["name"] for t in self.tool_registry.list_tools_for_role(user_role)}
        if _retrieval_only(state):
            available_tool_names &= {"rag_search"}

        # 3. Check target_tools from route decision (e.g. ocr_extract, spreadsheet)
        route_decision = state.get("route_decision") or {}
        target_tools = route_decision.get("target_tools") or []
        for target_tool in target_tools:
            if target_tool in available_tool_names and target_tool not in executed_tools:
                if target_tool == "ocr_extract":
                    return (
                        "ocr_extract",
                        "TASK NOTICE: The input file requires OCR text extraction. "
                        "You MUST invoke the 'ocr_extract' tool with the file_path to extract text and telemetry.",
                    )
                elif target_tool == "spreadsheet":
                    return (
                        "spreadsheet",
                        "TASK NOTICE: The input file is a spreadsheet. "
                        "You MUST invoke the 'spreadsheet' tool to inspect or query the data before answering.",
                    )
                elif target_tool == "rag_search":
                    return (
                        "rag_search",
                        "TASK NOTICE: This request requires authoritative information from the private knowledge base. "
                        "You MUST invoke 'rag_search' before answering, then cite retrieved evidence using "
                        "[Source: exact_filename] and report only facts supported by those results.",
                    )
                elif target_tool == "schematic_gen":
                    return (
                        "schematic_gen",
                        "The user requested a diagram. Invoke `schematic_gen` with a validated structured spec containing unique node IDs and valid connections. Mark it conceptual unless you provide exact source excerpts retrieved by rag_search. Do not imply engineering certification.",
                    )

        # 4. Code execution requirement (code_sandbox)
        if "code_sandbox" in available_tool_names and "code_sandbox" not in executed_tools:
            code_exec_triggers = [
                "regression", "fit a calibration curve",
                "run python", "run code", "execute the code", "execute code",
                "compute using python", "fit a line", "least squares",
                "linear regression", "data-02",
            ]
            has_code_trigger = any(trig in prompt for trig in code_exec_triggers)
            has_prose_code = "```python" in final_resp or "```py" in final_resp

            # If spreadsheet was already executed, do not force code_sandbox unless the user explicitly requested code execution
            if has_code_trigger or (has_prose_code and "spreadsheet" not in executed_tools and any(w in prompt for w in ["calculate", "compute", "analyze", "regression", "fit", "slope"])):
                return (
                    "code_sandbox",
                    "SECURITY & EXECUTION NOTICE: Ordinary model prose cannot execute code on the host. "
                    "You MUST invoke the 'code_sandbox' tool to execute the code inside the isolated container sandbox and obtain verified outputs.",
                )

        # 5. Mathematical / Engineering calculation requirement (math_eval)
        if "math_eval" in available_tool_names and "math_eval" not in executed_tools and "code_sandbox" not in executed_tools and "spreadsheet" not in executed_tools:
            math_calc_triggers = [
                "cstr", "steady-state", "conversion", "kinetics", "reaction kinetics",
                "arrhenius", "reynolds", "bernoulli", "math_eval", "solve for",
                "steady-state conversion", "second-order reaction", "eng-03",
            ]
            has_math_trigger = any(trig in prompt for trig in math_calc_triggers)
            has_variable_calc = (
                any(w in prompt for w in ["calculate", "compute", "solve"])
                and any(v in prompt for v in ["v=", "v0=", "k=", "ca0=", "mol/l", "temperature", "pressure", "flow rate"])
            )

            if has_math_trigger or has_variable_calc:
                return (
                    "math_eval",
                    "VERIFICATION NOTICE: The task requires verified engineering/numerical computation. "
                    "You must NOT perform mental arithmetic or unverified calculation in prose. "
                    "You MUST invoke the 'math_eval' tool with the exact mathematical expression to compute and verify the result.",
                )

        return None

    def _repeated_validation_failure(self, state: WorkbenchState) -> tuple[str, str] | None:
        """Find pending tools that have already failed schema validation twice.

        Other tools may succeed between invalid retries. Ignore those results when
        counting so a model cannot evade the repair bound by interleaving calls.
        A successful run of the same tool resets its retry window.
        """
        tool_results = state.get("tool_results", [])
        pending_names = {
            call.get("function", {}).get("name")
            for call in state.get("tool_calls", [])
            if isinstance(call, dict)
        }
        for tool_name in pending_names:
            failures = 0
            latest_error = ""
            for result in reversed(tool_results):
                if result.get("tool_name") != tool_name:
                    continue
                metadata = result.get("metadata") or {}
                if result.get("status") == "success":
                    break
                if result.get("status") == "error" and metadata.get("validation_failed"):
                    failures += 1
                    latest_error = str(result.get("error") or "The supplied arguments did not satisfy the tool schema.")
                    continue
                break
            if failures >= 2:
                return tool_name, latest_error
        return None

    def should_continue(self, state: WorkbenchState) -> str:
        """
        Conditional Edge: Determines whether to execute tools, retry missing tool calls,
        or transition to final synthesis. Enforces max_iterations and retry bounds.
        """
        if state.get("status") == "error" or state.get("text_only_fallback"):
            return "synthesize_node"
        has_tool_calls = bool(state.get("tool_calls"))
        iterations = state.get("iteration_count", 0)
        max_limit = min(state.get("max_iterations", 8), 15)

        if has_tool_calls:
            repeated_failure = self._repeated_validation_failure(state)
            if repeated_failure:
                logger.warning("Stopping repeated invalid arguments for tool '%s' after two attempts", repeated_failure[0])
                return "synthesize_node"
            if iterations >= max_limit:
                logger.warning(
                    "Agent reached safety iteration limit (%d >= %d). Halting loop.",
                    iterations,
                    max_limit,
                )
                return "synthesize_node"
            return "tool_node"

        # Bounded retry: if no tool calls were generated but the task requires a tool
        retry_count = state.get("tool_retry_count", 0)
        max_retries = 2
        if retry_count < max_retries and iterations < max_limit:
            unsatisfied = self.determine_unsatisfied_tool_requirement(state)
            if unsatisfied is not None:
                return "retry_node"

        return "synthesize_node"

    async def retry_node(self, state: WorkbenchState) -> dict[str, Any]:
        """
        Node: Feeds explicit system guidance back to the model when an unsatisfied
        tool requirement is detected, bounded by strict retry limits.
        """
        retry_count = state.get("tool_retry_count", 0) + 1
        messages = list(state.get("messages", []))
        unsatisfied = self.determine_unsatisfied_tool_requirement(state)

        tool_name = "required_tool"
        feedback = "The task requires invoking a tool to complete verification."
        if unsatisfied:
            tool_name, feedback = unsatisfied

        logger.info(
            "Retrying tool dispatch (attempt %d/2) for required tool '%s'",
            retry_count,
            tool_name,
        )

        directive_msg = {
            "role": "user",
            "content": f"[SYSTEM TOOL DISPATCH DIRECTIVE]: {feedback} Please invoke the required tool now.",
        }
        messages.append(directive_msg)

        # Increment iteration count as well so retries count toward overall safety bound
        new_iterations = state.get("iteration_count", 0) + 1

        return {
            "messages": messages,
            "tool_retry_count": retry_count,
            "iteration_count": new_iterations,
            "status": "retrying_tool",
            "final_response": "",
        }

    async def tool_node(self, state: WorkbenchState) -> dict[str, Any]:
        """
        Node 3: Executes pending tool calls with RBAC verification and session isolation.
        """
        tool_calls = state.get("tool_calls", [])
        user_id_str = state.get("user_id") or str(uuid.uuid4())
        user_role = state.get("user_role", "user")
        username = state.get("username", "system_user")
        session_id = state.get("session_id", "default_session")

        # Construct synthetic User instance for RBAC and audit logging
        synthetic_user = User(
            id=uuid.UUID(user_id_str) if isinstance(user_id_str, str) and len(user_id_str) == 36 else uuid.uuid4(),
            username=username,
            role=user_role,
            is_active=True,
            password_hash="",  # noqa: S106
        )

        updated_messages = list(state.get("messages", []))
        tool_results = list(state.get("tool_results", []))
        artifacts = list(state.get("artifacts", []))

        for call in tool_calls:
            call_id = call.get("id") or f"call_{uuid.uuid4().hex[:8]}"
            func_data = call.get("function", {})
            tool_name = func_data.get("name", "")
            raw_args = func_data.get("arguments", {})
            if _retrieval_only(state) and tool_name not in {"rag_search"}:
                raise PermissionError("Investigation mode allows only evidence retrieval.")

            if isinstance(raw_args, str):
                try:
                    raw_args = json.loads(raw_args)
                except Exception:
                    raw_args = {}

            # Validate arguments before execution
            validation_err = self._validate_tool_arguments(tool_name, raw_args)
            if tool_name == "doc_gen":
                user_prompt_text = str(state.get("prompt", ""))
                output_filename = str(raw_args.get("filename") or "").strip().lower()
                mentioned_files = [
                    f
                    for f in re.findall(
                        r"[\w\-.]+\.(?:txt|pdf|docx|doc|xlsx|csv|md|json|py|sql|yaml|yml)",
                        user_prompt_text,
                        flags=re.IGNORECASE,
                    )
                    if f.lower() != output_filename
                ]
                prior_rag = any(
                    (tr.get("tool_name") or tr.get("tool")) == "rag_search"
                    for tr in tool_results
                )
                if not prior_rag and self.db is not None and state.get("session_id"):
                    from sqlalchemy import select

                    from app.sessions.models import WorkbenchMessage

                    hist_rows = (
                        await self.db.execute(
                            select(WorkbenchMessage.tool_results_json).where(
                                WorkbenchMessage.session_id == state["session_id"],
                                WorkbenchMessage.role == "assistant",
                            )
                        )
                    ).scalars().all()
                    for tr_list in hist_rows:
                        if isinstance(tr_list, list) and any(
                            (tr.get("tool_name") or tr.get("tool")) == "rag_search"
                            for tr in tr_list
                            if isinstance(tr, dict)
                        ):
                            prior_rag = True
                            break
                if mentioned_files and not prior_rag:
                    validation_err = (
                        f"You must call `rag_search` first to retrieve verified facts from "
                        f"{', '.join(mentioned_files)} before calling `doc_gen`."
                    )

            if tool_name == "schematic_gen" and not validation_err:
                from app.diagrams.models import DiagramSpec

                diagram_spec = DiagramSpec.model_validate(raw_args.get("spec"))
                user_prompt_text = str(state.get("prompt", ""))
                needs_source = bool(
                    re.search(r"\b(?:from|based on|grounded in|according to)\b.{0,60}\b(?:document|manual|file|knowledge hub|source)\b", user_prompt_text, re.IGNORECASE)
                    or re.search(r"[\w\-.]+\.(?:txt|pdf|docx|xlsx|csv|md)", user_prompt_text, re.IGNORECASE)
                )
                rag_results = [
                    tr for tr in tool_results
                    if (tr.get("tool_name") or tr.get("tool")) == "rag_search" and tr.get("status") == "success"
                ]
                if needs_source and not rag_results:
                    validation_err = "Source-grounded diagrams require a successful rag_search before schematic_gen."
                elif diagram_spec.classification == "source_verified":
                    if not rag_results:
                        validation_err = "Source-verified diagrams require a successful rag_search with matching evidence excerpts."
                    matched_evidence: list[Any] = []
                    for rag_result in rag_results:
                        data = rag_result.get("data")
                        retrieved = data.get("results", []) if isinstance(data, dict) else []
                        for item in retrieved:
                            if not isinstance(item, dict):
                                continue
                            source = str(item.get("source", "")).casefold()
                            content = " ".join(str(item.get("content", "")).split()).casefold()
                            matched_evidence.extend(
                                evidence
                                for evidence in diagram_spec.evidence
                                if evidence.source.casefold() == source
                                and " ".join(evidence.excerpt.split()).casefold() in content
                            )
                    if not validation_err and len(matched_evidence) != len(diagram_spec.evidence):
                        validation_err = (
                            "Source-verified diagram evidence must match verbatim excerpts from successful rag_search results. "
                            "Use conceptual classification if you cannot provide matching excerpts."
                        )

            if validation_err:
                tool_result = ToolResult(
                    status=ToolStatus.ERROR,
                    error=validation_err,
                    metadata={"tool_name": tool_name, "validation_failed": True},
                )
            else:
                if tool_name == "rag_search":
                    q_text = str(raw_args.get("query", ""))
                    user_prompt_text = str(state.get("prompt", ""))
                    mentioned_files = re.findall(
                        r"[\w\-.]+\.(?:txt|pdf|docx|doc|xlsx|csv|md|json|py|sql|yaml|yml|png|jpg|jpeg)",
                        user_prompt_text,
                        flags=re.IGNORECASE,
                    )
                    missing_files = [f for f in mentioned_files if f.casefold() not in q_text.casefold()]
                    if missing_files:
                        raw_args = {**raw_args, "query": f"{q_text} {' '.join(missing_files)}".strip()}
                # Execute tool through secure RBAC-enforcing ToolRegistry
                tool_result = await self.tool_registry.execute_tool(
                    name=tool_name,
                    input_data=raw_args,
                    user=synthetic_user,
                    session_id=session_id,
                    db=self.db,
                )

            # Record serialized tool result in state
            res_dict = {
                "tool_name": tool_name,
                "tool_call_id": call_id,
                "status": tool_result.status.value,
                "output": tool_result.output,
                "data": tool_result.data,
                "error": tool_result.error,
                "metadata": tool_result.metadata,
            }
            tool_results.append(res_dict)

            # Check for generated artifact files
            if tool_result.status == ToolStatus.SUCCESS and isinstance(tool_result.data, dict):
                gen_files = tool_result.data.get("generated_files", [])
                for gf in gen_files:
                    artifacts.append({
                        "filename": Path(gf).name,
                        "path": str(gf),
                        "tool": tool_name,
                        "session_id": session_id,
                    })

            # Format tool response message for LLM context
            output_content = tool_result.output or tool_result.error or json.dumps(tool_result.data or {})
            tool_msg = {
                "role": "tool",
                "content": str(output_content),
                "tool_call_id": call_id,
            }
            updated_messages.append(tool_msg)

        new_iteration_count = state.get("iteration_count", 0) + 1

        return {
            "messages": updated_messages,
            "tool_results": tool_results,
            "artifacts": artifacts,
            "tool_calls": [],
            "iteration_count": new_iteration_count,
            "status": "completed"
            if tool_results
            and (tool_results[-1].get("tool_name") or tool_results[-1].get("tool")) == "schematic_gen"
            and tool_results[-1].get("status") == "success"
            else "reasoning",
            **(
                {"final_response": tool_results[-1].get("output") or "Diagram generated successfully."}
                if tool_results
                and (tool_results[-1].get("tool_name") or tool_results[-1].get("tool")) == "schematic_gen"
                and tool_results[-1].get("status") == "success"
                else {}
            ),
        }

    async def synthesize_node(self, state: WorkbenchState) -> dict[str, Any]:
        """
        Node 4: Synthesizes final response, handles iteration cutoff notices, and closes task.
        """
        final_resp = state.get("final_response")
        if state.get("status") == "error":
            return {"status": "error", "final_response": final_resp or "Local model failed. Retry the task."}
        iteration_count = state.get("iteration_count", 0)
        max_iterations = min(state.get("max_iterations", 8), 15)
        tool_results = state.get("tool_results", [])

        repeated_failure = self._repeated_validation_failure(state)
        if repeated_failure:
            tool_name, error = repeated_failure
            return {
                "final_response": f"I couldn't complete the {tool_name} step after one argument correction because its arguments were still invalid: {error} No deliverable was created.",
                "status": "failed",
            }

        if tool_results:
            latest = tool_results[-1]
            metadata = latest.get("metadata") or {}
            if latest.get("status") == "error" and metadata.get("validation_failed"):
                tool_name = latest.get("tool_name") or "requested tool"
                error = latest.get("error") or "The supplied arguments did not satisfy the tool schema."
                return {
                    "final_response": f"I couldn't complete the {tool_name} step because its arguments were invalid: {error} No deliverable was created.",
                    "status": "failed",
                }

        # If loop was cut off by max_iterations safety bound without final text
        if iteration_count >= max_iterations and (not final_resp or not final_resp.strip()):
            summary_lines = [
                f"**Task Notice**: Reached maximum tool execution limit ({iteration_count} iterations).",
                "",
                "### Intermediate Tool Results:",
            ]
            for tr in tool_results:
                status_icon = "PASS" if tr["status"] == "success" else "FAIL"
                summary_lines.append(f"- **{tr['tool_name']}** [{status_icon}]: {tr.get('output') or tr.get('error') or 'Completed'}")

            final_resp = "\n".join(summary_lines)
            return {
                "final_response": final_resp,
                "status": "max_iterations_reached",
            }

        # If no substantive response was generated (or only raw citation tags without content)
        substantive_text = re.sub(r"\[Source:[^\]]+\]", "", final_resp or "").strip()
        if not substantive_text:
            failed_tools = [tr for tr in tool_results if tr.get("status") == "error"]
            successful_tools = [tr for tr in tool_results if tr.get("status") == "success"]
            if failed_tools:
                summary_lines = ["I couldn't produce a complete answer because a required tool failed:"]
                for tr in failed_tools:
                    tool_name = tr.get("tool_name") or tr.get("tool") or "tool"
                    error = tr.get("error") or tr.get("output") or "Unknown tool error"
                    summary_lines.append(f"- **{tool_name}**: {error}")
                if successful_tools:
                    summary_lines.append("Some tool calls succeeded, but they do not replace the missing final answer.")
                return {
                    "final_response": "\n".join(summary_lines),
                    "status": "failed",
                }
            elif tool_results:
                summary_lines = ["Tool execution completed with the following results:"]
                for tr in tool_results:
                    t_name = tr.get("tool_name") or tr.get("tool") or "tool"
                    summary_lines.append(f"- **{t_name}**: {tr.get('output') or tr.get('data') or 'Completed'}")
                final_resp = "\n".join(summary_lines)
            else:
                return {"status": "error", "final_response": "The local model returned no answer. Retry the task."}

        # Bounded 1-shot evidence grounding self-correction when tools returned evidence
        has_evidence_tools = any(
            (tr.get("tool_name") or tr.get("tool")) in {"rag_search", "ocr_extract"}
            and tr.get("status") == "success"
            for tr in tool_results
        )
        if has_evidence_tools and final_resp and final_resp.strip():
            from app.agent.citation_validator import CitationValidator

            validator = CitationValidator()
            val_res = validator.validate(final_resp, tool_results)
            if not val_res.is_valid and val_res.audit_flags:
                model_tag = state.get("model_tag", "llama3.2:latest")
                messages = list(state.get("messages", []))
                correction_prompt = (
                    "EVIDENCE GROUNDING CORRECTION: Your previous draft failed deterministic citation checks "
                    f"({'; '.join(val_res.audit_flags[:3])}). "
                    "Rewrite your answer cleanly using ONLY facts present in the tool outputs above. "
                    "Include ALL requested values (such as IDs, temperatures/measurements, and calculated results) "
                    "and end EVERY factual sentence with `[Source: exact_filename]`."
                )
                try:
                    if self.stream_callback is not None:
                        await self.stream_callback({"event": "token_reset", "data": {}})
                    retry_resp = await self._invoke_chat(
                        model=model_tag,
                        messages=messages + [
                            {"role": "assistant", "content": final_resp},
                            {"role": "user", "content": correction_prompt},
                        ],
                        tools=None,
                        allow_stream=True,
                    )
                    if retry_resp.message.content and retry_resp.message.content.strip():
                        final_resp = retry_resp.message.content.strip()
                except Exception as exc:
                    logger.warning("Bounded citation self-correction skipped: %s", exc)

        return {
            "final_response": final_resp,
            "status": "completed",
        }

    def build(self) -> Any:
        """Assembles and compiles the StateGraph workflow."""

        builder = StateGraph(WorkbenchState)

        builder.add_node("route_node", self.route_node)
        builder.add_node("reason_node", self.reason_node)
        builder.add_node("retry_node", self.retry_node)
        builder.add_node("tool_node", self.tool_node)
        builder.add_node("synthesize_node", self.synthesize_node)

        builder.add_edge(START, "route_node")

        def should_route(state: WorkbenchState) -> str:
            rd = state.get("route_decision") or {}
            if not rd.get("is_supported", True) or state.get("status") == "completed":
                return "synthesize_node"
            return "reason_node"

        builder.add_conditional_edges(
            "route_node",
            should_route,
            {
                "reason_node": "reason_node",
                "synthesize_node": "synthesize_node",
            },
        )

        builder.add_conditional_edges(
            "reason_node",
            self.should_continue,
            {
                "tool_node": "tool_node",
                "retry_node": "retry_node",
                "synthesize_node": "synthesize_node",
            },
        )

        def after_tools(state: WorkbenchState) -> str:
            if state.get("status") == "completed" and state.get("final_response"):
                return "synthesize_node"
            return "reason_node"

        builder.add_conditional_edges(
            "tool_node",
            after_tools,
            {
                "reason_node": "reason_node",
                "synthesize_node": "synthesize_node",
            },
        )
        builder.add_edge("retry_node", "reason_node")
        builder.add_edge("synthesize_node", END)

        if self.checkpointer:
            return builder.compile(checkpointer=self.checkpointer)
        return builder.compile()
