# Quantitative Evaluation Report — Sovereign Agentic AI Workbench

**Date:** `2026-12-07T15:10:05.565400+00:00`  
**Execution Mode:** `deterministic` (Live Inference: `False`)  
**Python:** `3.11.15` | **Platform:** `win32`  
**Ollama Reachable:** `False`  

---

## Executive Summary

| Evaluation Suite | Primary Metric | Score | Cases Evaluated | Status |
| :--- | :--- | :--- | :--- | :--- |
| **OCR Pipeline** | Macro CER / Micro CER (ratio) | `0.0000` / `0.0000` | 4 | Completed |
| **Waterfall Routing** | Overall Accuracy | `1.0000` | 7 | Completed |
| **RAG Retrieval** | Mean MRR | `0.4000` | 5 | Completed |
| **Grounding & Citations** | Hallucination Detection Rate | `1.0000` | 7 | Completed |
| **Deterministic Tools** | Numerical Accuracy | `1.0000` | 3 | Completed |

---

## Detailed Breakdown by Subsystem

### 1. OCR Extraction (CER / WER / Keyword Recall)

| Fixture | Engine | CER | WER | Keyword Recall | Latency (ms) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `clean_specification_plate.png` | `deterministic_baseline` | `0.0000` | `0.0000` | `1.00` | 0.0 |
| `ambiguous_serial_tag.png` | `deterministic_baseline` | `0.0000` | `0.0000` | `1.00` | 0.0 |
| `table_pump_telemetry.png` | `deterministic_baseline` | `0.0000` | `0.0000` | `1.00` | 0.0 |
| `scanned_turbine_inspection.pdf` | `deterministic_baseline` | `0.0000` | `0.0000` | `0.88` | 0.0 |

- **Valid References Count:** 4 of 4
- **Empty Reference Cases:** 0
- **Undefined Evaluated Cases:** 0
- **Micro CER (NIST standard sum(E)/sum(N)):** `0.0000`
- **Macro CER (mean of valid ratios):** `0.0000` (0.00%)

> [!NOTE]
> **Metric Convention:** CER and WER are standard fractional ratios (`0.0` = 0% error, `1.0` = 100% error). Ratios `> 1.0` indicate insertions exceeding reference length. Micro CER weights total edits across all valid references per NIST standard, preventing short verbose outputs from disproportionately skewing corpus accuracy. Empty references are strictly segregated.

### 2. Waterfall Routing Confusion Matrix

| Actual \ Predicted | `rag` | `code` | `math` | `spreadsheet` | `document` | `general` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `rag` | 2 | 0 | 0 | 0 | 0 | 0 |
| `code` | 0 | 1 | 0 | 0 | 0 | 0 |
| `math` | 0 | 0 | 1 | 0 | 0 | 0 |
| `spreadsheet` | 0 | 0 | 0 | 1 | 0 | 0 |
| `document` | 0 | 0 | 0 | 0 | 1 | 0 |
| `general` | 0 | 0 | 0 | 0 | 0 | 1 |

### 3. RAG Retrieval Metrics

- **Recall@1:** `0.0000`
- **Recall@3:** `0.8000`
- **Recall@5:** `0.8000`
- **Mean Reciprocal Rank (MRR):** `0.4000`

### 4. Grounding & Citation Faithfulness

- **Overall Accuracy:** `1.0000`
- **Precision:** `1.0000`
- **Recall (Grounded Sensitivity):** `1.0000`
- **Hallucination Detection Rate (Specificity):** `1.0000`
- **False Acceptance Rate:** `0.0000`
- **True Grounded:** 3, **True Hallucination:** 4
- **False Grounded (High Risk Acceptance):** 0, **False Rejections:** 0

> [!NOTE]
> Grounding metrics measure classification agreement against human-labelled assertions. They do not claim general open-ended semantic omniscience.