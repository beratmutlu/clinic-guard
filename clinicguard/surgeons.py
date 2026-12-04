"""Before a check: find every doctor at the clinic whose name matches what the patient typed.

Two or more people can share a name in one hospital group. When the search shows more than one, the app lists
them and the patient picks the right one before the (expensive) full check starts. Every candidate must be named
on a page the search actually returned; anything else is dropped. Failures return [] so the check just runs.
"""
import json
import re

from openai import OpenAI

from clinicguard import config
from clinicguard.advisor import LANG_NAMES
from clinicguard.store import entity_key
from clinicguard.tavily_client import Tavily

TITLE_WORDS = re.compile(r"^(?:(?:op|uzm|do[cç]|prof|dr|med|mr|ms|mrs|miss|assoc|asst|yrd|öğr|ogr|üyesi|uyesi)\.?\s+)+",
                         re.I)
MAX_CANDIDATES = 6

PROMPT = """You help a patient pick the right surgeon before a safety check.
Patient typed: surgeon "{name}" at clinic "{clinic}"{where}.
From the search results only, list the distinct doctors linked to this clinic (or its branches) whose name
matches: the same first and last name, or the same surname with extra middle names. Different people who share
a name are listed separately; tell them apart by specialty, department, branch or title. Merge results that
describe the same person. Never invent a person, specialty or URL. Write "specialty" and "where" in {lang}.
Reply with only JSON: {{"candidates": [{{"name": "full name as written, no title", "title": "e.g. Op. Dr. or
Prof. Dr., empty if unknown", "specialty": "e.g. Plastic surgery, empty if unknown", "where": "branch or
department, empty if unknown", "url": "the result URL that names this person"}}]}}"""


def bare_name(surgeon: str) -> str:
    """'Op. Dr. Ayşe Kaya (Plastic surgery)' -> 'Ayşe Kaya'."""
    return TITLE_WORDS.sub("", re.sub(r"\s*\(.*?\)", "", surgeon or "").strip()).strip()


def _parse(text: str):
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    start, end = text.find("{"), text.rfind("}")
    try:
        return json.loads(text[start:end + 1]) if start >= 0 < end else None
    except ValueError:
        return None


def _clean(raw, urls: set[str], name: str) -> list[dict]:
    """Keep candidates that cite a returned page and share the typed surname; drop duplicates."""
    surname = (entity_key(name).split() or [""])[-1]
    out, seen = [], set()
    for c in (raw or {}).get("candidates") or []:
        if not isinstance(c, dict):
            continue
        c = {k: str(c.get(k) or "").strip()[:120] for k in ("name", "title", "specialty", "where", "url")}
        c["name"] = bare_name(c["name"]) or c["name"]
        if not c["name"] or c["url"].rstrip("/") not in urls or surname not in entity_key(c["name"]).split():
            continue
        key = (entity_key(c["name"]), entity_key(c["specialty"]))
        if key not in seen:
            seen.add(key)
            out.append(c)
    return out[:MAX_CANDIDATES]


def full_name(c: dict, fallback_title: str = "Dr.") -> str:
    """What the agent receives for a picked candidate: title, name and the specialty as a hint."""
    base = f"{c.get('title') or fallback_title} {c['name']}".strip()
    return f"{base} ({c['specialty']})" if c.get("specialty") else base


def find_candidates(clinic: str, surgeon: str, location: str, provider_name: str, client=None,
                    tavily=None, lang: str = "en") -> list[dict]:
    name = bare_name(surgeon)
    if not (clinic.strip() and name):
        return []
    prov = config.provider(provider_name)
    try:
        if client is None:
            if prov.missing():
                return []
            client = OpenAI(base_url=prov.base_url, api_key=prov.api_key, max_retries=2, timeout=60)
        tavily = tavily or Tavily(config.TAVILY_API_KEY)
        results, urls = [], set()
        for query in (f'"{name}" {clinic}', f"{name} {clinic} {location} doctor".replace("  ", " ")):
            for r in tavily.search(query, max_results=6):
                if r["url"].rstrip("/") not in urls:
                    urls.add(r["url"].rstrip("/"))
                    results.append({"url": r["url"], "title": r.get("title", "")[:150],
                                    "content": (r.get("content") or "")[:500]})
        if not results:
            return []
        where = f" in {location}" if location.strip() else ""
        resp = client.chat.completions.create(model=prov.model, messages=[
            {"role": "system", "content": PROMPT.format(name=name, clinic=clinic.strip(), where=where,
                                                         lang=LANG_NAMES.get(lang, "English"))},
            {"role": "user", "content": json.dumps(results, ensure_ascii=False)}])
        return _clean(_parse(resp.choices[0].message.content), urls, name)
    except Exception:  # search or model trouble: skip the picker, the full check still runs
        return []
