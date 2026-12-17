"""The HTTP API for the web frontend (server/main.py): offline, with a fake agent."""
import json

import pytest
from fastapi.testclient import TestClient

from clinicguard import agent, config
from clinicguard.agent import RunResult
from server import main

REPORT = {"clinic_name": "Test Clinic", "procedure": "Rhinoplasty", "summary": "Summary.",
          "findings": [{"check": "clinic_license", "status": "verified", "detail": "Licensed.",
                        "source_urls": ["https://saglik.gov.tr/x"]},
                       {"check": "reviews", "status": "concern", "severity": "low", "detail": "Complaints.",
                        "source_urls": ["https://www.sikayetvar.com/x"]}]}


@pytest.fixture
def api(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "store.db"))
    monkeypatch.setattr(main, "_store", None)
    monkeypatch.setattr(main, "_fails", {})
    monkeypatch.delenv("CLINICGUARD_PASSWORD", raising=False)
    return TestClient(main.app)


def fake_run(calls):
    def run(target, procedure, provider_name="nebius", on_event=None, **kw):
        calls.append({"target": target, "procedure": procedure, **kw})
        on_event("Searching: test clinic")
        on_event("Report accepted")
        from clinicguard.scoring import score
        return RunResult(provider=provider_name, model="fake", report=REPORT, risk=score(REPORT),
                         events=["Searching: test clinic"], prompt_tokens=100, completion_tokens=10)
    return run


def events(text: str) -> list[tuple[str, dict]]:
    out = []
    for block in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if not line.startswith(":"))
        if lines:
            out.append((lines["event"], json.loads(lines["data"])))
    return out


def test_meta_lists_the_sample_and_the_gate(api, monkeypatch):
    data = api.get("/api/v1/meta").json()
    assert data["password_required"] is False
    assert data["samples"] and data["samples"][0]["light"] in ("green", "yellow", "red")
    monkeypatch.setenv("CLINICGUARD_PASSWORD", "s3cret")
    assert api.get("/api/v1/meta").json()["password_required"] is True


def test_sample_report_has_the_score_breakdown_and_no_run_metrics(api):
    sample_id = api.get("/api/v1/meta").json()["samples"][0]["id"]
    data = api.get(f"/api/v1/samples/{sample_id}?lang=de").json()
    assert data["sample"] and data["report"]["findings"]
    assert data["why"]["points"] == data["risk"]["points"]
    assert not {"cost_usd", "prompt_tokens", "latency_s"} & set(data)
    assert api.get("/api/v1/samples/nope").status_code == 404


def test_check_streams_steps_then_the_result(api, monkeypatch):
    calls = []
    monkeypatch.setattr(agent, "run", fake_run(calls))
    r = api.post("/api/v1/check", json={"clinic": "Test Clinic", "surgeon": "Jane Doe",
                                        "procedure": "Rhinoplasty", "location": "Istanbul, Turkey"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    evs = events(r.text)
    assert [e for e, _ in evs] == ["step", "step", "result"]
    result = evs[-1][1]
    assert result["risk"]["light"] == "yellow" and result["risk"]["points"] == 65  # no surgeon check: -25, concern: -10
    assert result["query"]["name"] == "Test Clinic, Dr. Jane Doe"
    assert calls == [{"target": "Test Clinic", "procedure": "Rhinoplasty", "location": "Istanbul, Turkey",
                      "surgeon": "Jane Doe"}]


def test_check_needs_clinic_and_surgeon(api):
    assert api.post("/api/v1/check", json={"clinic": "Test Clinic", "surgeon": "",
                                           "procedure": "Rhinoplasty"}).status_code == 422


def test_password_gate_blocks_new_checks_and_the_picker(api, monkeypatch):
    monkeypatch.setenv("CLINICGUARD_PASSWORD", "s3cret")
    calls = []
    monkeypatch.setattr(agent, "run", fake_run(calls))
    body = {"clinic": "Test Clinic", "surgeon": "Jane Doe", "procedure": "Rhinoplasty"}
    assert api.post("/api/v1/check", json=body).status_code == 401
    assert api.post("/api/v1/surgeons", json=body).status_code == 401
    assert api.post("/api/v1/check", json=body, headers={"X-Access-Password": "wrong"}).status_code == 401
    assert not calls
    assert api.post("/api/v1/check", json=body, headers={"X-Access-Password": "s3cret"}).status_code == 200
    assert len(calls) == 1


def test_sign_in_locks_after_repeated_wrong_passwords(api, monkeypatch):
    monkeypatch.setenv("CLINICGUARD_PASSWORD", "s3cret")
    assert api.post("/api/v1/sign-in", json={"password": "s3cret"}).json() == {"ok": True}
    codes = [api.post("/api/v1/sign-in", json={"password": "x"}).status_code for _ in range(main.MAX_FAILS)]
    assert codes[:-1] == [401] * (main.MAX_FAILS - 1) and codes[-1] == 429
    assert api.post("/api/v1/sign-in", json={"password": "s3cret"}).status_code == 429  # locked for a minute


def test_daily_limit_stops_new_checks(api, monkeypatch):
    monkeypatch.setattr(main, "DAILY_LIMIT", 0)
    monkeypatch.setattr(agent, "run", fake_run([]))
    r = api.post("/api/v1/check", json={"clinic": "A", "surgeon": "B", "procedure": "Rhinoplasty"})
    assert r.status_code == 429 and r.json()["detail"] == "daily-limit"


def test_agent_failure_ends_the_stream_with_an_error(api, monkeypatch):
    def broken(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setattr(agent, "run", broken)
    evs = events(api.post("/api/v1/check", json={"clinic": "A", "surgeon": "B", "procedure": "X"}).text)
    assert evs == [("error", {"error": "RuntimeError: boom"})]


def test_picker_returns_candidates(api, monkeypatch):
    found = [{"name": "Jane Doe", "title": "Dr.", "url": "https://x.test/a"},
             {"name": "Jane Doe", "title": "Prof. Dr.", "url": "https://x.test/b"}]
    monkeypatch.setattr("clinicguard.surgeons.find_candidates", lambda *a, **k: found)
    r = api.post("/api/v1/surgeons", json={"clinic": "Test Clinic", "surgeon": "Jane Doe"})
    assert r.json() == {"candidates": found}


def test_recent_check_opens_from_the_saved_report_without_a_password(api, monkeypatch):
    monkeypatch.setenv("CLINICGUARD_PASSWORD", "secret")
    risk = {"points": 65, "light": "yellow"}
    main.store().save("Test Clinic", "Rhinoplasty", REPORT, risk, REPORT["findings"])
    monkeypatch.setattr(agent, "run", lambda *a, **k: pytest.fail("a saved report must not run the agent"))
    r = api.post("/api/v1/saved", json={"target": "Test Clinic", "procedure": "Rhinoplasty"})
    assert r.status_code == 200
    body = r.json()
    assert body["risk"] == risk and body["report"]["clinic_name"] == "Test Clinic" and "why" in body
    assert "cost_usd" not in json.dumps(body)
    assert api.post("/api/v1/saved", json={"target": "Other Clinic", "procedure": "Rhinoplasty"}).status_code == 404
