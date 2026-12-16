"""Deterministic dataset profiling using pandas/numpy. No LLM involved:
every number here is computed from the uploaded file itself."""
from __future__ import annotations

import io
from typing import Any

import numpy as np
import pandas as pd


def profile_dataframe(df: pd.DataFrame, filename: str) -> dict[str, Any]:
    columns: list[dict[str, Any]] = []
    numeric: dict[str, np.ndarray] = {}
    for col in df.columns:
        s = df[col]
        entry: dict[str, Any] = {
            "name": str(col), "dtype": str(s.dtype),
            "missing_count": int(s.isna().sum()),
            "missing_pct": round(float(s.isna().mean() * 100), 2) if len(s) else 0.0,
            "unique_count": int(s.nunique(dropna=True)),
        }
        num = pd.to_numeric(s, errors="coerce").replace([np.inf, -np.inf], np.nan)
        if pd.api.types.is_datetime64_any_dtype(s) or pd.api.types.is_bool_dtype(s):
            num = pd.Series(np.nan, index=s.index)
        if num.notna().sum() >= 2 and num.notna().mean() >= 0.5:
            vals = num.dropna().to_numpy(dtype=float)
            numeric[str(col)] = num.to_numpy(dtype=float, na_value=np.nan)
            q1, q3 = float(np.percentile(vals, 25)), float(np.percentile(vals, 75))
            iqr = q3 - q1
            std = float(np.std(vals))
            entry.update({
                "is_numeric": True,
                "count": int(len(vals)),
                "min": float(np.min(vals)), "max": float(np.max(vals)),
                "mean": float(np.mean(vals)), "median": float(np.median(vals)),
                "std": std,
                "q1": q1, "q3": q3,
                "iqr_outliers": int(((vals < q1 - 1.5 * iqr) | (vals > q3 + 1.5 * iqr)).sum()) if iqr > 0 else 0,
                "zscore_anomalies_gt3": int((np.abs((vals - np.mean(vals)) / std) > 3).sum()) if std > 0 else 0,
            })
            if len(vals) >= 3:
                slope, intercept = np.polyfit(np.flatnonzero(num.notna()), vals, 1)
                entry["trend_slope_per_row"] = float(slope)
                entry["trend_direction"] = "rising" if slope > 0.001 * max(1.0, abs(float(np.mean(vals)))) else (
                    "falling" if slope < -0.001 * max(1.0, abs(float(np.mean(vals)))) else "flat")
        else:
            entry["is_numeric"] = False
            top = s.dropna().astype(str).value_counts().head(3)
            entry["top_values"] = [{"value": str(k), "count": int(v)} for k, v in top.items()]
        columns.append(entry)

    correlations: list[dict[str, Any]] = []
    names = list(numeric)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = numeric[names[i]], numeric[names[j]]
            valid = np.isfinite(a) & np.isfinite(b)
            if valid.sum() >= 3 and np.ptp(a[valid]) and np.ptp(b[valid]):
                c = float(np.corrcoef(a[valid], b[valid])[0, 1])
                if np.isfinite(c):
                    correlations.append({"a": names[i], "b": names[j], "pearson_r": round(c, 4)})
    correlations.sort(key=lambda c: abs(c["pearson_r"]), reverse=True)

    return {
        "preview": {
            "headers": [str(col) for col in df.columns[:48]],
            "rows": [[str(v)[:120] if pd.notna(v) else "" for v in row]
                     for row in df.iloc[:1000, :48].itertuples(index=False, name=None)],
        },
        "filename": filename,
        "rows": int(len(df)), "columns_count": int(len(df.columns)),
        "columns": columns,
        "numeric_columns": names,
        "top_correlations": correlations[:10],
        "duplicate_rows": int(df.duplicated().sum()),
        "method": "pandas/numpy deterministic profiling; trend = least-squares slope vs row index; anomalies = |z|>3 and 1.5*IQR rules",
    }


def load_table(raw: bytes, filename: str) -> pd.DataFrame:
    lower = filename.lower()
    if lower.endswith((".xlsx", ".xls")):
        return pd.read_excel(io.BytesIO(raw))
    if lower.endswith(".csv") or lower.endswith(".txt"):
        return pd.read_csv(io.BytesIO(raw))
    raise ValueError("Unsupported dataset format. Upload CSV or XLSX.")
