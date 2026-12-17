# Tasks

The shared board. Claim a task by putting your name in **Owner** and setting **Status** to `in progress`
in your branch's first commit. A file listed under **Touches** belongs to that task while it is open:
other tasks do not edit it until the task is merged. Interfaces are in [CONTRACT.md](CONTRACT.md).

Status: `todo` → `in progress` → `review` (PR open) → `done` (merged).

| ID | Task | Owner | Branch / PR | Depends on | Touches | Status |
|---|---|---|---|---|---|---|
| T1 | SQLite evidence store + TTL cache | Berat | PR #1 merged | | `store.py`, `agent.py`, `config.py`, `app.py`, `bench/run_bench.py`, `tests/test_offline.py` | done |
| T2 | Parallel sub-agents per check + cheap-model page summaries | Efe | `feat/parallel-checks` (WIP, paused: dropped from the sprint) | T1 | `agent.py`, `tools.py`, new `subagents.py` | todo |
| T3 | Registry bulk download (Ministry of Health; JCI blocked, see CONTRACT) | Berat | PR #2 merged | | new `registries.py`, new `tests/test_registries.py`, `README.md`, `requirements.txt` | done |
| T4 | Advisor: why-this-colour, compare, report export, advisor chat; UI redesign with city/country | Berat | `feat/advisor` (review: Efe) | T1 | new `advisor.py`, new `tests/test_advisor.py`, `app.py`, `store.py` (`recent_reports`), `.streamlit/` | review |
| T5 | Wire registry lookups into the agent (+ T2 points A, D) | Efe | PR #3 merged (post-merge review: Berat) | T1, T3 | `agent.py`, `tests/test_offline.py` (append) | done |
| T6 | Cold-start crawl of top clinics | | | T1, T2 | new `bench/seed.py` | todo |
| T7 | Put gpt-5.5 prices in `.env` (5.00 / 30.00, see `bench/RESULTS.md`) | Berat | | | `.env` (local only) | todo |
| T8 | Fill `bench/testset.csv` with labelled clinics | Berat | | | `bench/testset.csv` | todo |
| T9 | Nemotron run on Nebius (needs `NEBIUS_API_KEY`) | Efe | | T7, T8 | `bench/RESULTS.md`, `NEMOTRON.md` | todo |
| T10 | Claim check: cited pages must support each finding | Berat | `feat/claim-check`, [PR #34](https://github.com/KazimEfeKoc/clinicguard/pull/34) | | new `verify.py`, new `tests/test_verify.py`, `agent.py`, `tavily_client.py`, `tests/conftest.py`, `docs/CONTRACT.md`, `app.py`, `web/src/components/Progress.tsx`, `scoring.py`, new `google_reviews.py`, `advisor.py`, `i18n.py`, `locales/`, `web/src/` | done |

## Open questions

- Can the Ministry of Health authorisation list be downloaded, or must it be scraped? (T3)
- Do ISAPS and TPRECD allow automated access to their member directories? (T3)
- Which disclaimer does the recommend feature need? (T4)
- Stay on SQLite, or move to Postgres for a hosted Streamlit deploy?
- Cold start: Istanbul and Antalya with 50-100 clinics, or one city first? (T6)
