"""The investigation agent: the model plans the checks and calls tools; code enforces grounding."""
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from openai import BadRequestError, OpenAI

from . import config, google_reviews, verify
from .scoring import score
from .store import REQUIRED_CHECKS, Store, entity_key
from .tavily_client import Tavily
from .tools import TOOLS

SYSTEM_PROMPT = """You are ClinicGuard, an independent pre-booking safety investigator for patients \
considering cosmetic surgery abroad. You take no commission from clinics.

Investigate the clinic and surgeon the patient gives you. Decide yourself which checks to run and in \
what order, and dig deeper when something is unclear. Cover at least:
- surgeon_credentials: specialist qualification, membership of national plastic surgery societies and ISAPS
- clinic_license: authorisation by the national health ministry (for Turkey: health tourism authorisation)
- accreditation: international accreditation such as JCI
- malpractice_news: lawsuits, complaints, deaths or regulator actions in the news
- reviews: complaint patterns and signs of fake reviews
- pricing: whether the price is far below the market for this procedure

Rules:
- Only state what your sources show. If you could not find evidence, use status "not_found"; never \
guess and never treat missing evidence as proof of wrongdoing.
- Use neutral language ("no record was found"), never accusations.
- Status means the result of the check: "verified" = checked and no problem found; "concern" = you found a \
problem (complaint patterns, lawsuits, a price far below market), with a severity. Finding complaints is a \
concern, not "verified".
- Every "verified" or "concern" finding must cite URLs you actually retrieved.
- Search in English and in the clinic's local language.
- Never choose a surgeon on the patient's behalf. If the patient named no surgeon, do not research or \
report on individual surgeons.
- For reviews, search at least one complaint platform in the clinic's local language (Turkey: Şikayetvar) \
before you call reviews verified; marketing aggregators alone are not enough.
- When you are done, call submit_report exactly once."""

NO_SURGEON = {"check": "surgeon_credentials", "status": "not_found", "source_urls": [],
              "detail": "No surgeon was named, so no surgeon could be checked. Ask the clinic which surgeon "
                        "will operate, then check that surgeon."}
COMPLAINT_WORDS = re.compile(r"şikayet|sikayet|complaint", re.I)
COMPLAINT_SITES = ("sikayetvar.com",)
PATTERN_WORDS = re.compile(r"complaints?|grievances?|şikayet|sikayet|negative (reviews?|experiences?)|"
                           r"pattern of", re.I)
NEGATED = re.compile(r"\b(no|not any|without|few|zero)\b[^.]{0,40}(complaints?|grievances?|pattern|şikayet)", re.I)


def _flag_complaint_patterns(findings: list[dict]) -> list[dict]:
    """A reviews finding that cites a complaint platform and describes complaints is a concern, whatever
    status the model chose: 'verified' would hide it from the score (seen with Nemotron on 2026-12-02)."""
    out = []
    for f in findings:
        detail = f.get("detail") or ""
        if f.get("check") == "reviews" and f.get("status") == "verified" \
                and any(s in u for u in f.get("source_urls") or [] for s in COMPLAINT_SITES) \
                and PATTERN_WORDS.search(detail) and not NEGATED.search(detail):
            f = {**f, "status": "concern", "severity": "low",
                 "detail": detail + " (Scored as a low concern: the cited complaint platform lists patient "
                                    "complaints.)"}
        out.append(f)
    return out

MAX_REPAIRS = 2
UNCONFIRMED_SUMMARY = "Some claims could not be confirmed on the cited pages. See each check below."
ABSENCE_CHECKS = {"malpractice_news", "reviews"}  # "verified" here means nothing was found


@dataclass
class RunResult:
    provider: str
    model: str
    report: dict | None = None
    risk: dict | None = None
    events: list[str] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    latency_s: float = 0.0
    steps: int = 0
    grounded_ratio: float | None = None
    cached_checks: list[str] = field(default_factory=list)
    error: str | None = None


def _norm(url: str) -> str:
    return url.strip().rstrip("/").lower()


def grounding_problems(report: dict, seen_urls: set[str]) -> tuple[list[str], float | None]:
    """Return problems with citations, plus the share of cited URLs that were really retrieved."""
    problems, cited, grounded = [], 0, 0
    for i, f in enumerate(report.get("findings", [])):
        urls = f.get("source_urls") or []
        if f.get("status") in ("verified", "concern") and not urls:
            problems.append(f"finding {i} ({f.get('check')}) has no source_urls")
        for u in urls:
            cited += 1
            if _norm(u) in seen_urls:
                grounded += 1
            else:
                problems.append(f"finding {i} cites {u}, which you never retrieved")
    return problems, (grounded / cited if cited else None)


def _cache_note(cached: list[dict], todo: list[str]) -> str:
    known = [{k: f[k] for k in ("check", "status", "severity", "detail") if k in f} for f in cached]
    return ("\n\nThese findings are already established from recent, source-verified evidence or the official "
            "Ministry of Health registry:\n"
            + json.dumps(known, ensure_ascii=False)
            + "\nDo not re-investigate them and do not include them in your report's findings; they are "
              "merged in automatically. Do take them into account in your summary.\n"
              f"Investigate only: {', '.join(todo)}.")


def _check_claims(findings: list[dict], clinic: str, surgeon: str, client, model: str, tavily,
                  res: RunResult, emit: Callable[[str], None]) -> tuple[list[dict], set[str], bool]:
    """Keep only claims the cited pages support. Returns (findings, checks that must not be cached, whether any
    claim was removed)."""
    emit("Checking claims against the cited pages")
    try:
        checked = verify.check_findings(findings, clinic, surgeon, client, model, tavily)
    except Exception as e:  # a checker failure must never cost the patient their report
        emit(f"Could not double-check claims: {type(e).__name__}: {e}")
        marked = [{**f, "detail": (f.get("detail") or "") + verify.UNCHECKED_NOTE}
                  if f.get("status") in ("verified", "concern") else f for f in findings]
        return marked, {f.get("check") for f in findings}, False
    res.prompt_tokens += checked.prompt_tokens
    res.completion_tokens += checked.completion_tokens
    held = {findings[i].get("check") for i in checked.unchecked | checked.downgraded}
    removed = any(not (findings[i].get("status") == "verified" and findings[i].get("check") in ABSENCE_CHECKS)
                  for i in checked.downgraded)
    return checked.findings, held, removed


def _add_rating(report: dict, clinic: str, location: str, emit: Callable[[str], None]) -> dict:
    """The report with the clinic's current Google rating, if there is a certain one. A surgeon's name alone
    is not looked up: the rating belongs to a place."""
    report = {k: v for k, v in report.items() if k != "google"}  # only code may supply a rating
    if clinic and not looks_like_surgeon(clinic) and (found := google_reviews.lookup(clinic, location)):
        report["google"] = found
        emit(f"Google rating: {found['rating']} stars from {found['count']} reviews")
    return report


def _save(cache: Store, target: str, procedure: str, report: dict, res: RunResult,
          new_findings: list[dict], seen_urls: set[str], emit: Callable[[str], None]) -> None:
    """Store only findings whose every citation was really retrieved, so the cache never launders a bad URL."""
    grounded = [f for f in new_findings
                if all(_norm(u) in seen_urls for u in f.get("source_urls") or [])
                and (f.get("source_urls") or f.get("status") == "not_found")]
    try:
        kept = {k: v for k, v in report.items() if k != "google"}  # Google's content is not ours to keep
        cache.save(target, procedure, kept, res.risk, grounded, res.provider, res.model)
    except Exception as e:  # a cache failure must never cost the patient their report
        emit(f"Could not save evidence: {type(e).__name__}: {e}")


REGISTRY_BY_COUNTRY = {"turkey": "moh_health_tourism", "turkiye": "moh_health_tourism",
                       "poland": "pl_rpwdl", "polska": "pl_rpwdl"}


def _registry_scope(location: str) -> tuple[str | None, str | None]:
    """Which official register applies, and the city to filter by: Turkey (also when no location is given)
    -> the Ministry health-tourism lists, Poland -> RPWDL, anything else -> none. Returns (source, city)."""
    if not location.strip():
        return "moh_health_tourism", None
    parts = [entity_key(x) for x in location.split(",") if entity_key(x)]
    source = next((REGISTRY_BY_COUNTRY[w] for part in parts for w in part.split() if w in REGISTRY_BY_COUNTRY), None)
    if not source:
        return None, None
    city = parts[0] if len(parts) > 1 and parts[0] not in REGISTRY_BY_COUNTRY else None
    return source, city


def _registry_hits(target: str, city: str | None = None, source: str | None = None) -> list[dict]:
    """Ministry of Health registry lookup (layer A). No database or any error: no hits, silently."""
    try:
        from . import registries
        if not Path(registries.DB_PATH).exists():
            return []
        return registries.lookup(target, city, source) if source else registries.lookup(target, city)
    except Exception:
        return []


SURGEON_TITLES = {"dr", "op", "prof", "doc", "uzm"}  # Dr., Op. Dr., Prof. Dr., Doç. Dr., Uzm. Dr.
COURTESY_TITLES = {"mr", "ms", "mrs", "miss"}  # UK and Irish consultant surgeons drop "Dr."


def looks_like_surgeon(target: str) -> bool:
    words = entity_key(target).split()
    return bool(words) and words[0] in SURGEON_TITLES


def as_surgeon(name: str) -> str:
    """Name from the separate surgeon field, with a 'Dr.' title when none is given, so the surgeon rules apply."""
    name = name.strip()
    first = entity_key(name).split()[:1]
    return name if not name or names_surgeon(name) or set(first) & COURTESY_TITLES else f"Dr. {name}"


def names_surgeon(target: str) -> bool:
    """True if the input names a surgeon anywhere ('Clinic X, Op. Dr. Y' counts)."""
    return any(w in SURGEON_TITLES for w in entity_key(target).split())


def _require_complaint_search(findings: list[dict], searched: bool) -> list[dict]:
    """Reviews may only be 'verified' after a complaint-platform search; otherwise they become not_found."""
    if searched:
        return findings
    return [{"check": "reviews", "status": "not_found", "source_urls": [],
             "detail": "Not verified: no complaint platform was searched for this clinic."}
            if f.get("check") == "reviews" and f.get("status") == "verified" else f for f in findings]


def _exact_hit(target: str, location: str, practice: bool | None = None) -> dict | None:
    """CONTRACT rule for callers: exactly one entry scoring 1.0, else nothing. `practice` limits the search to
    private practices (True), to everything else (False), or not at all (None)."""
    source, city = _registry_scope(location)
    if not source:
        return None
    exact = [h for h in _registry_hits(target, city, source) if h.get("score") == 1.0
             and (practice is None or (h.get("category") == "private_practice") == practice)]
    if source == "pl_rpwdl":
        # RPWDL lists one place as provider and as establishment: same name and city in both = one hit
        exact = list({(entity_key(h["name"]), entity_key(h.get("city") or ""), h.get("category")): h
                      for h in exact}.values())
        if len({(entity_key(h["name"]), entity_key(h.get("city") or "")) for h in exact}) == 1 and \
                len(exact) == len({h.get("category") for h in exact}):
            return exact[0]
        return None
    return exact[0] if len(exact) == 1 else None  # Turkey: several rows with one name stay ambiguous


def _registry_finding(target: str, location: str = "") -> dict | None:
    """Clinic licence from the registry. For a surgeon's name, private practices are left out: where the
    surgeon operates is not settled by their practice licence (that is _practice_finding's note)."""
    h = _exact_hit(target, location, practice=False if looks_like_surgeon(target) else None)
    if not h:
        return None
    where = f"{h['name']} ({h.get('city') or 'city not listed'})"
    if h.get("source") == "pl_rpwdl":
        detail = (f"Registered in Poland's official register of healthcare providers (RPWDL, Ministry of Health): "
                  f"{where}. Source: RPWDL via dane.gov.pl, CC BY 4.0.")
    else:
        detail = (f"Listed by the Turkish Ministry of Health as holding an international health tourism "
                  f"authorisation: {where}.")
    return {"check": "clinic_license", "status": "verified", "source_urls": [h["url"]], "detail": detail}


def _practice_finding(target: str, location: str = "") -> dict | None:
    """G8: a surgeon's own private practice in the registry. It proves the practice's authorisation only,
    so it is an `other` note and never settles surgeon_credentials (no specialty claim)."""
    if not looks_like_surgeon(target) or _registry_scope(location)[0] != "moh_health_tourism":
        return None
    h = _exact_hit(target, location, practice=True)
    if not h:
        return None
    return {"check": "other", "status": "verified", "source_urls": [h["url"]],
            "detail": f"The Turkish Ministry of Health lists a private practice under this name ({h['name']}, "
                      f"{h.get('city') or 'city not listed'}) with an international health tourism authorisation. "
                      f"This confirms the practice's authorisation, not the surgeon's specialty."}


def _finalise(findings: list[dict], seen_urls: set[str]) -> list[dict]:
    """Last grounding gate: drop unretrieved URLs (a claim left without sources becomes not_found), then keep
    one entry per check unless there is real evidence (no 'not_found' next to a concern for the same check)."""
    out = []
    for f in findings:
        urls = [u for u in f.get("source_urls") or [] if _norm(u) in seen_urls]
        if f.get("status") in ("verified", "concern") and not urls:
            f = {"check": f.get("check"), "status": "not_found", "detail": "No retrievable source confirmed this."}
        out.append({**f, "source_urls": urls})
    real = {f["check"] for f in out if f.get("status") != "not_found"}
    seen_nf: set = set()
    return [f for f in out if f.get("status") != "not_found"
            or (f["check"] not in real and not (f["check"] in seen_nf or seen_nf.add(f["check"])))]


def run(target: str, procedure: str, provider_name: str = "nebius",
        on_event: Callable[[str], None] | None = None,
        client: OpenAI | None = None, tavily: Tavily | None = None,
        use_cache: bool = True, store: Store | None = None, location: str = "",
        surgeon: str = "") -> RunResult:
    """Investigate a clinic and/or a surgeon. With use_cache, fresh findings from the evidence store are reused
    and only missing or expired checks are researched. The benchmark passes use_cache=False for a fair comparison.
    `location` ("Istanbul, Turkey") goes to the model and scopes the registry. `surgeon` is a separate name
    field (a "Dr." title is added when missing); `target` may then be empty. The cache key is clinic + surgeon."""
    clinic, surgeon = target.strip(), as_surgeon(surgeon)
    target = ", ".join(x for x in (clinic, surgeon) if x)  # cache key and display name from here on
    prov = config.provider(provider_name)
    res = RunResult(provider=prov.name, model=prov.model)
    start = time.perf_counter()

    def emit(msg: str):
        res.events.append(msg)
        if on_event:
            on_event(msg)

    cache = (store or Store(config.DB_PATH)) if use_cache else None
    cached = [{k: v for k, v in f.items() if k != "retrieved_at"}
              for f in (cache.fresh_findings(target, procedure) if cache else [])]
    res.cached_checks = sorted({f["check"] for f in cached})
    if res.cached_checks:
        emit(f"Reusing recent evidence for: {', '.join(res.cached_checks)}")
    # registry (layer A): a single exact Ministry of Health match settles clinic_license without the model
    lookup_name = clinic if surgeon else target  # the licence lookup never sees the separate surgeon field
    reg = _registry_finding(lookup_name, location) \
        if lookup_name and "clinic_license" not in res.cached_checks else None
    if reg:
        emit("Registry: the official register lists this clinic (clinic_license verified)")
        cached = cached + [reg]
    # a specialty hint from the surgeon picker ('Dr. X (Plastic surgery)') is not part of the registered name
    practice = _practice_finding(re.sub(r"\s*\(.*?\)", "", surgeon) or target, location)
    if practice:
        emit("Registry: Ministry of Health lists this surgeon's private practice (authorisation only, not specialty)")
        cached = cached + [practice]
    if not surgeon and not names_surgeon(target):  # never let the model pick a surgeon for the patient
        cached = [f for f in cached if f["check"] != "surgeon_credentials"] + [NO_SURGEON]
        res.cached_checks = [c for c in res.cached_checks if c != "surgeon_credentials"]
        emit("No surgeon named: the report asks which surgeon will operate")
    todo = [c for c in REQUIRED_CHECKS if c not in {f["check"] for f in cached}]

    if cached and not todo and cache:  # everything is known: no model call, no search
        prev = cache.latest_report(target, procedure) or {}
        res.report = {"clinic_name": prev.get("clinic_name", target), "surgeon_name": prev.get("surgeon_name", ""),
                      "procedure": procedure, "summary": prev.get("summary", ""), "findings": cached,
                      "questions_to_ask": prev.get("questions_to_ask", [])}
        res.report = _add_rating(res.report, clinic, location, emit)
        res.risk = score(res.report)
        res.grounded_ratio = 1.0 if any(f["source_urls"] for f in cached) else None
        emit("All checks are fresh in the evidence store; report built without new research")
        res.latency_s = round(time.perf_counter() - start, 2)
        return res

    if client is None:
        if missing := prov.missing():
            res.error = "Missing settings in .env: " + ", ".join(missing)
            return res
        client = OpenAI(base_url=prov.base_url, api_key=prov.api_key, max_retries=5)  # backs off on 429
    tavily = tavily or Tavily(config.TAVILY_API_KEY)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": (f"Clinic: {clinic or 'not given'}\nSurgeon: {surgeon}" if surgeon
                                     else f"Clinic / surgeon: {target}") + f"\nProcedure: {procedure}"
                                    + (f"\nLocation: {location}" if location.strip() else "")
                                    + (_cache_note(cached, todo) if cached else "")},
    ]
    cached_set = {f["check"] for f in cached} - {"other"}  # the model may still add its own "other" notes
    # cached findings were grounded when stored, so their URLs count as retrieved
    seen_urls: set[str] = {_norm(u) for f in cached for u in f["source_urls"]}
    repairs = 0
    complaint_searched = False
    sampling = {"temperature": 0.2}

    submit_only = [t for t in TOOLS if t["function"]["name"] == "submit_report"]

    def complete(final: bool = False):
        nonlocal sampling
        try:
            # on the last steps only submit_report is offered, so a long investigation still ends in a report
            return client.chat.completions.create(
                model=prov.model, messages=messages, tools=submit_only if final else TOOLS, tool_choice="auto",
                **sampling)
        except BadRequestError as e:
            if sampling and "temperature" in str(e):  # some reasoning models only accept the default
                sampling = {}
                return complete(final)
            raise

    try:
        for step in range(config.MAX_STEPS):
            res.steps = step + 1
            final = step >= config.MAX_STEPS - 2
            if final and step == config.MAX_STEPS - 2:
                messages.append({"role": "user", "content": "Step limit reached. Stop researching and call "
                                 "submit_report now with the evidence you have; mark anything unverified not_found."})
            resp = complete(final)
            if resp.usage:
                res.prompt_tokens += resp.usage.prompt_tokens
                res.completion_tokens += resp.usage.completion_tokens
            msg = resp.choices[0].message

            if not msg.tool_calls:
                messages.append({"role": "assistant", "content": msg.content or ""})
                messages.append({"role": "user", "content": "Continue the investigation with tools, "
                                                            "or call submit_report if you are done."})
                continue

            messages.append({
                "role": "assistant", "content": msg.content or "",
                "tool_calls": [{"id": tc.id, "type": "function",
                                "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                               for tc in msg.tool_calls],
            })

            for tc in msg.tool_calls:
                name = tc.function.name
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args, output = {}, {"error": "arguments were not valid JSON"}
                    name = "_invalid"

                if name == "web_search":
                    emit(f"Searching: {args.get('query')}")
                    complaint_searched |= bool(COMPLAINT_WORDS.search(args.get("query") or "")) or any(
                        s in d for d in (args.get("include_domains") or []) for s in COMPLAINT_SITES)
                    try:
                        hits = tavily.search(args.get("query", ""), include_domains=args.get("include_domains"))
                    except Exception as e:  # a failed search must not end the whole check
                        emit(f"Search unavailable ({type(e).__name__}); continuing")
                        hits = {"error": "search unavailable right now; use other results or mark not_found"}
                    if isinstance(hits, list):
                        seen_urls.update(_norm(h["url"]) for h in hits)
                    output = hits
                elif name == "read_page":
                    urls = (args.get("urls") or [])[:3]
                    emit(f"Reading: {', '.join(urls)}")
                    try:
                        pages = tavily.extract(urls)
                    except Exception as e:
                        emit(f"Page read unavailable ({type(e).__name__}); continuing")
                        pages = {"error": "page could not be read; do not cite it"}
                    if isinstance(pages, list):
                        seen_urls.update(_norm(p["url"]) for p in pages)
                    output = pages
                elif name == "submit_report":
                    own = [f for f in args.get("findings", []) if f.get("check") not in cached_set]
                    args = {**args, "findings": own + cached}
                    problems, ratio = grounding_problems(args, seen_urls)
                    if problems and repairs < MAX_REPAIRS:
                        repairs += 1
                        emit(f"Grounding check failed ({len(problems)} issues), asking the model to fix them")
                        output = {"error": "Report rejected. Fix these citation problems and resubmit: "
                                           "remove unsupported claims or mark them not_found.",
                                  "problems": problems}
                    else:
                        searched = complaint_searched or any(s in u for u in seen_urls for s in COMPLAINT_SITES)
                        own = _flag_complaint_patterns(_require_complaint_search(own, searched))
                        raw_own, own = own, _finalise(own, seen_urls)
                        own, held, removed = _check_claims(own, clinic, surgeon, client, prov.model, tavily,
                                                           res, emit)
                        own = _finalise(own, seen_urls)
                        args = {**args, "findings": own + cached}
                        if removed:  # the model wrote its summary before the check
                            args["summary"] = UNCONFIRMED_SUMMARY
                        args = _add_rating(args, clinic, location, emit)
                        res.report, res.grounded_ratio = args, ratio
                        res.risk = score(args)
                        emit("Report accepted")
                        if cache:
                            # store the model's own grounded and checked findings only, never a downgraded claim
                            grounded = {(f.get("check"), f.get("detail")) for f in raw_own
                                        if all(_norm(u) in seen_urls for u in f.get("source_urls") or [])}
                            keep = [f for f in own if f.get("check") not in held
                                    and (f.get("check"), f.get("detail")) in grounded]
                            _save(cache, target, procedure, args, res, keep, seen_urls, emit)
                        output = {"ok": True}
                elif name != "_invalid":
                    output = {"error": f"unknown tool {name}"}

                messages.append({"role": "tool", "tool_call_id": tc.id,
                                 "content": json.dumps(output, ensure_ascii=False)})
            if res.report:
                break
        else:
            res.error = f"No report after {config.MAX_STEPS} steps"
    except Exception as e:  # surface API/network errors in the UI and the benchmark
        res.error = f"{type(e).__name__}: {e}"

    res.latency_s = round(time.perf_counter() - start, 2)
    res.cost_usd = prov.cost(res.prompt_tokens, res.completion_tokens)
    return res
