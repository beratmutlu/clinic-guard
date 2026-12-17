# Claim check: design

Status: approved on 2026-12-17, with the strict rule: a clinic's own pages alone never verify surgeon
credentials, licence or accreditation.

## Why
Today a finding counts if its link was returned by a search. Nothing checks that the page says what the
finding claims, or who published it. The score should rest on evidence that actually supports it.

## Approaches
1. **Check claims with an existing model (chosen).** No training data needed. Costs extra model and page-read
   calls, and the checker can be wrong.
2. **Source rules only.** Cheapest and fully predictable, but blind to page content.
3. **Train our own model.** Needs many hand-labelled clinics, which we do not have.

## How it works
New module `clinicguard/verify.py`, run in `agent.py` after the grounding check and before scoring.

1. It takes each `verified` or `concern` finding the investigator wrote. Registry findings are skipped: code
   produced them from the official list.
2. For each cited link it uses the page text already read, or reads the page through Tavily.
3. The model (same provider as the investigator, separate call with no chat history) answers per link:
   - does the page support this claim about this clinic or surgeon: yes / no
   - the exact sentence that supports it
   - publisher: official, professional body, independent, or the clinic itself / advertising
4. Code, not the model, applies the rules:
   - "yes" counts only if the quoted sentence really appears in the page text.
   - Unsupported links are removed. A finding with no links left becomes `not_found`.
   - For `surgeon_credentials`, `clinic_license` and `accreditation`, the clinic's own pages or advertising
     alone are not enough for `verified`. The finding becomes `not_found` and says that only the clinic
     states it.
   - Official publishers are recognised by a domain list in code, not by the model's answer. The list matches
     whole host names or endings, never a substring.

`scoring.py` and its point values do not change. The model still never picks the colour.

## Effect on colours
Stricter. A clinic whose surgeon, licence and accreditation rest only on its own website would drop to
40 points (red) although no problem was found. This follows from the current point values and was accepted.
The rejected alternative kept such findings `verified` with a "clinic's own claim" label.

## Failures and safety
- If a page cannot be read or the check call fails, the finding stays as it is, is marked "not
  double-checked", and is not cached.
- Page text is untrusted. The checker is told to treat it as data, gets no tools, and returns a fixed
  structure. A page could still mislead it.
- Findings cached before this change were never claim-checked and stay until they expire.

## Not in scope
Training a model, new point values, new registries, and UI redesign.

## Done when
- Offline tests with fake model and Tavily cover: unsupported link, invented quote, clinic-only source,
  official domain, look-alike domain, checker failure.
- `pytest -q` passes.
- One real run on the test clinic is logged in `bench/RESULTS.md` with tokens, cost, latency and verdict.
- `docs/CONTRACT.md` describes the new step.
