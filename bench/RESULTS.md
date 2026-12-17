# Results log

## Model pricing (USD per 1M tokens)

| Model | Input | Output | Sources (checked 2026-12-02) |
|---|---|---|---|
| gpt-5.5 (baseline, OpenAI) | 5.00 | 30.00 | [Yahoo Finance launch article](https://au.finance.yahoo.com/news/openai-releases-gpt-5-5-184611937.html), [saaspricehub](https://saaspricehub.io/ai-models/openai/gpt-5-5) |
| nvidia/nemotron-3-super-120b-a12b (Nebius Token Factory) | 0.30 | 0.90 | [LiteLLM](https://models.litellm.ai/models/nemotron-3-super-120b-a12b) (cites Token Factory's public model info), [Artificial Analysis](https://artificialanalysis.ai/models/nvidia-nemotron-3-super-120b-a12b/providers) |

Not read from the official pricing pages directly; confirm in the Nebius dashboard. One outlier source listed
gpt-5.5 at $1.50 / $6.00 and was ignored.

## Run 1: gpt-5.5 baseline, 2026-12-02

- Input: `Acibadem Maslak Hospital, Istanbul`, procedure `Rhinoplasty`
- Result: report accepted, **yellow, 65/100**
- 12 model steps, 30 web searches, 4 page reads (EN + TR queries; Ministry of Health DB, JCI, ISAPS, TPRECD, Şikayetvar)
- Latency **140 s**, tokens **434,811 in + 4,885 out**, grounded citations **100%**
- Cost at the prices above: **$2.32** (same token count on Nemotron would be **$0.135**, ~17× cheaper; measured Nemotron cost is in Run 2)

| Check | Status | Note |
|---|---|---|
| surgeon_credentials | not_found | No surgeon named in the input, so no individual surgeon could be verified |
| clinic_license | verified | Health tourism authorisation certificate PDF found on the hospital site |
| accreditation | verified | JCI accreditation stated on official EN/TR pages |
| malpractice_news | not_found | No reliable news of rhinoplasty deaths, regulator action or lawsuits |
| reviews | concern (low) | 23 complaints in the Acibadem plastic surgery category on Şikayetvar |
| pricing | verified | Third-party listing from €3,600, not far below the Turkish market |
| other | verified | 231 rooms, 20 operating rooms, 51 ICU beds |

Takeaways:
- The agent plans its own checks and found a primary source (the authorisation PDF) on its own.
- Token use was too high because tool results are re-sent every step. After this run, search snippets were
  capped at 600 chars and pages at 4,000 chars (commit 86bcf54); the effect is not measured yet.
- The verdict is sensible: missing surgeon name drives the yellow. The UI should encourage entering a surgeon.

## T1 cache check: gpt-5.5, 2026-12-02 13:10

Same clinic run twice with `use_cache=True` on `feat/evidence-store` (empty store before run A).
Input: `Acibadem Maslak Hospital`, `Rhinoplasty`.

| Run | Model steps | Searches / reads | Latency | Tokens (in + out) | Cost | Verdict |
|---|---|---|---|---|---|---|
| A (empty store) | 14 | 31 / 4 | 173 s | 349,494 + 4,764 | $1.89 | yellow 65 |
| B (repeat) | 0 | 0 / 0 | 0.0 s | 0 + 0 | $0.00 | yellow 65 (all 6 checks from store) |

- Run B made no model call and no search, and returned the same score and reasons. T1 works on the real API.
- Compared with run 1 (before snippets were trimmed): tokens 435k → 349k (−20%), cost $2.32 → $1.89. Latency
  went up (140 s → 173 s) because this run took 14 steps, which is `MAX_STEPS`; one run each, so this is noise
  until T2 is measured.
- Same verdict as run 1. The model reported `reviews` twice (one low concern, one not_found).

## Run 2: Nemotron on Nebius, 2026-12-02

Model `nvidia/nemotron-3-super-120b-a12b` on Nebius Token Factory. Input: `Acibadem Maslak Hospital`,
`Rhinoplasty`. `use_cache=False`, `MAX_STEPS` 14, Tavily without a key. Raw JSON in `bench/runs/`.

Smoke test (`bench/smoke_nebius.py`):
- Chat: 0.7 s, 23 in + 32 out tokens
- Tool call: 0.7 s, 431 in + 77 out tokens, correct `submit_check` arguments
- Total cost **$0.000234**

| Run | Model steps | Searches / reads | Latency | Tokens (in + out) | Cost | Verdict | Grounded citations |
|---|---|---|---|---|---|---|---|
| 1 (14:27, before fix) | 12 | 10 / 1 + registry | 44.2 s | 90,558 + 3,013 | $0.0299 | green 100 | 100% |
| 2 (14:45, after fix) | 6 | 4 / 1 + registry | 16.9 s | 25,977 + 1,666 | $0.0093 | green 75 | 100% |
| gpt-5.5 baseline (T1 run A) | 14 | 31 / 4 | 173 s | 349,494 + 4,764 | $1.89 | yellow 65 | 100% |

Files: `2026-12-02-1427-nemotron-acibadem-maslak.json` (run 1),
`2026-12-02-1445-nemotron-acibadem-maslak-after-fix.json` (run 2).

- Run 1 named a surgeon, "Dr. Okan Acıcıbe", although the input named none. It also took reviews only from
  aggregator sites. So green 100 was too generous.
- PR #18 fixed this. Code now sets `surgeon_credentials` to `not_found` when no surgeon is named, and the
  prompt requires a search on complaint platforms.
- Run 2 reported `surgeon_credentials` as not_found and scored green 75.
- Run 2 against the baseline: about 200x cheaper ($0.0093 vs $1.89), about 10x faster (16.9 s vs 173 s),
  about 13x fewer tokens (27.6k vs 354k).

Caveats:
- One clinic and one run per model. Treat the ratios as a first signal, not a result.
- The verdict differs: green 75 vs yellow 65. Nemotron found fewer complaints than gpt-5.5.
- Nemotron runs used Tavily without a key; the baseline used a key. Search results may differ.
- Nemotron prices come from public listings, not yet confirmed on the Token Factory dashboard.

## Run 3: Nemotron after the status fix (G5), 2026-12-02 15:31

Same inputs and settings as Run 2 (Acibadem Maslak Hospital, Rhinoplasty, `use_cache=False`, Tavily keyless).
Run file: `bench/runs/2026-12-02-1531-nemotron-acibadem-maslak-g5.json`.

| Model | Steps | Searches / reads | Latency | Tokens (in + out) | Cost | Cited & read | Verdict |
|---|---|---|---|---|---|---|---|
| GPT-5.5 (Run 1) | 14 | 31 / 4 | 173 s | 349,494 + 4,764 | $1.89 | 100% | yellow 65 |
| Nemotron 3 Super (this run) | 6 | 5 / 0 + registry | 20.8 s | 25,457 + 2,871 | $0.0102 | 100% | **yellow 65** |

- Same verdict and the same two reasons as the baseline: reviews low concern (Şikayetvar complaints), surgeon
  not found (none named).
- Why Run 2 was green 75: Nemotron found the complaints but labelled the check `verified`. Fix: the prompt and the
  tool schema now define the statuses ("verified = no problem found; complaints = concern"), and a code guard
  turns a `verified` reviews finding that cites a complaint platform and describes complaints into a low concern.
  In this run the model chose `concern` itself; the guard is a backstop.
- Still one clinic and one run; price is the public listing ($0.30 / $0.90 per 1M), not confirmed on the dashboard.

## Run 4: claim check and balanced score, 2026-12-17 (uncommitted branch `feat/claim-check`)

Acibadem Maslak Hospital, Rhinoplasty, location `Istanbul, Turkey`, `use_cache=False`, Nemotron on Token Factory,
Tavily with key. No local registry database and no Google key, so neither took part. Run file:
`bench/runs/2026-12-17-claim-check-acibadem-maslak.json`.

| Steps | Latency | Tokens (in + out), of which claim check | Cost at $0.30 / $0.90 | Verdict |
|---|---|---|---|---|
| 9 | 48.7 s | 75,708 + 6,493, of which 19,340 + 3,264 | about $0.029 | yellow 50 |

- Deductions: medium malpractice concern (25), no surgeon named (25).
- Claim check: nothing downgraded; malpractice_news and reviews ended "not double-checked".
- Licence and accreditation were accepted from third-party listing sites (theratravel.co.uk, experts-medical.com),
  which appear to be booking or comparison sites. The strict rule only excludes hosts carrying the clinic's name.
- The reported cost was $0.00, so the local price settings read as zero.
- One run; the registry and search results differ from earlier runs, so it is not comparable with Run 3.
