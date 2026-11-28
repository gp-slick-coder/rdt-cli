"""Shared test fixtures."""

from __future__ import annotations

import pytest

# Environment variables that influence credential resolution. Cleared for every
# test so a developer's own shell (e.g. an exported RDT_COOKIE) can't leak in and
# make credential tests flaky.
_RDT_ENV_VARS = ("RDT_COOKIE", "RDT_SESSION", "RDT_MODHASH")


@pytest.fixture(autouse=True)
def _clear_rdt_env(monkeypatch):
    for var in _RDT_ENV_VARS:
        monkeypatch.delenv(var, raising=False)


@pytest.fixture(autouse=True)
def _no_dotenv(monkeypatch):
    """Keep a developer's ./.env or ~/.config/rdt-cli/.env out of tests."""
    monkeypatch.setattr("rdt_cli.config.dotenv_paths", lambda: [])


@pytest.fixture(autouse=True)
def _isolated_request_log(monkeypatch, tmp_path):
    """Send the request log to a per-test directory, never the real state dir."""
    log_dir = tmp_path / "request-logs"
    monkeypatch.setenv("RDT_REQUEST_LOG_DIR", str(log_dir))
    monkeypatch.delenv("RDT_REQUEST_LOG", raising=False)
    monkeypatch.delenv("RDT_REQUEST_LOG_RETENTION_DAYS", raising=False)
    return log_dir
