# ClinicGuard

Independent pre-booking safety check for cosmetic surgery abroad. Paste a clinic or surgeon; a Nemotron
agent (served by Nebius Token Factory) investigates with Tavily and returns a sourced green/yellow/red report.

## Setup
```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env   # then replace the placeholders
```

## Run
- UI: `.venv\Scripts\streamlit run app.py`
- Offline tests: `.venv\Scripts\python -m pytest -q`
- Benchmark (fill `bench/testset.csv` first): `.venv\Scripts\python -m bench.run_bench nebius baseline`

## Refreshing registries
Official lists are downloaded in bulk and looked up locally, without an LLM call (`clinicguard/registries.py`):
```
.venv\Scripts\python -m clinicguard.registries refresh          # weekly; about 4,600 facilities
.venv\Scripts\python -m clinicguard.registries lookup "Acibadem Maslak Hospital"
```
- Source: Ministry of Health health tourism authorisation lists (hospitals, medical centres, private practices,
  other facilities), four PDFs on shgmturizmdb.saglik.gov.tr. Private practices carry the doctor's name.
- JCI is not downloaded: its site returns HTTP 403 to automated requests, so accreditation stays a web-search check.
- A list that fails to download or parses too short keeps its previous rows.

## Demo script (3 minutes)
Before: `python -m clinicguard.registries refresh` once, and an empty or fresh `data/clinicguard.db`.

1. **First check.** Enter `Acibadem Maslak Hospital`, city `Istanbul`, country `Turkey`, procedure
   `Rhinoplasty`, then *Run safety check*. The step chips move from saved evidence to search, reading,
   citation checking and scoring. *Ministry licence* is already verified from the government registry before
   the model starts. Point at the cost and time: about $0.01 and 20 s on Nemotron (Token Factory),
   versus $1.89 and 173 s on gpt-5.5, same verdict.
2. **Read the report.** Show the colour card (yellow 65), the check cards with their sources and the
   *Why this score* tab: each deducted point and the rule behind it. The model reports evidence; fixed code
   sets the colour.
3. **Same clinic again.** Run the identical check. Every chip completes at once: **0 tokens, $0, about
   0 seconds**, same verdict, because each finding is reused until its TTL expires (3 to 90 days).
4. **Ask the advisor.** For example *"Why is this yellow and what should I ask about the surgeon?"* The answer
   uses only this report and clinics already checked, and it cites their sources. No new search.
5. **Download and compare.** Show *Download report (.md)*. Then check a second clinic and use *Compare two
   clinics*, which reads saved evidence only.
6. **Honesty points.** If a clinic is not in the registry, the result is *no evidence found*, not
   wrongdoing. JCI blocks automated access, so accreditation stays a web search with a cited page. This is
   not medical advice.

## Deploy (Streamlit Community Cloud)
1. share.streamlit.io → *Create app* → repo `KazimEfeKoc/clinicguard`, branch `main`, file `app.py`.
2. *Advanced settings → Secrets*: paste `.streamlit/secrets.toml.example` with real keys.
3. First visit downloads the Ministry registry in the background (about a minute); the app works meanwhile.
4. Public spend cap: `CLINICGUARD_DAILY_LIMIT` model-backed checks per day (default 50). Cached clinics and the
   sample report stay free. Operator settings (model, fresh check): add `?admin=1` to the URL.
5. Access gate: set `CLINICGUARD_PASSWORD` in Secrets. Then a new check and the advisor ask for this shared
   password; the sample report and clinics checked recently stay open to everyone. Five wrong tries pause
   sign-in for a minute. With a password set, `?admin=1` works only after signing in.
6. Run metrics (time, cost, tokens, verdict) are not shown to patients. Each check adds one line to
   `data/run_log.jsonl` (path: `CLINICGUARD_RUN_LOG`); download it from Operator settings. Streamlit Cloud
   wipes the disk on restart, so download it regularly. With `?admin=1` the report also shows the metrics.

## How it works
- `clinicguard/agent.py`: tool-calling loop; the model chooses the checks, code enforces that every cited URL was really retrieved
- `clinicguard/scoring.py`: deterministic risk score from the evidence
- `clinicguard/surgeons.py`: before a new check, lists same-name doctors at the clinic; with two or more the patient picks one
- `clinicguard/report_i18n.py`: translates a finished report into the UI language once and caches it
- `clinicguard/store.py`: evidence store; findings reused until their TTL expires
- `clinicguard/registries.py`: Ministry of Health registry, checked before the model
- `clinicguard/advisor.py`: score explanation, comparison, report export and the advisor chat
- `clinicguard/tavily_client.py`: Tavily search/extract (keyless fallback without a key)
- `bench/run_bench.py`: accuracy, grounding, cost and latency per model

Not medical advice. Reports state what public sources show and what could not be found.
