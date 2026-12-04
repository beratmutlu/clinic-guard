"""Shared test setup: never download the Ministry registry from inside a test run."""
import pytest


@pytest.fixture(autouse=True)
def no_registry_download(monkeypatch):
    monkeypatch.setenv("CLINICGUARD_AUTO_REGISTRY", "0")


@pytest.fixture(autouse=True)
def private_run_log(monkeypatch, tmp_path):
    """Checks run in tests write their cost/time line to a temp file, never to data/run_log.jsonl."""
    monkeypatch.setenv("CLINICGUARD_RUN_LOG", str(tmp_path / "run_log.jsonl"))
