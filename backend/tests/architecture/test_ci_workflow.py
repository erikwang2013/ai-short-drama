# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""CI guardrails: workflow shape, OpenAPI export determinism and Alembic single head."""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "ci.yml"
EXPORT_SCRIPT = BACKEND_DIR / "scripts" / "export_openapi.py"
OPENAPI_PATH = REPO_ROOT / "docs" / "openapi.json"
REQUIRED_JOBS = {"lint", "unit", "integration", "architecture", "site"}
SETTINGS_ENV_KEYS = {
    "APP_ENV",
    "DATABASE_URL",
    "REDIS_URL",
    "RABBITMQ_URL",
    "S3_ENDPOINT",
    "S3_ACCESS_KEY",
    "S3_SECRET_KEY",
    "S3_BUCKET",
    "MEDIA_SIGN_SECRET",
    "JWT_SECRET",
}


def _workflow() -> dict[str, Any]:
    data = yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _jobs() -> dict[str, Any]:
    jobs = _workflow()["jobs"]
    assert isinstance(jobs, dict)
    return jobs


def _step_text(job: dict[str, Any]) -> str:
    """Join every run command, action ref and option in a job for substring assertions."""
    parts: list[str] = []
    for step in job.get("steps", []):
        if isinstance(step.get("run"), str):
            parts.append(step["run"])
        if isinstance(step.get("uses"), str):
            parts.append(step["uses"])
        for options_key in ("with", "env"):
            options = step.get(options_key)
            if isinstance(options, dict):
                parts.extend(f"{key}={value}" for key, value in options.items())
    return "\n".join(parts)


def test_workflow_defines_expected_jobs() -> None:
    assert set(_jobs()) == REQUIRED_JOBS


def test_workflow_runs_on_push_pull_request_and_dispatch() -> None:
    workflow = _workflow()
    # PyYAML 1.1 parses the bare `on` key as boolean True.
    triggers = workflow["on"] if "on" in workflow else workflow[True]
    assert isinstance(triggers, dict)
    assert set(triggers) == {"push", "pull_request", "workflow_dispatch"}
    for trigger in ("push", "pull_request"):
        assert set(triggers[trigger]["branches"]) == {"main", "dev"}


def test_every_backend_job_checks_out_code_caches_uv_and_syncs_dependencies() -> None:
    for name in ("lint", "unit", "integration", "architecture"):
        job = _jobs()[name]
        text = _step_text(job)
        assert "actions/checkout@" in text, f"{name} must check out the repository"
        assert "astral-sh/setup-uv@" in text, f"{name} must set up uv"
        assert "enable-cache" in text and "cache-dependency-glob" in text
        assert "uv sync" in text, f"{name} must install backend dependencies"


def test_lint_job_runs_ruff_mypy_gitleaks_and_lockfile_check() -> None:
    text = _step_text(_jobs()["lint"])
    assert "uv run ruff check" in text
    assert "uv run mypy app" in text
    assert "gitleaks" in text
    assert "uv lock --check" in text


def test_unit_job_runs_unit_tests_with_services() -> None:
    text = _step_text(_jobs()["unit"])
    assert "docker-compose.test.yml" in text
    assert "--wait" in text
    assert "uv run pytest tests/unit" in text


def test_integration_job_uses_compose_test_override_and_waits_for_health() -> None:
    text = _step_text(_jobs()["integration"])
    assert "docker-compose.yml" in text
    assert "docker-compose.test.yml" in text
    assert "docker compose" in text
    assert "up -d" in text
    assert "--wait" in text
    assert "uv run pytest tests/integration" in text


def test_architecture_job_runs_import_linter_rls_openapi_diff_and_alembic_head() -> None:
    text = _step_text(_jobs()["architecture"])
    assert "docker-compose.test.yml" in text
    assert "uv run lint-imports" in text
    assert "scripts/export_openapi.py" in text
    assert "docs/openapi.json" in text
    assert "git diff" in text
    assert "alembic heads" in text
    assert "uv run pytest tests/architecture" in text


def test_backend_lockfile_is_committed_and_used_frozen() -> None:
    assert (BACKEND_DIR / "uv.lock").exists()
    for name, job in _jobs().items():
        if name == "site":
            continue  # static site checks run with system python/playwright only
        assert "uv sync --frozen --dev" in _step_text(job), name
    dockerfile = (BACKEND_DIR / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY pyproject.toml uv.lock ./" in dockerfile
    assert "uv sync --frozen --no-dev --no-install-project" in dockerfile


def test_alembic_has_single_head() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "heads"],
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    heads = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    assert len(heads) == 1, f"expected exactly one Alembic head, got: {heads}"
    assert heads[0].endswith("(head)")


def test_openapi_export_is_deterministic_and_writes_docs_openapi() -> None:
    assert EXPORT_SCRIPT.exists(), "backend/scripts/export_openapi.py must exist"
    env = {key: value for key, value in os.environ.items() if key not in SETTINGS_ENV_KEYS}

    first = subprocess.run(
        [sys.executable, str(EXPORT_SCRIPT)],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert first.returncode == 0, first.stderr
    first_bytes = OPENAPI_PATH.read_bytes()

    second = subprocess.run(
        [sys.executable, str(EXPORT_SCRIPT)],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert second.returncode == 0, second.stderr
    second_bytes = OPENAPI_PATH.read_bytes()

    assert first_bytes == second_bytes, "OpenAPI export must be byte-for-byte deterministic"
    schema = json.loads(first_bytes)
    assert "openapi" in schema
    assert "/healthz" in schema["paths"]
    drift = subprocess.run(
        ["git", "diff", "--exit-code", "--", "docs/openapi.json"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert drift.returncode == 0, (
        f"exported docs/openapi.json differs from the committed file:\n{drift.stdout}"
    )


def test_architecture_job_validates_compose_and_shell_syntax() -> None:
    text = _step_text(_jobs()["architecture"])
    assert "docker compose" in text and "config -q" in text
    assert "bash -n deploy/scripts/*.sh" in text


def test_site_job_runs_static_and_browser_checks() -> None:
    text = _step_text(_jobs()["site"])
    assert "deploy/site/tools/check_site.py" in text
    assert "deploy/site/tools/check_ui.py --require-browser" in text
