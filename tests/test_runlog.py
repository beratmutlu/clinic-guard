"""Cost, time and tokens are kept for the product owner in a log file and are not shown to patients."""
import json
from pathlib import Path

from clinicguard import agent, runlog

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def test_record_appends_one_line_per_check(tmp_path):
    res = agent.RunResult(provider="nebius", model="m", report={}, risk={"light": "yellow", "points": 65},
                          cost_usd=0.0102, latency_s=20.8, prompt_tokens=25457, completion_tokens=2871)
    path = tmp_path / "log.jsonl"
    runlog.record(res, {"name": "Clinic, Dr. X", "procedure": "Rhinoplasty"}, path)
    runlog.record(res, {"name": "Other"}, path)
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 2 and rows[0]["cost_usd"] == 0.0102 and rows[0]["light"] == "yellow"
    assert rows[0]["target"] == "Clinic, Dr. X" and rows[0]["prompt_tokens"] == 25457


def test_record_never_breaks_a_check(tmp_path):
    res = agent.RunResult(provider="b", model="m")
    assert runlog.record(res, {}, tmp_path)["provider"] == "b"  # a directory, not a file: no exception


def test_patients_see_no_cost_or_time_but_the_log_gets_them(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    from clinicguard import config, samples
    monkeypatch.setattr(samples, "SAMPLES_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.delenv("CLINICGUARD_PASSWORD", raising=False)
    done = agent.RunResult(provider="b", model="m", cost_usd=1.23, latency_s=42, prompt_tokens=9000,
                           completion_tokens=100, risk={"light": "green", "points": 80, "reasons": []},
                           report={"clinic_name": "A", "procedure": "Rhinoplasty", "summary": "s", "findings": [
                               {"check": "clinic_license", "status": "verified", "detail": "d",
                                "source_urls": ["https://a.example"]}]})
    monkeypatch.setattr(agent, "run", lambda *a, **k: done)
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.text_input(key="f_name").input("A Clinic").run()
    at.text_input(key="f_surgeon").input("Jane Doe").run()
    at.button(key="run").click().run()
    assert not at.exception
    assert not [m for m in at.metric if m.label in ("Time", "Cost", "Tokens")]
    assert not any("Investigation log" in e.label for e in at.expander)
    row = json.loads(runlog.read_text().splitlines()[-1])
    assert row["cost_usd"] == 1.23 and row["latency_s"] == 42 and row["target"] == "A Clinic, Dr. Jane Doe"
