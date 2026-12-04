"""Show a finished report in the patient's UI language.

The agent always writes its report in English (one cached copy per clinic, whatever the language). For other
languages, the free-text parts (summary, each finding's detail, questions for the clinic) are translated in one
model call and saved in SQLite, so each report is translated once per language. Clinic names, statuses,
severities, URLs and the score are never touched. Any failure falls back to the English report.
"""
import copy
import hashlib
import json
import re
import sqlite3
import time

from openai import OpenAI

from clinicguard import config
from clinicguard.advisor import LANG_NAMES

PROMPT = """You translate a clinic safety report for patients from English into {lang}.
Rules: translate meaning faithfully, never add, soften or strengthen a claim; keep clinic, hospital, person and
organisation names, accreditation names (JCI, ISAPS, TPRECD), numbers, dates and URLs exactly as they are;
write country and city names the usual {lang} way (Turkey in Turkish is Türkiye);
plain, calm wording a patient understands.
Input is a JSON object {{"summary": str, "details": [str], "questions": [str]}}. Reply with only the same JSON
object with every string translated: same keys, same list lengths, same order."""


def _texts(report: dict) -> dict:
    return {"summary": report.get("summary") or "",
            "details": [f.get("detail") or "" for f in report.get("findings") or []],
            "questions": list(report.get("questions_to_ask") or [])}


def _apply(report: dict, tr: dict) -> dict:
    out = copy.deepcopy(report)
    if out.get("summary"):
        out["summary"] = tr["summary"]
    for f, d in zip(out.get("findings") or [], tr["details"]):
        if f.get("detail"):
            f["detail"] = d
    if out.get("questions_to_ask"):
        out["questions_to_ask"] = tr["questions"]
    return out


def _valid(src: dict, tr) -> bool:
    return (isinstance(tr, dict) and isinstance(tr.get("summary"), str)
            and all(isinstance(tr.get(k), list) and len(tr[k]) == len(src[k])
                    and all(isinstance(x, str) for x in tr[k]) for k in ("details", "questions")))


def _parse(text: str):
    """The JSON object in a model reply (some models wrap it in prose, code fences or a <think> block)."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    start, end = text.find("{"), text.rfind("}")
    try:
        return json.loads(text[start:end + 1]) if start >= 0 < end else None
    except ValueError:
        return None


def _db(path: str) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE IF NOT EXISTS report_translations (key TEXT PRIMARY KEY, body TEXT, created REAL)")
    return con


def translate_report(report: dict, lang: str, provider_name: str, client=None, db_path: str | None = None) -> dict:
    """The report with its free text in `lang`, or the report unchanged (English, or when anything fails)."""
    if lang == "en" or lang not in LANG_NAMES or not report:
        return report
    src = _texts(report)
    if not (src["summary"] or any(src["details"]) or src["questions"]):
        return report
    key = hashlib.sha256((lang + json.dumps(src, ensure_ascii=False, sort_keys=True)).encode()).hexdigest()
    path = db_path or config.DB_PATH
    try:
        with _db(path) as con:
            row = con.execute("SELECT body FROM report_translations WHERE key = ?", (key,)).fetchone()
        if row:
            return _apply(report, json.loads(row[0]))
    except (sqlite3.Error, ValueError):
        pass
    prov = config.provider(provider_name)
    try:
        if client is None:
            if prov.missing():
                return report
            client = OpenAI(base_url=prov.base_url, api_key=prov.api_key, max_retries=2, timeout=60)
        resp = client.chat.completions.create(model=prov.model, messages=[
            {"role": "system", "content": PROMPT.format(lang=LANG_NAMES[lang])},
            {"role": "user", "content": json.dumps(src, ensure_ascii=False)}])
        tr = _parse(resp.choices[0].message.content)
    except Exception:  # network, quota, model errors: the English report is still correct
        return report
    if not _valid(src, tr):
        return report
    try:
        with _db(path) as con:
            con.execute("INSERT OR REPLACE INTO report_translations VALUES (?, ?, ?)",
                        (key, json.dumps(tr, ensure_ascii=False), time.time()))
    except sqlite3.Error:
        pass
    return _apply(report, tr)
