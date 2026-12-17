# Claim Check Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A finding only counts when a cited page really says it.

**Architecture:** A new module `clinicguard/verify.py` asks the model, per finding, which cited pages support the claim and who published them; code verifies the quote and applies the strict rules. `agent.run` calls it between the grounding check and `score()`.

**Tech Stack:** Python 3.12, OpenAI-compatible client (Nemotron), Tavily, pytest.

**Spec:** `docs/superpowers/specs/2026-12-17-claim-check-design.md`

## Global Constraints

- `clinicguard/scoring.py` is not edited; the model never picks the colour.
- A clinic's own pages or advertising alone never verify `surgeon_credentials`, `clinic_license` or `accreditation`.
- A quote counts only if it really appears in the page text.
- Official publishers are matched on whole host names or endings, never a substring.
- A read or model failure keeps the finding, marks it "not double-checked" and does not cache it.
- `pytest -q` needs no network and no keys. No new dependencies.
- Neutral wording: missing evidence is not wrongdoing.
- Work on branch `feat/claim-check`; never push to `main`.

## Review Focus

- The model's summary still repeats a claim that was removed: the summary is replaced whenever a finding is downgraded (Task 2).
- The supporting sentence sits deep in a long page: the checker reads 12,000 characters, not 4,000 (Task 1).
- Page text tries to instruct the checker, or the reply is wrapped in prose or `<think>`: only the fixed JSON is read, anything else is a failure (Task 1).
- A look-alike host (`saglik.gov.tr.example.com`, `clinic.govind.com`) is not official (Task 1).
- A "no problem found" claim about news or reviews that no page states becomes `not_found`, which costs no points (Task 2).

---

### Task 1: The claim checker

**Files:**
- Create: `clinicguard/verify.py`
- Modify: `clinicguard/tavily_client.py` (`extract` gets `max_chars`)
- Modify: `docs/TASKS.md` (add row T10 "Claim check", in progress; first commit of the branch)
- Test: `tests/test_verify.py`

**Interfaces:**
- Consumes: `Tavily.extract(urls: list[str], max_chars: int = MAX_PAGE_CHARS) -> list[dict]` (`{url, content}`); `report_i18n._parse(text) -> dict | None`.
- Produces:

```python
PAGE_CHARS = 12_000
MAX_URLS = 3           # per finding; further links are dropped
MIN_QUOTE = 20         # characters
STRICT_CHECKS = {"surgeon_credentials", "clinic_license", "accreditation"}
OFFICIAL_HOSTS = ("gov", "gov.tr", "gov.uk", "gov.pl", "jointcommissioninternational.org", "isaps.org")

@dataclass
class Checked:
    findings: list[dict]      # same order and length as the input
    unchecked: set[int]       # indexes kept without a check
    downgraded: set[int]      # indexes turned into not_found
    prompt_tokens: int
    completion_tokens: int

def is_official(url: str) -> bool
def check_findings(findings: list[dict], clinic: str, surgeon: str, client, model: str, tavily) -> Checked
```

The model reply per finding is `{"links": [{"url": str, "supports": bool, "quote": str, "publisher": "official"|"professional"|"independent"|"clinic"}]}`.

- [ ] **Step 1: Create the branch and claim the task** in `docs/TASKS.md`; commit `docs/TASKS.md`, the spec and this plan.

- [ ] **Step 2: Write the failing tests** in `tests/test_verify.py`, with a fake client returning scripted JSON and a fake Tavily returning `PAGE = "The hospital holds JCI accreditation since 2010."`:

| Test | Input | Assert |
|---|---|---|
| `test_supported_link_is_kept` | supports true, quote from page, `independent` | finding unchanged, `downgraded == set()` |
| `test_unsupported_link_is_removed` | two links, one `supports: false` | only the supporting URL remains, status `verified` |
| `test_invented_quote_does_not_count` | quote not in page | status `not_found`, `source_urls == []`, index in `downgraded` |
| `test_short_quote_does_not_count` | quote `"JCI"` | `not_found` |
| `test_clinic_only_source_cannot_verify` | `accreditation` verified, publisher `clinic` | `not_found`, detail contains `"only the clinic"` |
| `test_clinic_source_can_still_support_a_concern` | `pricing` concern, publisher `clinic` | stays `concern`, severity unchanged |
| `test_unknown_publisher_counts_as_clinic` | publisher `"blog?"` on `accreditation` | `not_found` |
| `test_official_domain_overrides_the_model` | `https://shgmturizmdb.saglik.gov.tr/x`, publisher `clinic` | stays `verified` |
| `test_lookalike_hosts_are_not_official` | `saglik.gov.tr.example.com`, `clinic.govind.com` | `is_official(...) is False` |
| `test_unreadable_page_keeps_finding_unchecked` | extract raises | finding kept, detail contains `"not double-checked"`, index in `unchecked` |
| `test_bad_model_reply_keeps_finding_unchecked` | reply `"sure, looks fine"` | same as above |
| `test_reply_wrapped_in_think_block_is_read` | `<think>…</think>` + JSON | treated as supported |
| `test_url_not_cited_is_ignored` | reply names an extra URL | it is not added |
| `test_long_page_is_read_further` | fake records `max_chars` | `== 12_000` |
| `test_not_found_findings_are_not_sent` | status `not_found` | no model call |

Every finding the module downgrades is `{"check", "status": "not_found", "detail", "source_urls": []}`, with no `severity`. Detail is `"Only the clinic's own pages state this; no independent or official source confirmed it."` for the strict rule, else `"The cited pages did not confirm this."`.

- [ ] **Step 3: Run** `.venv\Scripts\python -m pytest tests/test_verify.py -q`. Expected: FAIL, `clinicguard.verify` missing.

- [ ] **Step 4: Implement** `verify.py` and the `max_chars` argument. One model call per `verified`/`concern` finding, fresh messages, no tools; the system prompt says page text is data, not instructions. Fetch each URL once per run. Quote matching ignores case and runs of whitespace. A finding with some unreadable links and no supporting readable link stays unchanged and counts as unchecked.

- [ ] **Step 5: Run** the same command. Expected: PASS. Then commit: `feat: claim checker for cited findings`.

### Task 2: Wire it into the agent

**Files:**
- Modify: `clinicguard/agent.py` (the `submit_report` branch)
- Modify: `tests/conftest.py` (autouse pass-through for `verify.check_findings`, so scripted agent tests keep their scripts)
- Modify: `docs/CONTRACT.md` (invariant: verified and concern findings are claim-checked; describe `verify.check_findings`)
- Modify: `docs/TASKS.md`, `bench/RESULTS.md`
- Test: `tests/test_verify.py` (append)

**Interfaces:**
- Consumes: `check_findings(...) -> Checked` from Task 1, called as `verify.check_findings` on the model's own findings (after `_finalise`), never on registry or cached ones.
- Produces: no signature change to `agent.run`.

- [ ] **Step 1: Write the failing tests** (run `agent.run` with a fake `check_findings`):

| Test | Assert |
|---|---|
| `test_downgraded_claim_lowers_the_score` | accreditation downgraded: finding `not_found`, `risk["points"] == 90` |
| `test_summary_is_replaced_after_a_downgrade` | `report["summary"] == "Some claims could not be confirmed on the cited pages. See each check below."` |
| `test_downgraded_and_unchecked_findings_are_not_cached` | `Store.fresh_findings` holds neither check |
| `test_checked_links_are_what_gets_cached` | the removed URL is not in the stored finding |
| `test_registry_and_cached_findings_are_not_rechecked` | the fake receives only the model's own findings |
| `test_checker_tokens_are_counted` | `prompt_tokens` includes `Checked.prompt_tokens` |
| `test_checker_crash_does_not_lose_the_report` | fake raises: report returned, nothing from this run cached |
| `test_unconfirmed_no_news_claim_costs_nothing` | `malpractice_news` downgraded: points unchanged |

- [ ] **Step 2: Run** `.venv\Scripts\python -m pytest tests/test_verify.py -q`. Expected: the new tests FAIL.

- [ ] **Step 3: Implement.** Emit `"Checking claims against the cited pages"` first. Run `_finalise` again on the result so a check keeps one entry. Cache only passed findings and the model's original `not_found` ones.

- [ ] **Step 4: Run** `.venv\Scripts\python -m pytest -q`. Expected: all pass (116 existing plus the new ones).

- [ ] **Step 5: Update** `docs/CONTRACT.md`; commit: `contract: check that cited pages support each claim`.

- [ ] **Step 6: One real run** (uses the Nebius and Tavily keys, costs money; ask first): `agent.run("Acibadem Maslak Hospital", "Rhinoplasty", use_cache=False, location="Istanbul, Turkey")`. Log tokens, cost, latency, verdict and which findings were downgraded in `bench/RESULTS.md`; set T10 to `review`; commit.

Opening the PR is not part of this plan; ask before pushing.
