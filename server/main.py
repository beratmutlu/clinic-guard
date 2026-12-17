"""HTTP API for the Next.js frontend in web/. Same agent, scoring and stores as the Streamlit app (app.py).

Routes live under /api/v1. On Vercel the Next.js service owns every other path (see vercel.json).

- GET  /api/v1/meta                 what the landing page needs: gate, registries, samples, recent checks
- POST /api/v1/sign-in              check the shared beta password (sent later as X-Access-Password)
- POST /api/v1/saved                open a recent check from its saved report (free, no password)
- GET  /api/v1/samples/{id}?lang=   a recorded sample report, no new research
- POST /api/v1/surgeons             same-name doctors at a clinic (the picker); needs the password
- POST /api/v1/check                run a check; Server-Sent Events: "step" events, then "result" or "error"

Money-spending routes need the password when CLINICGUARD_PASSWORD is set. A check whose evidence is all
fresh in the store costs nothing and stays open, like in the Streamlit app.
"""
import json
import os
import queue
import shutil
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _prepare_runtime() -> None:
    """Vercel Functions can only write to /tmp. Point the stores there and copy the registry database that
    the build downloaded (tools/build_registry.py), because registries.Registry opens it read-write."""
    if not os.getenv("VERCEL"):
        return
    os.environ.setdefault("CLINICGUARD_DB", "/tmp/clinicguard.db")
    os.environ.setdefault("CLINICGUARD_RUN_LOG", "/tmp/run_log.jsonl")
    src, dst = ROOT / "data" / "registries.db", Path("/tmp/registries.db")
    if src.exists() and not dst.exists():
        shutil.copyfile(src, dst)
    os.environ.setdefault("CLINICGUARD_REGISTRY_DB", str(dst))


_prepare_runtime()

from fastapi import FastAPI, Header, HTTPException, Request  # noqa: E402
from fastapi.responses import StreamingResponse  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from clinicguard import advisor, agent, config, registries, report_i18n, runlog, surgeons  # noqa: E402
from clinicguard.advisor import explain_score  # noqa: E402
from clinicguard.auth import password_ok, required_password  # noqa: E402
from clinicguard.i18n import LANGS  # noqa: E402
from clinicguard.samples import as_result, load_samples  # noqa: E402
from clinicguard.store import REQUIRED_CHECKS, Store  # noqa: E402

DAILY_LIMIT = int(os.getenv("CLINICGUARD_DAILY_LIMIT", "50") or 50)
HEARTBEAT_S = 10  # keep the stream alive while the model thinks (idle HTTP/1.1 connections get closed)
MAX_FAILS, LOCK_SECONDS = 5, 60

app = FastAPI(title="ClinicGuard API", docs_url="/api/v1/docs", openapi_url="/api/v1/openapi.json")
_store: Store | None = None
_fails: dict[str, tuple[int, float]] = {}  # client ip -> (wrong passwords, locked until); per instance


def store() -> Store:
    global _store
    if _store is None or _store.path != config.DB_PATH:
        _store = Store(config.DB_PATH)
    return _store


def default_provider() -> str:
    """The open model when its key is set, else the baseline. End users never choose a model."""
    return next((p for p in config.PROVIDERS if not config.provider(p).missing()), config.PROVIDERS[-1])


def lang_or_en(lang: str | None) -> str:
    return lang if lang in LANGS else "en"


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() or (request.client.host if request.client else "?")


def allowed(password: str | None) -> bool:
    expected = required_password()
    return not expected or password_ok(password or "", expected)


def check_key(clinic: str, surgeon: str) -> str:
    """Same key as agent.run builds (clinic and surgeon joined), used for cache lookups."""
    return ", ".join(x for x in (clinic.strip(), agent.as_surgeon(surgeon) if surgeon.strip() else "") if x)


def fully_cached(key: str, procedure: str) -> bool:
    return {f["check"] for f in store().fresh_findings(key, procedure)} >= set(REQUIRED_CHECKS)


def registry_status() -> dict:
    path = Path(registries.DB_PATH)
    if not path.exists():
        return {"sources": [], "moh_facilities": 0, "updated": None}
    try:
        with sqlite3.connect(path) as c:
            sources = sorted(r[0] for r in c.execute("SELECT DISTINCT source FROM registry_entry"))
            n, ts = c.execute("SELECT COUNT(*), MAX(fetched_at) FROM registry_entry "
                              "WHERE source='moh_health_tourism'").fetchone()
    except sqlite3.Error:
        return {"sources": [], "moh_facilities": 0, "updated": None}
    updated = datetime.fromtimestamp(ts, timezone.utc).date().isoformat() if ts else None
    return {"sources": sources, "moh_facilities": n or 0, "updated": updated}


def result_payload(result, query: dict, lang: str, sample: str | None = None) -> dict:
    """What the report screen shows. Run metrics (cost, tokens, time) stay in the owner's run log."""
    report, risk = result.report, result.risk
    unmatched = advisor.is_unmatched(report)
    shown, translated = report, False
    if lang != "en" and not unmatched:
        shown = report_i18n.translate_report(report, lang, default_provider())
        translated = shown is not report
    return {"report": shown, "risk": risk, "why": explain_score(shown), "unmatched": unmatched,
            "translated": translated, "query": query, "sample": sample, "model": result.model,
            "cached_checks": result.cached_checks, "events": result.events if unmatched else []}


@app.get("/api/v1/health")
def health():
    return {"ok": True}


@app.get("/api/v1/meta")
def meta():
    recent = []
    for r in store().recent_reports(limit=6):
        recent.append({"target": r["target"], "procedure": r["procedure"],
                       "light": r["risk"].get("light"), "points": r["risk"].get("points")})
    samples = [{"id": s["id"], "name": s.get("query", {}).get("name", ""),
                "location": s.get("query", {}).get("location", ""),
                "procedure": s.get("query", {}).get("procedure", ""), "recorded": s.get("recorded"),
                "light": s["risk"].get("light"), "points": s["risk"].get("points")} for s in load_samples()]
    return {"password_required": bool(required_password()), "registry": registry_status(),
            "samples": samples, "recent": recent}


class SavedQuery(BaseModel):
    target: str = Field(min_length=1, max_length=400)
    procedure: str = Field(min_length=1, max_length=100)
    lang: str = "en"


@app.post("/api/v1/saved")
def saved(body: SavedQuery):
    """Open a recently checked clinic from its saved report: no model call, no cost, so no password."""
    for r in store().recent_reports(limit=50):
        if r["target"] == body.target and r["procedure"] == body.procedure:
            result = agent.RunResult(provider="", model="", report=r["report"], risk=r["risk"])
            query = {"name": r["target"], "location": "", "procedure": r["procedure"]}
            return result_payload(result, query, lang_or_en(body.lang))
    raise HTTPException(404, "not-saved")


class SignIn(BaseModel):
    password: str = Field(max_length=200)


@app.post("/api/v1/sign-in")
def sign_in(body: SignIn, request: Request):
    ip, now = client_ip(request), time.time()
    fails, locked_until = _fails.get(ip, (0, 0.0))
    if locked_until > now:
        raise HTTPException(429, "locked")
    if allowed(body.password):
        _fails.pop(ip, None)
        return {"ok": True}
    fails += 1
    _fails[ip] = (0, now + LOCK_SECONDS) if fails >= MAX_FAILS else (fails, 0.0)
    raise HTTPException(429 if fails >= MAX_FAILS else 401, "locked" if fails >= MAX_FAILS else "wrong")


@app.get("/api/v1/samples/{sample_id}")
def sample(sample_id: str, lang: str = "en"):
    for s in load_samples():
        if s["id"] == sample_id:
            q = s.get("query", {})
            query = {"name": q.get("name", ""), "location": q.get("location", ""),
                     "procedure": q.get("procedure", "")}
            return result_payload(as_result(s), query, lang_or_en(lang), sample=s.get("recorded", "earlier"))
    raise HTTPException(404, "no such sample")


class SurgeonQuery(BaseModel):
    clinic: str = Field(max_length=200)
    surgeon: str = Field(max_length=200)
    location: str = Field("", max_length=200)
    procedure: str = Field("", max_length=100)
    lang: str = "en"


@app.post("/api/v1/surgeons")
def find_surgeons(body: SurgeonQuery, x_access_password: str | None = Header(None)):
    """Doctors at this clinic who match the typed name; more than one means the patient picks."""
    if fully_cached(check_key(body.clinic, body.surgeon), body.procedure):
        return {"candidates": []}  # saved evidence: no picker, the check opens instantly
    if not allowed(x_access_password):
        raise HTTPException(401, "sign-in")
    found = surgeons.find_candidates(body.clinic.strip(), body.surgeon, body.location, default_provider(),
                                     lang=lang_or_en(body.lang))
    return {"candidates": found}


class CheckQuery(BaseModel):
    clinic: str = Field(min_length=1, max_length=200)
    surgeon: str = Field(min_length=1, max_length=200)
    procedure: str = Field(min_length=1, max_length=100)
    location: str = Field("", max_length=200)
    lang: str = "en"


def sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.post("/api/v1/check")
def check(body: CheckQuery, x_access_password: str | None = Header(None)):
    key = check_key(body.clinic, body.surgeon)
    cached = fully_cached(key, body.procedure)
    if not cached and not allowed(x_access_password):
        raise HTTPException(401, "sign-in")
    if not cached and store().runs_today() >= DAILY_LIMIT:
        raise HTTPException(429, "daily-limit")
    lang, provider = lang_or_en(body.lang), default_provider()
    events: queue.Queue = queue.Queue()
    query = {"name": key, "location": body.location.strip(), "procedure": body.procedure}

    def work():
        try:
            result = agent.run(body.clinic.strip(), body.procedure, provider, on_event=lambda m: events.put(("step", m)),
                               location=body.location.strip(), surgeon=body.surgeon.strip())
            if result.prompt_tokens:
                store().record_run()
            runlog.record(result, {**query, "provider": provider, "sample": False})
            if result.report:
                events.put(("result", result_payload(result, query, lang)))
            else:
                events.put(("error", {"error": result.error or "no report"}))
        except Exception as e:  # never leave the stream hanging
            events.put(("error", {"error": f"{type(e).__name__}: {e}"}))
        finally:
            events.put(None)

    threading.Thread(target=work, daemon=True, name="check").start()

    def stream():
        while True:
            try:
                item = events.get(timeout=HEARTBEAT_S)
            except queue.Empty:
                yield ": ping\n\n"
                continue
            if item is None:
                return
            kind, data = item
            yield sse(kind, {"message": data} if kind == "step" else data)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
