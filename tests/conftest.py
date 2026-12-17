"""Shared test setup: never download the Ministry registry from inside a test run."""
import pytest


@pytest.fixture(autouse=True)
def no_registry_download(monkeypatch):
    monkeypatch.setenv("CLINICGUARD_AUTO_REGISTRY", "0")


@pytest.fixture(autouse=True)
def private_run_log(monkeypatch, tmp_path):
    """Checks run in tests write their cost/time line to a temp file, never to data/run_log.jsonl."""
    monkeypatch.setenv("CLINICGUARD_RUN_LOG", str(tmp_path / "run_log.jsonl"))


@pytest.fixture(autouse=True)
def no_report_translation_calls(monkeypatch):
    """App tests never call a model to translate a report; tests/test_report_i18n.py tests the real function."""
    monkeypatch.setattr("clinicguard.report_i18n.translate_report", lambda report, *a, **k: report)


@pytest.fixture(autouse=True)
def no_surgeon_search(monkeypatch):
    """App tests never search for same-name surgeons; tests/test_surgeons.py tests the real function."""
    monkeypatch.setattr("clinicguard.surgeons.find_candidates", lambda *a, **k: [])


@pytest.fixture(autouse=True)
def no_local_access_settings(monkeypatch):
    """A password or daily limit in the developer's .env must not change what tests see."""
    for name in ("CLINICGUARD_PASSWORD", "CLINICGUARD_DAILY_LIMIT"):
        monkeypatch.setenv(name, "")
