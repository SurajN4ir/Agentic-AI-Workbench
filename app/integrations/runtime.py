"""Resolve and inspect the configured local garak runtime."""

from __future__ import annotations

import importlib.metadata
import subprocess
import sys
from pathlib import Path

from app.config import Settings, get_settings


def garak_runtime_details(settings: Settings | None = None) -> tuple[str, str | None, bool]:
    """Return executable, installed garak version, and whether a separate interpreter is configured."""
    current_settings = settings or get_settings()
    configured = current_settings.garak_python_executable
    if not configured:
        try:
            version = importlib.metadata.version("garak")
        except importlib.metadata.PackageNotFoundError:
            version = None
        return sys.executable, version, False

    executable = Path(configured).expanduser()
    if not executable.is_absolute() or not executable.is_file():
        return str(executable), None, True
    try:
        result = subprocess.run(
            [
                str(executable),
                "-c",
                "import importlib.metadata as m; print(m.version('garak'))",
            ],
            capture_output=True,
            check=False,
            text=True,
            timeout=8,
            shell=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return str(executable), None, True
    version = result.stdout.strip() if result.returncode == 0 else None
    return str(executable), version or None, True
