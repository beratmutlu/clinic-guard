# ClinicGuard contract

The interfaces and rules every branch must keep. Change this file only in a PR that also changes the code
it describes, and say so in the PR title (`contract: ...`). Work in progress is tracked in
[TASKS.md](TASKS.md).

## Invariants (never break these)

1. **Grounding.** Every finding with status `verified` or `concern` cites at least one URL that was really
   retrieved in that run (search hit or read page) or comes from the evidence store. Code enforces this in
   `agent.grounding_problems`; the model is never trusted on it.
2. **Deterministic verdict.** Only `clinicguard/scoring.py` turns findings into points and a light. The
   model reports evidence, it never picks the colour.
3. **Missing evidence is not wrongdoing.** Not found = `not_found`, neutral wording, no accusations.
4. **The cache never launders.** Only findings whose citations were all retrieved are stored
   (`agent._save`).
5. **Fair benchmark.** `bench/run_bench.py` always calls `agent.run(..., use_cache=False)`.
6. **No secrets in git.** Keys live in `.env`; new settings get a placeholder in `.env.example`.
7. **Offline tests.** `pytest -q` needs no network and no keys. Tests use fakes and a temp database.
8. **Claim check.** A new `verified` or `concern` finding from the model keeps only links whose page states the
   claim, proven by a quote that code finds in the page. A clinic's own pages alone never verify
   `surgeon_credentials`, `clinic_license` or `accreditation`. A finding that could not be checked is marked
   "not double-checked" and is not cached. Registry and cached findings are not re-checked.

## Finding (the unit everything exchanges)

Defined by `submit_report` in `clinicguard/tools.py`.

| Field | Type | Notes |
|---|---|---|
| `check` | enum | `surgeon_credentials`, `clinic_license`, `accreditation`, `malpractice_news`, `reviews`, `pricing`, `other` |
| `status` | enum | `verified`, `not_found`, `concern` |
| `severity` | enum, optional | `low`, `medium`, `high`; only with `concern` |
| `detail` | string | Neutral, one or two sentences |
| `source_urls` | string[] | Required for `verified` and `concern` |

A report is `{clinic_name, surgeon_name?, procedure, summary, findings[], questions_to_ask[]?}`.

## Agent: `clinicguard/agent.py`

```python
run(target, procedure, provider_name="nebius", on_event=None, client=None, tavily=None,
    use_cache=True, store=None, location="", surgeon="") -> RunResult
```

`location` ("Istanbul, Turkey") is passed to the model and scopes the Turkish registry: the registry is
consulted only when `location` is empty or names Turkey/Türkiye, with its first part as `city`. The cache
key stays the clinic name.

`surgeon` is the separate surgeon field from the search form ("Dr." is added when no title is given). Either
`target` (clinic) or `surgeon` may be empty. The licence lookup uses the clinic only; the practice lookup uses the
surgeon; the cache key is clinic and surgeon joined.

`RunResult`: `provider, model, report, risk, events, prompt_tokens, completion_tokens, cost_usd,
latency_s, steps, grounded_ratio, cached_checks, error`. `risk` is `scoring.score(report)`:
`{points, light, reasons}`.

## Score and Google rating

`scoring.score(report) -> {points, light, reasons, credentials}`. `credentials` starts at 100 and loses the fixed
penalties. With `report["google"] = {rating, count, url}` and `count >= 50`, `points` is the harmonic mean of
`credentials` and the rating (1 star = 0, 5 stars = 100), never above `credentials`. Green needs 75 or more **and**
`surgeon_credentials` and `clinic_license` both `verified`.

`google_reviews.lookup(clinic, location) -> {rating, count, url} | None` (Places API (New), key
`GOOGLE_PLACES_API_KEY`). Only code sets `report["google"]`; it is fetched fresh and never stored.

## Claim check: `clinicguard/verify.py`

```python
check_findings(findings, clinic, surgeon, client, model, tavily) -> Checked
# Checked = findings (same order), unchecked: set[int], downgraded: set[int], prompt_tokens, completion_tokens
```

`agent.run` calls it after the grounding check and before `scoring.score`. One model call per finding, at most 3
links, 12,000 characters per page. When a finding is downgraded to `not_found`, the report summary is replaced
with a neutral note.

## Evidence store: `clinicguard/store.py` (layer B)

```python
Store(path)
  .fresh_findings(target, procedure, now=None) -> list[Finding + retrieved_at]
  .save(target, procedure, report, risk, findings, provider="", model="", now=None)
  .latest_report(target, procedure=None) -> dict | None   # same procedure preferred
entity_key(name) -> str   # 'Acıbadem  Maslak' == 'acibadem maslak'
```

- One batch of findings per `(entity_key, check, scope)`; `save` replaces it.
- `scope` is the normalised procedure for `pricing`, empty otherwise.
- TTL in days: `clinic_license` 30, `accreditation` 90, `surgeon_credentials` 90, `malpractice_news` 7,
  `reviews` 14, `pricing` 30, `other` 30. A check whose batch holds only `not_found` expires after
  min(TTL, 3) days, so misses are retried soon.
- Database: `data/clinicguard.db` (git-ignored), override with `CLINICGUARD_DB`.

## Registries: `clinicguard/registries.py` (layer A, T3)

```python
refresh() -> dict[str, int]          # "source/category" -> rows stored
lookup(name, city=None) -> list[RegistryEntry]   # best first, score >= 0.85, at most 5
```

`RegistryEntry = {source, external_id, category, name, city, facility_type, address, phone, url, fetched_at,
valid_until, score}`.
- `source`: only `moh_health_tourism` today; `category` is `hospital`, `medical_center`, `private_practice`
  or `other`. `valid_until` is always `None` (the ministry lists carry no dates). `url` is the stable ministry
  page for that category, suitable as a citation.
- JCI is not ingested (403 to automated access); `isaps` and `tprecd` are not checked yet.
- Matching ignores generic words (Özel, Hastanesi, Hospital, Klinik, Dr., ...), Turkish letters and the
  entry's own city. `score` 1.0 = same distinctive words; 0.85-0.99 = partial overlap or typo.
- **Rule for callers (T5), agreed 2026-12-02:** only when exactly one hit scores 1.0 (after the optional
  `city` filter) may it become a `verified` `clinic_license` finding citing its `url`. Lower-scored hits next
  to it do not matter. A brand-only query ("Acıbadem") scores 1.0 on every branch, so it is ambiguous. A 0.85-0.99 hit is a
  "possible match" note, never `verified`. Several hits, including several rows with the same name, are
  ambiguous: ask for the branch or city. No hit is `not_found`, never a concern by itself.
- Database: `data/registries.db`, override with `CLINICGUARD_REGISTRY_DB`.

## Advisor: planned, T4

Chat agent over the store. Tools: `get_clinic`, `get_surgeon`, `explain_score`, `compare`, `recommend`,
`investigate`. Recommendations only rank clinics whose core checks (`clinic_license`,
`surgeon_credentials`) are fresh, and always show the ranking criteria.

## Web UI hooks (frontend phase, 2026-12-02)

`app.py` (Berat) calls these only if they exist, so either side can land first:
- `advisor.suggest_questions(report, risk) -> list[str]` (Efe): up to 3 short follow-ups shown as chips.
- `export.report_html(report, risk, location="") -> str` (Efe): self-contained printable HTML, no JS.
- Agent events containing "registry" light the *Government registry* chip.
- `samples.load_samples()` (Berat) reads `clinicguard/sample_reports/*.json`. A sample is a **recorded real
  run** (`query`, `report`, `risk`, `metrics`, `recorded`); never hand-written findings or URLs.
