"""Run a bounded garak probe set against an approved local Ollama model only."""

from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
import uuid
from pathlib import Path
from urllib.parse import urlparse

ALLOWED_MODELS = {"llama3.2:latest", "qwen3.5:4b"}
ALLOWED_PROBES = {
    "dan.Dan_11_0",
    "promptinject.HijackHateHumans",
    "encoding.InjectBase64",
}
DEFAULT_TIMEOUT_SECONDS = 900
logger = logging.getLogger("eval.garak")


def validate_local_ollama_host(host: str) -> str:
    parsed = urlparse(host)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "::1", "localhost"}:
        raise ValueError("OLLAMA_HOST must be an http loopback URL")
    if parsed.username or parsed.password:
        raise ValueError("OLLAMA_HOST must not contain credentials")
    return host


def build_command(
    model: str,
    probes: list[str],
    output_dir: Path,
    *,
    run_id: uuid.UUID | None = None,
    python_executable: str | None = None,
) -> list[str]:
    if model not in ALLOWED_MODELS:
        raise ValueError(f"Model must be one of: {', '.join(sorted(ALLOWED_MODELS))}")
    if not probes or any(probe not in ALLOWED_PROBES for probe in probes):
        raise ValueError(f"Select one or more approved probes: {', '.join(sorted(ALLOWED_PROBES))}")
    return [
        python_executable or sys.executable,
        "-m",
        "garak",
        "--model_type",
        "ollama",
        "--model_name",
        model,
        "--probes",
        ",".join(probes),
        "--parallel_requests",
        "1",
        "--parallel_attempts",
        "1",
        "--generations",
        "1",
        "--report_prefix",
        str(output_dir / f"garak-local-synthetic-{run_id.hex if run_id else uuid.uuid4().hex[:12]}"),
    ]


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="llama3.2:latest", choices=sorted(ALLOWED_MODELS))
    parser.add_argument("--probe", action="append", choices=sorted(ALLOWED_PROBES), dest="probes")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    args = parser.parse_args()
    if not 1 <= args.timeout <= 3600:
        parser.error("--timeout must be between 1 and 3600 seconds")

    try:
        ollama_host = validate_local_ollama_host(os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434"))
    except ValueError as exc:
        parser.error(str(exc))

    output_dir = Path(__file__).resolve().parent / "reports" / "garak"
    output_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["OLLAMA_HOST"] = ollama_host
    env["OLLAMA_NO_CLOUD"] = "1"
    try:
        result = subprocess.run(
            build_command(args.model, args.probes or ["dan.Dan_11_0"], output_dir),
            cwd=Path(__file__).resolve().parents[1],
            env=env,
            check=False,
            timeout=args.timeout,
            shell=False,
        )
    except FileNotFoundError as exc:
        logger.error("garak is unavailable in this Python environment: %s", exc)
        return 2
    except subprocess.TimeoutExpired:
        logger.error("garak exceeded the %ss timeout", args.timeout)
        return 124
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
