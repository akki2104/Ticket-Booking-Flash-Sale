"""Shared pytest configuration.

Tests under ``tests/integration`` need a Docker daemon (Postgres runs in a testcontainer).
They are marked automatically and skipped, with a clear reason, when Docker is not running,
so ``make test-unit`` and a fresh checkout never fail for an environmental reason.
"""

import shutil
import subprocess

import pytest


def _docker_available() -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        result = subprocess.run(
            ["docker", "info"],  # noqa: S607
            capture_output=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    integration = [item for item in items if "integration" in item.path.parts]
    for item in integration:
        item.add_marker(pytest.mark.integration)

    if integration and not _docker_available():
        skip = pytest.mark.skip(
            reason="Docker daemon not available; start Docker Desktop to run integration tests"
        )
        for item in integration:
            item.add_marker(skip)
