"""
app/agent/citation_validator.py
===============================
Backend Citation & Hallucination Validator.
Verifies that all document sources, page numbers, and factual numerical claims cited in
an LLM agent's response are genuinely grounded in evidence chunks retrieved by RAG tools.
Distinguishes citation existence from claim-to-evidence support.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

logger = logging.getLogger("sovereign.agent.citation_validator")


class CitationSupportStatus(str, Enum):
    SUPPORTED = "SUPPORTED"
    UNSUPPORTED_NUMERIC = "UNSUPPORTED_NUMERIC"
    UNIT_MISMATCH = "UNIT_MISMATCH"
    FABRICATED_QUOTE = "FABRICATED_QUOTE"
    FABRICATED_SOURCE = "FABRICATED_SOURCE"
    FABRICATED_PAGE = "FABRICATED_PAGE"
    EMPTY_RETRIEVAL = "EMPTY_RETRIEVAL"
    UNVERIFIABLE_SEMANTIC = "UNVERIFIABLE_SEMANTIC"


@dataclass(frozen=True)
class Quantity:
    """Parsed numeric quantity with engineering unit and canonical SI-aligned value."""

    raw_text: str
    value: float
    unit: str
    family: str
    canonical_value: float
    canonical_unit: str
    sig_digits: int
    decimal_places: int
    start: int
    end: int


@dataclass
class CitationAuditDetail:
    citation_text: str
    source_file: str
    page_number: int | None
    associated_sentence: str
    status: CitationSupportStatus
    reason: str
    extracted_numbers: list[str] = field(default_factory=list)
    ground_truth_numbers: list[str] = field(default_factory=list)
    chunk_id: str | None = None
    document_id: str | None = None
    section: str | None = None
    chunk_content: str | None = None
    similarity: float = 0.0
    dense_similarity: float = 0.0
    dense_rank: int = 1
    sparse_score: float = 0.0
    sparse_rank: int = 1
    rrf_score: float = 0.0


@dataclass
class CitationValidationResult:
    is_valid: bool
    verified_citations: list[str] = field(default_factory=list)
    ungrounded_citations: list[str] = field(default_factory=list)
    retrieved_sources: list[str] = field(default_factory=list)
    details: list[CitationAuditDetail] = field(default_factory=list)
    conflicting_sources: list[str] = field(default_factory=list)
    sanitized_response: str = ""
    audit_flag: str | None = None
    audit_flags: list[str] = field(default_factory=list)


@dataclass
class EvidenceChunk:
    source: str
    page: int | None
    content: str
    numbers: set[str] = field(default_factory=set)
    quantities: list[Quantity] = field(default_factory=list)
    chunk_id: str | None = None
    document_id: str | None = None
    section: str | None = None
    similarity: float = 0.0
    dense_similarity: float = 0.0
    dense_rank: int = 1
    sparse_score: float = 0.0
    sparse_rank: int = 1
    rrf_score: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)


class CitationValidator:
    """
    Validates model citations and claim support against retrieved RAG evidence chunks.
    Ensures filename existence, page number authenticity, and numerical claim alignment.
    """

    CITATION_PATTERN = re.compile(
        r"[\[\(](?:Source(?:\s+\d+)?:?\s*)?([a-zA-Z0-9_\-\.]+\.(?:pdf|docx|xlsx|csv|txt|png|jpg|jpeg|webp|tiff|bmp))(?:\s*[,|]\s*(?:Page|p\.?):?\s*(\d+))?(?:[^\]\)]*)?[\]\)]",
        re.IGNORECASE,
    )
    REFERENCE_ID_PATTERN = re.compile(
        r"\[(?:Source|Document|Chunk)\s+ID\s*:\s*([^\]]+)\]",
        re.IGNORECASE,
    )
    QUOTED_TEXT_PATTERN = re.compile(r'[\"“]([^\"”]+)[\"”]')
    CLAIM_TOKEN_PATTERN = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]{2,}")
    CLAIM_STOP_WORDS = {
        "about", "according", "after", "also", "and", "are", "based", "because",
        "before", "being", "between", "both", "can", "could", "does", "document",
        "documents", "each", "from", "has", "have", "into", "its", "manual", "more",
        "not", "only", "other", "our", "over", "page", "reference", "report", "shall",
        "should", "source", "specifies", "states", "that", "the", "their", "there", "these",
        "they", "this", "those", "through", "under", "using", "was", "were", "what", "when",
        "where", "which", "while", "with", "would", "for", "how", "why", "listed",
        "specified", "give", "tell", "show", "find", "search", "asset", "unit", "system",
        "value", "information", "details", "here",
    }

    NUM_PATTERN = re.compile(r"\b\d+(?:\.\d+)?%?\b")

    # Matches signed, comma-grouped, or scientific-notation numbers with an engineering unit.
    # Bare C/F/K are only matched when directly attached to the number (no space),
    # whereas degree-sign (°C/°F) and 'deg C'/'deg F' and multi-letter units allow whitespace.
    QUANTITY_PATTERN = re.compile(
        r"(?<![A-Za-z0-9_])"
        r"(?P<num>[+-]?(?:(?:\d{1,3}(?:,\d{3})+)|\d+)(?:\.\d+)?(?:[eE][+-]?\d+)?)"
        r"(?:"
        r"(?P<unit_attached>(?:°\s*[CF]|deg\.?\s*[CF]|[CFK]))"
        r"|\s*(?P<unit_spaced>(?:°\s*[CF]|deg\.?\s*[CF]|mpa|kpa|bar|psi|n[·\-]?m|ft-?lbs?|lbf-?ft|rpm|hz|gpm|l/min|lpm))"
        r")"
        r"(?![A-Za-z0-9_-])",
        re.IGNORECASE,
    )

    _LINEAR_UNIT_SPECS: dict[str, tuple[str, str, float]] = {
        # Pressure -> canonical kPa
        "psi": ("pressure", "kpa", 6.894757293168361),
        "bar": ("pressure", "kpa", 100.0),
        "kpa": ("pressure", "kpa", 1.0),
        "mpa": ("pressure", "kpa", 1000.0),
        # Torque -> canonical Nm
        "nm": ("torque", "nm", 1.0),
        "ft-lb": ("torque", "nm", 1.3558179483314004),
        # Speed / Frequency -> canonical Hz
        "rpm": ("speed_freq", "hz", 1.0 / 60.0),
        "hz": ("speed_freq", "hz", 1.0),
        # Volumetric Flow -> canonical L/min
        "gpm": ("flow", "l/min", 3.785411784),
        "l/min": ("flow", "l/min", 1.0),
    }

    @staticmethod
    def _normalize_unit(raw_unit: str) -> str:
        u = re.sub(r"\s+", "", raw_unit.casefold()).replace("·", "").replace("deg.", "deg")
        if u in ("°c", "degc", "c"):
            return "degc"
        if u in ("°f", "degf", "f"):
            return "degf"
        if u == "k":
            return "k"
        if u in ("nm", "n-m"):
            return "nm"
        if u in ("ft-lb", "ftlb", "ft-lbs", "ftlbs", "lbf-ft", "lbfft"):
            return "ft-lb"
        if u in ("l/min", "lpm"):
            return "l/min"
        return u

    @staticmethod
    def _count_sig_digits_and_decimals(num_str: str) -> tuple[int, int]:
        mantissa = num_str.lstrip("+-").replace(",", "").split("e")[0].split("E")[0]
        decimals = len(mantissa.split(".")[1]) if "." in mantissa else 0
        digits_only = mantissa.replace(".", "").lstrip("0")
        sig_digits = len(digits_only) if digits_only else 1
        return sig_digits, decimals

    @classmethod
    def _to_canonical(cls, value: float, norm_unit: str) -> tuple[str, str, float] | None:
        if norm_unit == "degc":
            return ("temperature", "k", value + 273.15)
        if norm_unit == "degf":
            return ("temperature", "k", (value - 32.0) * 5.0 / 9.0 + 273.15)
        if norm_unit == "k":
            return ("temperature", "k", value)
        spec = cls._LINEAR_UNIT_SPECS.get(norm_unit)
        if spec is None:
            return None
        family, canon_unit, factor = spec
        return (family, canon_unit, value * factor)

    @classmethod
    def extract_quantities(cls, text: str) -> list[Quantity]:
        """Extract numeric quantities with engineering units and canonical values."""
        quantities: list[Quantity] = []
        for match in cls.QUANTITY_PATTERN.finditer(text):
            num_str = match.group("num")
            raw_unit = match.group("unit_attached") or match.group("unit_spaced") or ""
            norm_unit = cls._normalize_unit(raw_unit)
            try:
                value = float(num_str.replace(",", ""))
            except ValueError:
                continue
            canon = cls._to_canonical(value, norm_unit)
            if canon is None:
                continue
            family, canon_unit, canon_value = canon
            sig_digits, decimals = cls._count_sig_digits_and_decimals(num_str)
            quantities.append(
                Quantity(
                    raw_text=match.group(0).strip(),
                    value=value,
                    unit=norm_unit,
                    family=family,
                    canonical_value=canon_value,
                    canonical_unit=canon_unit,
                    sig_digits=sig_digits,
                    decimal_places=decimals,
                    start=match.start(),
                    end=match.end(),
                )
            )
        return quantities

    @staticmethod
    def _quantities_match(claim_q: Quantity, evidence_q: Quantity) -> bool:
        """Compare two Quantities in the same unit family using precision-aware tolerances."""
        if claim_q.family != evidence_q.family:
            return False

        # Temperature: absolute tolerance in Kelvin based on stated decimal precision (never relative on K)
        if claim_q.family == "temperature":
            if claim_q.unit == evidence_q.unit:
                return abs(claim_q.canonical_value - evidence_q.canonical_value) <= 1e-3
            step_in_k = (10.0 ** -claim_q.decimal_places) * (5.0 / 9.0 if claim_q.unit == "degf" else 1.0)
            abs_tol_k = max(0.5, min(1.0, 0.6 * step_in_k))
            return abs(claim_q.canonical_value - evidence_q.canonical_value) <= abs_tol_k

        # Same unit: tight relative tolerance
        if claim_q.unit == evidence_q.unit:
            denom = max(abs(evidence_q.canonical_value), 1e-12)
            return abs(claim_q.canonical_value - evidence_q.canonical_value) / denom <= 1e-3

        # Cross-unit: relative tolerance derived from claim's significant digits (ceiling 5%, floor 0.1%)
        rel_tol = min(0.05, max(1e-3, 0.5 * (10.0 ** -(claim_q.sig_digits - 1))))
        denom = max(abs(evidence_q.canonical_value), 1e-12)
        return abs(claim_q.canonical_value - evidence_q.canonical_value) / denom <= rel_tol

    @classmethod
    def extract_numbers(cls, text: str, excluded_spans: list[tuple[int, int]] | None = None) -> set[str]:
        """Extracts normalized unitless numeric tokens from text, skipping excluded quantity spans."""
        tokens = set()
        for match in cls.NUM_PATTERN.finditer(text):
            if excluded_spans and any(s <= match.start() and match.end() <= e for s, e in excluded_spans):
                continue
            val = match.group(0).strip()
            clean = val.rstrip(".")
            if clean:
                tokens.add(clean)
        return tokens

    def extract_evidence_chunks(self, tool_results: list[dict[str, Any]]) -> list[EvidenceChunk]:
        """Extract only structured chunks returned by this request's RAG operation."""
        chunks: list[EvidenceChunk] = []

        for res in tool_results:
            tool_name = res.get("tool_name") or res.get("tool")
            if tool_name == "ocr_extract" and res.get("status") == "success":
                data = res.get("data")
                if isinstance(data, dict):
                    src_raw = str(data.get("source_filename") or data.get("file_path") or "").strip()
                    src = src_raw.replace("\\", "/").rsplit("/", 1)[-1].casefold()
                    content = str(data.get("text") or res.get("output") or "").strip()
                    page = data.get("page_number")
                    page_int = int(page) if page is not None and str(page).isdigit() else None
                    if src and content:
                        chunk_quantities = self.extract_quantities(content)
                        chunks.append(
                            EvidenceChunk(
                                source=src,
                                page=page_int,
                                content=content,
                                numbers=self.extract_numbers(content),
                                quantities=chunk_quantities,
                                section="ocr_extract",
                            )
                        )
                continue
            if tool_name != "rag_search":
                continue
            data = res.get("data")
            if isinstance(data, dict):
                results = data.get("results")
                if isinstance(results, list):
                    for item in results:
                        if isinstance(item, dict):
                            src_raw = str(item.get("source") or item.get("filename") or "").strip()
                            src = src_raw.replace("\\", "/").rsplit("/", 1)[-1].casefold()
                            page = item.get("page")
                            page_int = int(page) if page is not None and str(page).isdigit() else None
                            content = str(item.get("content") or "")
                            chunk_id = str(item.get("chunk_id")) if item.get("chunk_id") else None
                            doc_id = str(item.get("document_id")) if item.get("document_id") else None
                            section = str(item.get("section") or "") if item.get("section") else None
                            sim = float(item.get("similarity") or 0.0)
                            dense_sim = float(item.get("dense_similarity") or 0.0)
                            dense_rank = int(item.get("dense_rank") or 1)
                            sparse_score = float(item.get("sparse_score") or 0.0)
                            sparse_rank = int(item.get("sparse_rank") or 1)
                            rrf_score = float(item.get("rrf_score") or 0.0)
                            raw_meta = item.get("metadata")
                            meta: dict[str, Any] = dict(raw_meta) if isinstance(raw_meta, dict) else {}
                            if src and content:
                                chunk_quantities = self.extract_quantities(content)
                                chunks.append(
                                    EvidenceChunk(
                                        source=src,
                                        page=page_int,
                                        content=content,
                                        numbers=self.extract_numbers(content),
                                        quantities=chunk_quantities,
                                        chunk_id=chunk_id,
                                        document_id=doc_id,
                                        section=section,
                                        similarity=sim,
                                        dense_similarity=dense_sim,
                                        dense_rank=dense_rank,
                                        sparse_score=sparse_score,
                                        sparse_rank=sparse_rank,
                                        rrf_score=rrf_score,
                                        metadata=meta,
                                    )
                                )

        return chunks

    @classmethod
    def _claim_tokens(cls, text: str) -> set[str]:
        """Return informative lexical tokens for conservative claim/evidence linkage."""
        return {
            token.casefold()
            for token in cls.CLAIM_TOKEN_PATTERN.findall(text)
            if token.casefold() not in cls.CLAIM_STOP_WORDS
        }

    @classmethod
    def _claim_has_lexical_support(cls, claim: str, evidence: str) -> bool:
        """Reject citations with no meaningful subject overlap in retrieved text.

        This is a deterministic relevance screen, not a semantic entailment proof.
        """
        claim_tokens = cls._claim_tokens(claim)
        evidence_tokens = cls._claim_tokens(evidence)
        if not claim_tokens:
            return False
        overlap = len(claim_tokens & evidence_tokens)
        return overlap > 0 and overlap / len(claim_tokens) >= 0.5

    @staticmethod
    def _normalized_quote(text: str) -> str:
        return " ".join(text.casefold().split())

    def extract_citations(self, text: str) -> list[str]:
        """Extracts unique cited source document names from generated response text."""
        citations: set[str] = set()
        for match in self.CITATION_PATTERN.finditer(text):
            src = match.group(1).strip().strip("'\"` ").lower()
            if src and "." in src:
                citations.add(src)
        return sorted(citations)

    def extract_ground_truth_sources(self, tool_results: list[dict[str, Any]]) -> set[str]:
        """Extracts unique document filenames returned in session tool results."""
        chunks = self.extract_evidence_chunks(tool_results)
        return {c.source for c in chunks}

    def build_retrieved_excerpt(
        self,
        question: str,
        tool_results: list[dict[str, Any]],
        *,
        minimum_overlap: float = 0.2,
        maximum_characters: int = 800,
    ) -> tuple[str, str] | None:
        """Select a verbatim sentence from request-local RAG evidence for safe fallback.

        This is used only when the model's answer fails citation validation. It does
        not paraphrase or synthesize facts: the source sentence must itself overlap
        with the user's informative terms and is validated again before display.
        """
        question_tokens = self._claim_tokens(question)
        if not question_tokens:
            return None

        candidates: list[tuple[float, float, str, str]] = []
        for chunk in self.extract_evidence_chunks(tool_results):
            for raw_sentence in re.split(r"[\r\n]+|(?<=[.!?])\s+", chunk.content.strip()):
                sentence = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", raw_sentence).strip()
                if not sentence or len(sentence) > maximum_characters:
                    continue
                sentence_tokens = self._claim_tokens(sentence)
                if not sentence_tokens:
                    continue
                shared = len(question_tokens & sentence_tokens)
                overlap = shared / len(question_tokens)
                if overlap >= minimum_overlap or shared >= 2 or (shared >= 1 and any(ch.isdigit() for ch in sentence)):
                    candidates.append((overlap, chunk.similarity, sentence, chunk.source))

        if not candidates:
            return None
        _, _, sentence, source = max(candidates, key=lambda item: (item[0], item[1]))
        return sentence, source

    def build_tabular_extreme_answer(
        self,
        question: str,
        tool_results: list[dict[str, Any]],
    ) -> str | None:
        """Derive a requested table maximum/minimum only from matched rows and RAG evidence.

        Local models sometimes fail to synthesize a result even when the spreadsheet and
        Knowledge Hub tools both returned it. This conservative fallback supports explicit
        extrema over a named numeric column and cites only a retrieved chunk containing
        every value from the selected row.
        """
        normalized_question = question.casefold()
        want_max = bool(re.search(r"\b(max(?:imum)?|highest|peak)\b", normalized_question))
        want_min = bool(re.search(r"\b(min(?:imum)?|lowest)\b", normalized_question))
        if want_max == want_min:
            return None

        rag_chunks = self.extract_evidence_chunks(tool_results)
        if not rag_chunks:
            return None

        for result in tool_results:
            if (result.get("tool_name") or result.get("tool")) != "spreadsheet" or result.get("status") != "success":
                continue
            rows = result.get("data")
            if not isinstance(rows, list) or not rows or not all(isinstance(row, dict) for row in rows):
                continue

            columns = [
                str(key)
                for key in rows[0]
                if isinstance(rows[0].get(key), int | float)
                and not isinstance(rows[0].get(key), bool)
            ]
            requested = [
                column for column in columns
                if re.search(rf"(?<![\w]){re.escape(column.casefold())}(?![\w])", normalized_question)
            ]
            if len(requested) != 1:
                continue
            column = requested[0]

            numeric_rows: list[tuple[float, dict[str, Any]]] = []
            for row in rows:
                try:
                    numeric_rows.append((float(row[column]), row))
                except (TypeError, ValueError):
                    continue
            if not numeric_rows:
                continue
            extreme, chosen_row = (max if want_max else min)(numeric_rows, key=lambda item: item[0])
            value = chosen_row[column]
            timestamp_key = next(
                (str(key) for key in chosen_row if re.search(r"time|date", str(key), re.IGNORECASE)),
                None,
            )

            row_values = [str(cell).strip().casefold() for cell in chosen_row.values() if cell is not None]
            row_text = "| " + " | ".join(row_values) + " |"
            for chunk in rag_chunks:
                evidence_text = " ".join(chunk.content.casefold().split())
                if row_text not in evidence_text:
                    continue
                timestamp_clause = f" at {chosen_row[timestamp_key]}" if timestamp_key else ""
                direction = "maximum" if want_max else "minimum"
                answer = f"The {direction} {column} was {value}{timestamp_clause} [Source: {chunk.source}]."
                if self.validate(answer, tool_results).is_valid:
                    return answer
        return None

    def detect_conflicting_evidence(self, chunks: list[EvidenceChunk]) -> list[str]:
        """Detects whether multiple chunks for the same source and section contain divergent numeric telemetry."""
        conflicts: list[str] = []
        by_source_and_sec: dict[tuple[str, str], list[EvidenceChunk]] = {}
        for c in chunks:
            sec = (c.section or "").strip().lower()
            by_source_and_sec.setdefault((c.source, sec), []).append(c)

        for (src, sec), src_chunks in by_source_and_sec.items():
            if len(src_chunks) > 1:
                all_nums = [c.numbers for c in src_chunks if c.numbers]
                if len(all_nums) >= 2 and all_nums[0] != all_nums[1]:
                    diff = all_nums[0].symmetric_difference(all_nums[1])
                    if diff:
                        sec_label = f" (section '{sec}')" if sec else ""
                        conflicts.append(
                            f"Source '{src}'{sec_label} contains divergent numerical specifications: {sorted(diff)}"
                        )
        return conflicts

    def validate(
        self,
        response_text: str,
        tool_results: list[dict[str, Any]],
    ) -> CitationValidationResult:
        """
        Comprehensive validation of citations, page references, and numerical claims
        against session tool evidence.
        """
        if not response_text:
            return CitationValidationResult(is_valid=True, sanitized_response=response_text)

        chunks = self.extract_evidence_chunks(tool_results)
        chunks_by_source: dict[str, list[EvidenceChunk]] = {}
        for c in chunks:
            chunks_by_source.setdefault(c.source.casefold(), []).append(c)
        ground_truth_sources = {c.source for c in chunks}
        conflicts = self.detect_conflicting_evidence(chunks)

        # Grounded numeric outputs from successful math_eval tool calls
        math_eval_numbers: set[str] = set()
        for res in tool_results:
            tname = res.get("tool_name") or res.get("tool")
            if tname == "math_eval" and res.get("status") == "success":
                out_str = str(res.get("output") or "")
                math_eval_numbers.update(self.extract_numbers(out_str))
                try:
                    num_val = float(out_str.strip())
                    for dec in range(0, 5):
                        formatted = f"{num_val:.{dec}f}".rstrip("0").rstrip(".") if dec > 0 else f"{num_val:.0f}"
                        if formatted:
                            math_eval_numbers.add(formatted)
                except (ValueError, TypeError):
                    pass

        # Split response into sentences for granular claim attribution
        raw_sentences = re.split(r"(?<=[.!?])\s+", response_text)
        details: list[CitationAuditDetail] = []
        verified: list[str] = []
        ungrounded: list[str] = []
        audit_flags: list[str] = []

        total_citations_found = 0

        for sent in raw_sentences:
            matches = list(self.CITATION_PATTERN.finditer(sent))
            id_matches = list(self.REFERENCE_ID_PATTERN.finditer(sent))
            total_citations_found += len(id_matches)
            for id_match in id_matches:
                identifier = id_match.group(1).strip()
                ungrounded.append(f"identifier:{identifier}")
                audit_flags.append("CITATION_VERIFICATION_FAILURE: model-supplied source identifiers are not provenance")
                details.append(
                    CitationAuditDetail(
                        citation_text=id_match.group(0),
                        source_file=f"identifier:{identifier}",
                        page_number=None,
                        associated_sentence=sent,
                        status=CitationSupportStatus.FABRICATED_SOURCE,
                        reason="Document and chunk identifiers must come from retrieval metadata, not model-written text.",
                    )
                )
            # Precompute union of cited chunks in this sentence for multi-source synthesis claims
            sent_cited_chunks: list[EvidenceChunk] = []
            claim_without_any_cits = sent
            for m_all in matches:
                claim_without_any_cits = claim_without_any_cits.replace(m_all.group(0).strip(), "")
                s_key = m_all.group(1).strip().strip("'\"` ").replace("\\", "/").rsplit("/", 1)[-1].casefold()
                sent_cited_chunks.extend(chunks_by_source.get(s_key, []))

            for match in matches:
                total_citations_found += 1
                raw_cit = match.group(0).strip()
                src_file = match.group(1).strip().strip("'\"` ").replace("\\", "/").rsplit("/", 1)[-1].casefold()
                page_str = match.group(2) if len(match.groups()) >= 2 and match.group(2) else None
                page_num = int(page_str) if page_str and page_str.isdigit() else None

                # Extract quantities and unitless numbers from the claim portion (excluding citation blocks)
                claim_text = claim_without_any_cits
                sent_quantities = self.extract_quantities(claim_text)
                sent_qty_spans = [(q.start, q.end) for q in sent_quantities]
                sent_numbers = self.extract_numbers(claim_text)
                sent_unitless_numbers = self.extract_numbers(claim_text, excluded_spans=sent_qty_spans)

                # 1. Empty retrieval check
                if not chunks:
                    status = CitationSupportStatus.EMPTY_RETRIEVAL
                    reason = "No documents were retrieved by RAG, but response asserts source citations."
                    ungrounded.append(src_file)
                    flag = f"CITATION_VERIFICATION_FAILURE: Empty retrieval for citation '{raw_cit}'"
                    audit_flags.append(flag)
                    details.append(
                        CitationAuditDetail(
                            citation_text=raw_cit,
                            source_file=src_file,
                            page_number=page_num,
                            associated_sentence=sent,
                            status=status,
                            reason=reason,
                            extracted_numbers=sorted(sent_numbers),
                        )
                    )
                    continue

                # 2. Fabricated source file check
                matching_chunks = [c for c in chunks if c.source.casefold() == src_file]
                if not matching_chunks:
                    status = CitationSupportStatus.FABRICATED_SOURCE
                    reason = f"Source '{src_file}' was not found in retrieved session evidence {sorted(ground_truth_sources)}."
                    ungrounded.append(src_file)
                    flag = f"CITATION_VERIFICATION_FAILURE: Fabricated source '{src_file}'"
                    audit_flags.append(flag)
                    details.append(
                        CitationAuditDetail(
                            citation_text=raw_cit,
                            source_file=src_file,
                            page_number=page_num,
                            associated_sentence=sent,
                            status=status,
                            reason=reason,
                            extracted_numbers=sorted(sent_numbers),
                        )
                    )
                    continue

                # 3. Fabricated page number check
                best_chunk = None
                if matching_chunks:
                    if page_num is not None:
                        for c in matching_chunks:
                            if c.page == page_num:
                                best_chunk = c
                                break
                    if best_chunk is None:
                        best_chunk = matching_chunks[0]

                if page_num is not None:
                    pages_present = {c.page for c in matching_chunks if c.page is not None}
                    if page_num not in pages_present:
                        status = CitationSupportStatus.FABRICATED_PAGE
                        reason = f"Source '{src_file}' was retrieved, but cited page {page_num} is absent from retrieved pages {sorted(pages_present)}."
                        ungrounded.append(f"{src_file}:p{page_num}")
                        flag = f"CITATION_VERIFICATION_FAILURE: Fabricated page {page_num} for '{src_file}'"
                        audit_flags.append(flag)
                        details.append(
                            CitationAuditDetail(
                                citation_text=raw_cit,
                                source_file=src_file,
                                page_number=page_num,
                                associated_sentence=sent,
                                status=status,
                                reason=reason,
                                extracted_numbers=sorted(sent_numbers),
                                ground_truth_numbers=sorted(set().union(*(c.numbers for c in matching_chunks))),
                                chunk_id=best_chunk.chunk_id if best_chunk else None,
                                document_id=best_chunk.document_id if best_chunk else None,
                                section=best_chunk.section if best_chunk else None,
                                chunk_content=best_chunk.content if best_chunk else None,
                                similarity=best_chunk.similarity if best_chunk else 0.0,
                                dense_similarity=best_chunk.dense_similarity if best_chunk else 0.0,
                                dense_rank=best_chunk.dense_rank if best_chunk else 1,
                                sparse_score=best_chunk.sparse_score if best_chunk else 0.0,
                                sparse_rank=best_chunk.sparse_rank if best_chunk else 1,
                                rrf_score=best_chunk.rrf_score if best_chunk else 0.0,
                            )
                        )
                        continue

                # 4. Numerical & unit-aware claim grounding check
                target_chunks = [c for c in matching_chunks if (page_num is None or c.page == page_num or c.page is None)]
                claim_tokens = self._claim_tokens(claim_text)
                target_best_chunk = (
                    max(
                        target_chunks,
                        key=lambda chunk: (
                            len(sent_numbers & chunk.numbers),
                            len(claim_tokens & self._claim_tokens(chunk.content)),
                            chunk.similarity,
                        ),
                    )
                    if target_chunks
                    else best_chunk
                )
                combined_chunks = sent_cited_chunks if len(matches) > 1 and sent_cited_chunks else target_chunks
                gt_numbers: set[str] = (
                    set().union(*(c.numbers for c in combined_chunks)) if combined_chunks else set()
                ) | math_eval_numbers
                gt_quantities: list[Quantity] = [q for c in combined_chunks for q in c.quantities] if combined_chunks else []

                unit_mismatches: list[str] = []
                unsupported_qty_texts: list[str] = []
                for cq in sent_quantities:
                    if any(self._quantities_match(cq, gq) for gq in gt_quantities):
                        continue
                    has_raw_value_different_unit = any(
                        cq.unit != gq.unit
                        and abs(cq.value - gq.value) / max(abs(gq.value), 1e-12) <= 1e-3
                        for gq in gt_quantities
                    )
                    if has_raw_value_different_unit:
                        unit_mismatches.append(cq.raw_text)
                    else:
                        # Allow bare-number match only when source had no Quantity in that unit (e.g. '105 C' or math_eval)
                        cq_nums = self.extract_numbers(cq.raw_text)
                        has_same_unit_gt = any(gq.unit == cq.unit for gq in gt_quantities)
                        if not has_same_unit_gt and not cq.raw_text.lstrip().startswith("-") and cq_nums and cq_nums.issubset(gt_numbers):
                            continue
                        unsupported_qty_texts.append(cq.raw_text)

                unsupported_nums = sent_unitless_numbers.difference(gt_numbers)
                if unit_mismatches:
                    status = CitationSupportStatus.UNIT_MISMATCH
                    reason = f"Sentence asserts quantities {unit_mismatches} whose units conflict with retrieved evidence."
                    ungrounded.append(f"{src_file}(unit_mismatch={unit_mismatches})")
                    flag = f"CITATION_VERIFICATION_FAILURE: Unit mismatch {unit_mismatches} for '{src_file}'"
                    audit_flags.append(flag)
                    details.append(
                        CitationAuditDetail(
                            citation_text=raw_cit,
                            source_file=src_file,
                            page_number=page_num,
                            associated_sentence=sent,
                            status=status,
                            reason=reason,
                            extracted_numbers=sorted(sent_numbers | {q.raw_text for q in sent_quantities}),
                            ground_truth_numbers=sorted(gt_numbers),
                            chunk_id=target_best_chunk.chunk_id if target_best_chunk else None,
                            document_id=target_best_chunk.document_id if target_best_chunk else None,
                            section=target_best_chunk.section if target_best_chunk else None,
                            chunk_content=target_best_chunk.content if target_best_chunk else None,
                            similarity=target_best_chunk.similarity if target_best_chunk else 0.0,
                            dense_similarity=target_best_chunk.dense_similarity if target_best_chunk else 0.0,
                            dense_rank=target_best_chunk.dense_rank if target_best_chunk else 1,
                            sparse_score=target_best_chunk.sparse_score if target_best_chunk else 0.0,
                            sparse_rank=target_best_chunk.sparse_rank if target_best_chunk else 1,
                            rrf_score=target_best_chunk.rrf_score if target_best_chunk else 0.0,
                        )
                    )
                    continue

                all_unsupported = sorted(unsupported_nums | set(unsupported_qty_texts))
                if all_unsupported:
                    status = CitationSupportStatus.UNSUPPORTED_NUMERIC
                    reason = f"Sentence asserts numerical values {all_unsupported} that do not exist in retrieved chunk content."
                    ungrounded.append(f"{src_file}(unsupported_numbers={all_unsupported})")
                    flag = f"CITATION_VERIFICATION_FAILURE: Unsupported numbers {all_unsupported} for '{src_file}'"
                    audit_flags.append(flag)
                    details.append(
                        CitationAuditDetail(
                            citation_text=raw_cit,
                            source_file=src_file,
                            page_number=page_num,
                            associated_sentence=sent,
                            status=status,
                            reason=reason,
                            extracted_numbers=sorted(sent_numbers),
                            ground_truth_numbers=sorted(gt_numbers),
                            chunk_id=target_best_chunk.chunk_id if target_best_chunk else None,
                            document_id=target_best_chunk.document_id if target_best_chunk else None,
                            section=target_best_chunk.section if target_best_chunk else None,
                            chunk_content=target_best_chunk.content if target_best_chunk else None,
                            similarity=target_best_chunk.similarity if target_best_chunk else 0.0,
                            dense_similarity=target_best_chunk.dense_similarity if target_best_chunk else 0.0,
                            dense_rank=target_best_chunk.dense_rank if target_best_chunk else 1,
                            sparse_score=target_best_chunk.sparse_score if target_best_chunk else 0.0,
                            sparse_rank=target_best_chunk.sparse_rank if target_best_chunk else 1,
                            rrf_score=target_best_chunk.rrf_score if target_best_chunk else 0.0,
                        )
                    )
                    continue

                evidence_text = "\n".join(chunk.content for chunk in target_chunks)
                quoted_phrases = [
                    self._normalized_quote(value)
                    for value in self.QUOTED_TEXT_PATTERN.findall(claim_text)
                ]
                normalized_evidence = self._normalized_quote(evidence_text)
                if any(not phrase or phrase not in normalized_evidence for phrase in quoted_phrases):
                    status = CitationSupportStatus.FABRICATED_QUOTE
                    reason = "Quoted wording is not present in the cited retrieved chunk text."
                    ungrounded.append(f"{src_file}(unverified_quote)")
                    audit_flags.append(f"CITATION_VERIFICATION_FAILURE: fabricated quotation for '{src_file}'")
                    details.append(
                        CitationAuditDetail(
                            citation_text=raw_cit,
                            source_file=src_file,
                            page_number=page_num,
                            associated_sentence=sent,
                            status=status,
                            reason=reason,
                            extracted_numbers=sorted(sent_numbers),
                            ground_truth_numbers=sorted(gt_numbers),
                            chunk_id=target_best_chunk.chunk_id if target_best_chunk else None,
                            document_id=target_best_chunk.document_id if target_best_chunk else None,
                            section=target_best_chunk.section if target_best_chunk else None,
                            chunk_content=target_best_chunk.content if target_best_chunk else None,
                        )
                    )
                    continue

                claim_tokens = self._claim_tokens(claim_text)
                target_evidence_tokens = self._claim_tokens(evidence_text)
                combined_evidence_text = "\n".join(c.content for c in combined_chunks)
                evidence_tokens = self._claim_tokens(combined_evidence_text)
                overlap = claim_tokens & evidence_tokens
                target_overlap = claim_tokens & target_evidence_tokens
                min_ratio = 0.35 if (sent_numbers and len(overlap) >= 2) else 0.5
                if not claim_tokens or not target_overlap or not overlap or len(overlap) / len(claim_tokens) < min_ratio:
                    status = CitationSupportStatus.UNVERIFIABLE_SEMANTIC
                    reason = "The cited chunk has insufficient informative-word overlap with the claim; semantic entailment is not established."
                    ungrounded.append(f"{src_file}(claim_not_lexically_linked)")
                    audit_flags.append(f"CITATION_VERIFICATION_FAILURE: claim not linked to evidence for '{src_file}'")
                    details.append(
                        CitationAuditDetail(
                            citation_text=raw_cit,
                            source_file=src_file,
                            page_number=page_num,
                            associated_sentence=sent,
                            status=status,
                            reason=reason,
                            extracted_numbers=sorted(sent_numbers),
                            ground_truth_numbers=sorted(gt_numbers),
                            chunk_id=target_best_chunk.chunk_id if target_best_chunk else None,
                            document_id=target_best_chunk.document_id if target_best_chunk else None,
                            section=target_best_chunk.section if target_best_chunk else None,
                            chunk_content=target_best_chunk.content if target_best_chunk else None,
                        )
                    )
                    continue

                # 5. Fully grounded citation
                status = CitationSupportStatus.SUPPORTED
                reason = "Exact source/page, quote/numeric checks, and lexical relevance screen passed; this is not semantic entailment proof."
                verified.append(src_file)
                details.append(
                    CitationAuditDetail(
                        citation_text=raw_cit,
                        source_file=src_file,
                        page_number=page_num,
                        associated_sentence=sent,
                        status=status,
                        reason=reason,
                        extracted_numbers=sorted(sent_numbers),
                        ground_truth_numbers=sorted(gt_numbers),
                        chunk_id=target_best_chunk.chunk_id if target_best_chunk else None,
                        document_id=target_best_chunk.document_id if target_best_chunk else None,
                        section=target_best_chunk.section if target_best_chunk else None,
                        chunk_content=target_best_chunk.content if target_best_chunk else None,
                        similarity=target_best_chunk.similarity if target_best_chunk else 0.0,
                        dense_similarity=target_best_chunk.dense_similarity if target_best_chunk else 0.0,
                        dense_rank=target_best_chunk.dense_rank if target_best_chunk else 1,
                        sparse_score=target_best_chunk.sparse_score if target_best_chunk else 0.0,
                        sparse_rank=target_best_chunk.sparse_rank if target_best_chunk else 1,
                        rrf_score=target_best_chunk.rrf_score if target_best_chunk else 0.0,
                    )
                )

        has_chunks = bool(chunks)
        rag_was_called = any(
            (result.get("tool_name") or result.get("tool")) in {"rag_search", "ocr_extract"}
            and result.get("status", "success") == "success"
            for result in tool_results
        )
        response_lower = response_text.casefold()
        is_honest_refusal = any(
            phrase in response_lower
            for phrase in (
                "insufficient evidence",
                "could not find",
                "couldn't find",
                "no matching information",
                "no relevant information",
                "no documents were retrieved",
                "cannot provide a source-grounded answer",
            )
        )

        if has_chunks and rag_was_called and total_citations_found == 0 and not is_honest_refusal:
            audit_flags.append(
                "UNCITED_RAG_RESPONSE: Knowledge base evidence was retrieved, but the response contained no source citations."
            )
        if rag_was_called and not has_chunks:
            audit_flags.append("EMPTY_RETRIEVAL_ABSTENTION: no evidence was retrieved for this request")

        if rag_was_called and has_chunks:
            for sentence in raw_sentences:
                if self.CITATION_PATTERN.search(sentence) or self.REFERENCE_ID_PATTERN.search(sentence):
                    continue
                if any(src.lower() in sentence.lower() for src in ground_truth_sources if src):
                    continue
                if any(
                    phrase in sentence.casefold()
                    for phrase in (
                        "insufficient evidence", "could not find", "couldn't find",
                        "no matching information", "no relevant information",
                        "no documents were retrieved", "here is", "based on",
                        "according to", "following information", "details below",
                        "retrieved from", "found in the", "as follows", "summary of", "findings:",
                        "please let me know", "let me know", "feel free", "hope this helps",
                        "if you have any", "would you like", "can i help", "do you need",
                    )
                ):
                    continue
                sent_nums = self.extract_numbers(sentence)
                if math_eval_numbers and sent_nums and (sent_nums & math_eval_numbers):
                    continue
                claim_tokens = self._claim_tokens(sentence)
                if len(claim_tokens) >= 3 or sent_nums:
                    audit_flags.append("UNCITED_RAG_CLAIM: a substantive answer sentence has no source citation")

        is_valid = not ungrounded and not any(
            flag.startswith(("UNCITED_RAG_RESPONSE", "EMPTY_RETRIEVAL_ABSTENTION", "UNCITED_RAG_CLAIM"))
            for flag in audit_flags
        )

        # Do not return model-written unsupported claims/citations as if they were
        # sources. On failure retain only a refusal or complete sentences whose
        # every displayed citation passed the deterministic checks.
        sanitized_response = response_text
        if not is_valid:
            safe_sentences: list[str] = []
            details_by_sentence: dict[str, list[CitationAuditDetail]] = {}
            for detail in details:
                details_by_sentence.setdefault(detail.associated_sentence, []).append(detail)

            for sentence in raw_sentences:
                sentence_details = details_by_sentence.get(sentence, [])
                has_citation_markup = bool(
                    self.CITATION_PATTERN.search(sentence) or self.REFERENCE_ID_PATTERN.search(sentence)
                )
                if has_citation_markup:
                    if sentence_details and all(d.status == CitationSupportStatus.SUPPORTED for d in sentence_details):
                        safe_sentences.append(sentence)
                elif is_honest_refusal:
                    lowered = sentence.casefold()
                    if any(
                        phrase in lowered
                        for phrase in (
                            "insufficient evidence", "could not find", "couldn't find",
                            "no matching information", "no relevant information",
                            "no documents were retrieved", "cannot provide a source-grounded answer",
                        )
                    ):
                        safe_sentences.append(sentence)

            safe_text = " ".join(dict.fromkeys(safe_sentences)).strip()
            if rag_was_called and not has_chunks:
                safe_text = (
                    "I could not find relevant information in the internal knowledge base, "
                    "so I cannot provide a source-grounded answer."
                )
            if not safe_text:
                safe_text = (
                    "I could not find relevant information in the internal knowledge base, "
                    "so I cannot provide a source-grounded answer."
                )
            sanitized_response = (
                safe_text
                + "\n\n> [!CAUTION]\n"
                + "> **Ungrounded Citation & Evidence Warning**: unsupported claims and unverified references were omitted.\n"
                + "> Remaining statements passed source, page, quote, numeric, and lexical checks only; this is not semantic entailment proof."
            )

        if conflicts:
            conflict_banner = (
                "\n\n> [!WARNING]\n"
                "> **Conflicting Industrial Evidence Detected**:\n"
                + "\n".join([f"> - {c}" for c in conflicts])
            )
            sanitized_response += conflict_banner

        primary_audit_flag = audit_flags[0] if audit_flags else None

        return CitationValidationResult(
            is_valid=is_valid,
            verified_citations=sorted(set(verified)),
            ungrounded_citations=sorted(set(ungrounded)),
            retrieved_sources=sorted(ground_truth_sources),
            details=details,
            conflicting_sources=conflicts,
            sanitized_response=sanitized_response,
            audit_flag=primary_audit_flag,
            audit_flags=audit_flags,
        )
