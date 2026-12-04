"""Owner-only run metrics: one JSON line per check (cost, time, tokens, verdict) for later product reports.

Patients never see these numbers. The file lives in data/ (gitignored). On Streamlit Community Cloud the disk is
reset when the app restarts, so download it from Operator settings (?admin=1, signed in) before that.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "data" / "run_log.jsonl"


def log_path() -> Path:
    return Path(os.getenv("CLINICGUARD_RUN_LOG") or DEFAULT_PATH)


def record(result, query: dict, path: Path | None = None) -> dict:
    """Append one line for a finished check. Never raises: losing a metrics line must not break a check."""
    risk = result.risk or {}
    row = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "target": query.get("name", ""), "location": query.get("location", ""),
           "procedure": query.get("procedure", ""), "provider": result.provider, "model": result.model,
           "light": risk.get("light"), "points": risk.get("points"),
           "latency_s": round(result.latency_s, 2), "cost_usd": round(result.cost_usd, 5),
           "prompt_tokens": result.prompt_tokens, "completion_tokens": result.completion_tokens,
           "grounded_ratio": result.grounded_ratio, "reused_checks": len(result.cached_checks or []),
           "error": (result.error or "")[:200] or None}
    try:
        p = path or log_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return row


def read_text(path: Path | None = None) -> str:
    p = path or log_path()
    return p.read_text(encoding="utf-8") if p.exists() else ""
