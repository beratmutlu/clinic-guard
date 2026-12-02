# Submission: ClinicGuard

Final answers for the submission form, one section per field, ready to paste.
Every number is measured on 2026-12-02 unless marked otherwise. Run files are in `bench/runs/`, the log is in `bench/RESULTS.md`.

## 1. Live product link

LIVE_URL_PLACEHOLDER

## 2. What did you build, and what problem does it solve?

ClinicGuard is an independent safety check for people booking cosmetic surgery abroad.
The patient enters a clinic or surgeon name and gets a green, yellow or red report.
Every finding links to a page the agent actually read.

The problem: patients choose clinics through platforms that clinics pay for, or through chatbots that answer without sources.
Nobody checks the basics on the patient's side.

An AI agent researches six things on the live web: ministry authorisation, accreditation, surgeon credentials, malpractice news, review patterns and pricing.
The licence is checked first against the official Turkish Ministry of Health register of 4,603 facilities.
Code rejects any claim that cites an unread page.
Fixed rules, not the model, set the colour and explain every deducted point.
Evidence is cached with expiry dates, so a repeat check is free and instant.
The patient pays per report; clinics pay nothing.

## 3. Models and Token Factory use

- **Investigating agent:** NVIDIA Nemotron 3 Super (`nvidia/nemotron-3-super-120b-a12b`), served on Nebius Token Factory.
- We call it through Token Factory's OpenAI-compatible API, with native function calling.
- Nemotron plans which checks to run and calls Tavily search and page-reading tools.
- It decides when evidence is too thin and searches again, in English and Turkish.
- It writes findings through a strict `submit_report` function schema: check, status, severity, detail, source URLs.
- A function-calling smoke test on Token Factory passed before the benchmark runs.
- The advisor chat uses the selected provider's model and answers only from stored, cited evidence.
- **Baseline:** GPT-5.5 runs the identical agent, used only for comparison.
- **No model call where none is needed:** the ministry licence check is a local registry lookup, and cached checks reuse stored evidence.

## 4. Measurable model advantage

Same agent, same clinic (Acibadem Maslak Hospital, Rhinoplasty), cache off, one run each.

| Model | Steps | Tokens (in + out) | Latency | Cost / report | Verdict | Citations retrieved and read |
|---|---|---|---|---|---|---|
| GPT-5.5 (baseline) | 14 | 349,494 + 4,764 | 173 s | $1.89 | yellow 65 | 100% |
| Nemotron 3 Super on Token Factory | 6 | 25,457 + 2,871 | 20.8 s | $0.0102 | **yellow 65** | 100% |
| Repeat of a cached clinic (any model) | 0 | 0 | ~0 s | $0 | same verdict | 100% (stored) |

What this means:
- **Same verdict, same reasons**: yellow 65 for both (low review concern; surgeon not named).
- About **185x cheaper** per report: $0.0102 instead of $1.89.
- About **8x faster**: 20.8 s instead of 173 s.
- About **12x fewer tokens**, because Nemotron finished in 6 steps instead of 14.
- Model cost drops below one US cent per report, so a paid report is viable without clinic commissions.

Honest caveats:
- Tavily ran keyless on the Nemotron runs; the baseline used a Tavily key. Search results may differ.
- Prices used: GPT-5.5 $5 / $30 and Nemotron $0.30 / $0.90 per 1M tokens (input / output).
- Both prices come from public listings. The Nemotron price is not yet confirmed on the Token Factory dashboard.
- This is one clinic and one run per model. Accuracy across many clinics is not measured yet.

A quality issue we found and fixed:
- Nemotron's first run (44 s, 93.6k tokens, $0.030) returned green 100.
- It had picked a surgeon on its own, although the patient named none.
- We added a code guard: no surgeon named means surgeon credentials are `not_found`.
- We also added a search rule for complaint platforms. The run above is after this fix.

## 5. Responsible design

- **No commissions:** the patient pays, so a good verdict is not for sale.
- **The model reports evidence; code decides:** fixed scoring rules set the colour, and every deducted point is shown with its source.
- **Grounding enforced in code:** a claim citing a page the agent did not retrieve is sent back for repair, then dropped.
- **Missing evidence is not wrongdoing:** "no evidence found" is neutral wording. We never make accusations.
- **No guessing on people:** if no surgeon is named, the agent does not pick one. It tells the patient to ask.
- **Official sources first:** the licence comes from four Ministry of Health PDFs, without an LLM call.
- **Honest limits:** JCI blocks automated access (HTTP 403), so accreditation is a cited web check, not a registry lookup.
- **The cache never launders:** only findings whose citations were all retrieved are stored. Each check expires (news 7 days, accreditation 90).
- **Privacy:** the patient enters only a clinic or surgeon name. No health data is collected.
- **Not medical advice:** every report says so.
- **Open model:** Nemotron can be deployed in a region and setup the operator controls.

## 6. Pitch slides

SLIDES_URL_PLACEHOLDER

## 7. NVIDIA Nemotron bounty

Nemotron 3 Super is the investigator inside ClinicGuard, served on Nebius Token Factory.
Multi-step tool use is the product: the agent must find a page, read it and cite it.
A chatbot answer about a surgeon is a guess; this agent's citations are checked by code.

How we use Nemotron's strengths:
- **Agentic tool calling:** Nemotron chooses the checks, their order and their depth. Only the guardrails are hard-coded.
- **Strict function calling:** findings arrive through a typed schema, so the output is machine-checkable.
- **Bilingual research:** it searches in English and Turkish, including Turkish complaint platforms.
- **Efficient reasoning:** on our test clinic it finished in 6 steps, 4 searches and 1 page read.

Measured result (same clinic, cache off):
- $0.0102 per report versus $1.89 for GPT-5.5, about 185x cheaper, with the same verdict (yellow 65).
- 20.8 s versus 173 s, about 8x faster.
- 100% of citations retrieved and read, the same as the baseline.

What we learned: Nemotron's first run named a surgeon the patient never gave.
We fixed this with a code guard, not a prompt tweak, and re-ran the test.
Its second run still scored green 75: it found the complaints but labelled them `verified`.
We defined the statuses in the prompt and schema and added a code guard; the G5 run now matches GPT-5.5 (yellow 65).
One clinic and one run per model; a labelled multi-clinic test set is our next step.
Full details are in `NEMOTRON.md` and `bench/RESULTS.md`.

## Demo in 60 seconds

1. Open the live app. Enter `Acibadem Maslak Hospital`, `Istanbul`, `Turkey`, procedure `Rhinoplasty`.
2. Click *Run safety check*. The ministry licence is verified from the registry before the model starts.
3. Watch Nemotron search, read and cite. The report arrives in about 17 seconds for under one cent.
4. Open a check card and click its source. Open *Why this score* to see each deducted point.
5. Run the same check again. It returns instantly: 0 tokens, $0, same verdict.
6. Ask the advisor: "What should I ask about the surgeon?" It answers from the report, with sources.
