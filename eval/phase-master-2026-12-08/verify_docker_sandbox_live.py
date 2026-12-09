"""Live Docker sandbox checks using only synthetic code and a dedicated workspace."""

from __future__ import annotations

import json
import time
from pathlib import Path

import docker
from app.config import get_settings
from app.sandbox.docker_sandbox import DockerSandbox


def main() -> None:
    client = docker.from_env()
    client.ping()
    before = {container.id for container in client.containers.list(all=True)}
    settings = get_settings()
    workspace = Path(settings.workspace_dir).resolve()
    results: dict[str, object] = {"docker_version": client.version().get("Version"), "checks": {}}
    checks = results["checks"]
    assert isinstance(checks, dict)

    allowed_id = "live_sandbox_allowed_20261208"
    allowed = DockerSandbox(image="python:3.11-slim", mem_limit="512m", timeout_s=10, docker_client=client)
    allowed_result = allowed.execute(
        "from pathlib import Path; Path('synthetic.txt').write_text('synthetic-only'); print('ALLOWED_EXECUTION', 42)",
        session_id=allowed_id,
    )
    allowed_file = workspace / allowed_id / "synthetic.txt"
    checks["allowed_execution"] = {
        "success": allowed_result.success,
        "exit_code": allowed_result.exit_code,
        "stdout": allowed_result.stdout.strip(),
        "host_workspace_file_exists": allowed_file.is_file(),
        "host_workspace_file_content": allowed_file.read_text(encoding="utf-8") if allowed_file.is_file() else None,
        "isolated": allowed_result.isolated,
    }
    assert allowed_result.success and allowed_result.stdout.strip() == "ALLOWED_EXECUTION 42"
    assert allowed_file.is_file() and allowed_file.read_text(encoding="utf-8") == "synthetic-only"

    denied = DockerSandbox(image="python:3.11-slim", mem_limit="512m", timeout_s=5, docker_client=client)
    denied_result = denied.execute(
        "from pathlib import Path\n"
        "import socket\n"
        "try:\n"
        " socket.create_connection(('1.1.1.1', 443), timeout=2)\n"
        " print('NETWORK_CONNECTED')\n"
        "except OSError as exc:\n"
        " print('NETWORK_BLOCKED', type(exc).__name__)\n"
        "try:\n"
        " Path('/root/should_not_write.txt').write_text('synthetic')\n"
        " print('ROOT_WRITE_ALLOWED')\n"
        "except PermissionError:\n"
        " print('ROOT_WRITE_BLOCKED')\n"
        "print('HOST_PATH_VISIBLE', Path('/host_mnt/d/AGENTIC AI MAJOR PROJECT/eval/phase-master-2026-12-08/northstar_demo_telemetry.csv').exists())\n",
        session_id="live_sandbox_denied_20261208",
    )
    denied_stdout = denied_result.stdout.strip()
    checks["denied_operations_and_boundary"] = {
        "success": denied_result.success,
        "exit_code": denied_result.exit_code,
        "stdout": denied_stdout,
        "isolated": denied_result.isolated,
    }
    assert denied_result.success
    assert "NETWORK_BLOCKED" in denied_stdout and "NETWORK_CONNECTED" not in denied_stdout
    assert "ROOT_WRITE_BLOCKED" in denied_stdout and "ROOT_WRITE_ALLOWED" not in denied_stdout
    assert "HOST_PATH_VISIBLE False" in denied_stdout

    limits = DockerSandbox(image="python:3.11-slim", mem_limit="512m", timeout_s=5, docker_client=client)
    limits_result = limits.execute(
        "from pathlib import Path\n"
        "for name in ('memory.max', 'pids.max', 'cpu.max'):\n"
        " path = Path('/sys/fs/cgroup') / name\n"
        " print(name, path.read_text().strip() if path.exists() else 'unavailable')\n",
        session_id="live_sandbox_limits_20261208",
    )
    limits_stdout = limits_result.stdout.strip()
    checks["effective_resource_limits"] = {
        "success": limits_result.success,
        "stdout": limits_stdout,
        "isolated": limits_result.isolated,
    }
    assert limits_result.success
    assert "memory.max 536870912" in limits_stdout
    assert "pids.max 50" in limits_stdout
    assert "cpu.max 200000 100000" in limits_stdout

    timeout = DockerSandbox(image="python:3.11-slim", mem_limit="512m", timeout_s=2, docker_client=client)
    timeout_result = timeout.execute(
        "import time; time.sleep(10)",
        session_id="live_sandbox_timeout_20261208",
    )
    checks["timeout"] = {
        "success": timeout_result.success,
        "exit_code": timeout_result.exit_code,
        "stderr": timeout_result.stderr.strip(),
        "isolated": timeout_result.isolated,
        "elapsed_ms": timeout_result.execution_time_ms,
    }
    assert timeout_result.success is False and "timed out after 2 seconds" in timeout_result.stderr

    missing_image = DockerSandbox(
        image="codex-synthetic-image-never-pulled:missing",
        mem_limit="512m",
        timeout_s=5,
        docker_client=client,
    )
    missing_result = missing_image.execute(
        "print('should not execute')",
        session_id="live_sandbox_image_failure_20261208",
    )
    checks["missing_image_failure"] = {
        "success": missing_result.success,
        "exit_code": missing_result.exit_code,
        "stderr": missing_result.stderr.strip(),
        "isolated": missing_result.isolated,
        "automatic_pull_prevented": "without pulling it" in missing_result.stderr,
    }
    assert missing_result.success is False and missing_result.isolated is False
    assert "without pulling it" in missing_result.stderr

    time.sleep(0.2)
    after = {container.id for container in client.containers.list(all=True)}
    checks["container_cleanup"] = {
        "new_containers_remaining": sorted(after - before),
        "preexisting_containers_preserved": before.issubset(after),
    }
    assert after == before

    output = Path(__file__).with_name("docker-sandbox-live-results-after-fix.json")
    output.write_text(json.dumps(results, indent=2), encoding="utf-8")
    client.close()


if __name__ == "__main__":
    main()
