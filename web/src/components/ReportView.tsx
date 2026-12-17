"use client";

import { useState } from "react";

import type { CheckResult, Finding } from "@/lib/api";
import { type Lang, type T, content, domain, isGov } from "@/lib/content";

import Monitor from "./Monitor";

const TONE = {
  green: { text: "text-ok", bg: "bg-ok-bg", bar: "bg-ok" },
  yellow: { text: "text-ask", bg: "bg-ask-bg", bar: "bg-ask" },
  red: { text: "text-bad", bg: "bg-bad-bg", bar: "bg-bad" },
} as const;

const STATUS_TONE: Record<string, string> = { verified: "text-ok", concern: "text-bad", not_found: "text-ink-3" };
const ORDER: Record<string, number> = { concern: 0, not_found: 1, verified: 2 };

/** G8: the agent's registry note that a surgeon's private practice is authorised (app.py is_practice_note). */
function isPracticeNote(f: Finding): boolean {
  return f.check === "other" && f.status === "verified" && (f.detail ?? "").toLowerCase().includes("private practice")
    && (f.source_urls ?? []).some(isGov);
}

function Sources({ urls }: { urls: string[] }) {
  if (!urls.length) return null;
  return (
    <div className="mt-3 flex flex-wrap gap-1.5">
      {urls.map((u) => (
        <a key={u} href={u} target="_blank" rel="noopener" className={`src ${isGov(u) ? "gov" : ""}`} title={u}>
          {isGov(u) && <span aria-hidden="true">🏛</span>}
          {domain(u)}
        </a>
      ))}
    </div>
  );
}

function StatusMark({ status }: { status: string }) {
  const icon = content.status[status]?.icon ?? "·";
  const cls = status === "verified" ? "bg-ok text-white shadow-[0_0_0_4px_#1a7f4b1f]"
    : status === "concern" ? "bg-bad text-white shadow-[0_0_0_4px_#b423181f]"
    : "border border-line bg-surface text-ink-3 shadow-[0_0_0_4px_#0000000a]";
  return (
    <span aria-hidden="true" className={`grid h-8 w-8 flex-none place-items-center rounded-full text-[0.9rem] font-bold ${cls}`}>
      {icon}
    </span>
  );
}

export default function ReportView({ t, lang, result, onNew }: { t: T; lang: Lang; result: CheckResult; onNew: () => void }) {
  const { report, risk, why, query } = result;
  const [ticked, setTicked] = useState<boolean[]>(() => content.checklist.map(() => false));
  const findings = [...report.findings].sort((a, b) => (ORDER[a.status] ?? 3) - (ORDER[b.status] ?? 3));
  const allUrls = [...new Set(report.findings.flatMap((f) => f.source_urls ?? []))];
  const light = content.lights[risk.light];
  const tone = TONE[risk.light];
  const name = report.clinic_name || query.name;
  const checkLabel = (f: { check: string; detail?: string; status: string; source_urls?: string[] }) =>
    isPracticeNote(f as Finding) ? t("Practice authorisation") : t(content.checkLabels[f.check] ?? f.check);
  const statusLabel = (s: string, sev?: string) => {
    const label = content.status[s] ? t(content.status[s].label) : t(s);
    return s === "concern" && sev ? `${label} (${t(sev)})` : label;
  };

  const tags = [
    t("{n} verified", { n: report.findings.filter((f) => f.status === "verified").length }),
    t("{n} sources read", { n: allUrls.length }),
    ...(allUrls.some(isGov) ? [t("🏛 government registry")] : []),
    ...(report.findings.some(isPracticeNote) ? [t("🏛 practice authorised")] : []),
    ...(result.cached_checks.length ? [t("{n} reused", { n: result.cached_checks.length })] : []),
  ];

  return (
    <article className="reveal" aria-labelledby="verdict-title">
      <div className="mb-5 flex flex-wrap items-center gap-3 no-print">
        <button className="btn btn-quiet" onClick={onNew}>{t("← New check")}</button>
        {!result.unmatched && (
          <span className="flex flex-wrap gap-2 sm:order-last sm:ml-auto">
            <button className="chip" onClick={() => window.print()}>🖨 {t("Print or save as PDF")}</button>
            <button className="chip" onClick={() => downloadMarkdown(result, t)}>{t("⬇ Report (Markdown)")}</button>
          </span>
        )}
        {result.sample && (
          <p className="t-small text-ink-2">
            {t("Sample report recorded {date} with {model}. Run your own check above for fresh results.",
               { date: result.sample, model: result.model })}
          </p>
        )}
      </div>

      {result.unmatched ? (
        <section className="rounded-xl border border-line bg-surface p-6">
          <h2 id="verdict-title" className="t-h2">🔍 {t("No match found")}</h2>
          <p className="mt-2 measure text-ink-2"
             dangerouslySetInnerHTML={{ __html: t("We could not find {name} in the government registries or in public sources. Check the spelling of the clinic and the surgeon, and add the city.",
               { name: `<b>${escapeHtml(name)}</b>` }) }} />
          <details className="mt-4 t-small text-ink-2">
            <summary className="cursor-pointer">{t("What was searched")}</summary>
            <pre className="mt-2 whitespace-pre-wrap">{result.events.join("\n") || "(no events)"}</pre>
          </details>
        </section>
      ) : (
        <>
          {report.google && (
            <p className="mb-3 t-small text-ink-2">
              <a className="underline" href={report.google.url} target="_blank" rel="noopener noreferrer">
                {t("{r} stars from {n} reviews on Google Maps", { r: report.google.rating, n: report.google.count })}
              </a>
              {report.google.count < 50 && <> · {t("too few reviews to count")}</>}
            </p>
          )}

          <section aria-labelledby="verdict-title">
            <Monitor
              tone={risk.light}
              caption={<>
                <h2 id="verdict-title" className="text-[1.5625rem] font-bold leading-tight text-white">{name}</h2>
                <p className="mt-0.5 t-small muted">{[query.location, t(query.procedure)].filter(Boolean).join(", ")}</p>
              </>}
              big={
                <p aria-label={`${risk.points} / 100`}>
                  <span className="text-[4.25rem] font-bold tracking-tight">{risk.points}</span>
                  <span className="ml-1 text-xl muted">/ 100</span>
                </p>
              }
              readouts={[
                { label: t("Verdict"), value: t(light.title) },
                { label: t("Verified"), value: report.findings.filter((f) => f.status === "verified").length },
                { label: t("Cited & read"), value: allUrls.length },
                ...(allUrls.some(isGov) ? [{ label: t("Government registry"), value: "✓" }] : []),
              ]}
            />
            <div className={`mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl px-4 py-3 ${tone.bg}`}>
              <p className={`font-semibold ${tone.text}`}>{t(light.text)}</p>
              <ul className="flex flex-wrap gap-1.5" aria-label="Summary">
                {tags.map((x) => <li key={x} className="rounded-full bg-surface/70 px-2.5 py-0.5 t-small">{x}</li>)}
              </ul>
            </div>
          </section>

          {report.summary && (
            <div className="note mt-6">
              <p className="note-text">{report.summary}</p>
              {lang !== "en" && (
                <p className="mt-3 t-small text-ink-3">
                  {result.translated
                    ? t("Translated automatically from the English report. Names and sources are unchanged.")
                    : t("Report text comes from the sources and is shown in English.")}
                </p>
              )}
            </div>
          )}

          <div className="mt-12 grid gap-10 lg:grid-cols-[1fr_21rem]">
            <section aria-labelledby="checks-title">
              <h3 id="checks-title" className="sec-title">{t("Checks")}</h3>
              <ul className="mt-5 space-y-3">
                {findings.map((f, i) => (
                  <li key={i} className={`finding st-${f.status}`}>
                    <StatusMark status={f.status} />
                    <div className="min-w-0 flex-1">
                      <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
                        <span className="text-[1.0625rem] font-semibold">{checkLabel(f)}</span>
                        <span className={`pill ${STATUS_TONE[f.status] ?? "text-ink-3"}`}>{statusLabel(f.status, f.severity)}</span>
                      </p>
                      {f.detail && <p className="mt-1.5 measure text-ink-2">{f.detail}</p>}
                      <Sources urls={f.source_urls ?? []} />
                    </div>
                  </li>
                ))}
              </ul>
            </section>

            <aside aria-labelledby="why-title" className="lg:sticky lg:top-24 lg:self-start">
              <div className={`ledger-card tone-${risk.light}`}>
                <h3 id="why-title" className="text-[1.125rem] font-semibold text-white">{t("Why this score")}</h3>
                <p className="mt-1.5 t-small muted">
                  {t("Credentials start at 100 and lose points for missing evidence and problems. With 50 or more Google reviews, a weak rating pulls the score down; a good one never raises it. Green needs 75 or more with licence and surgeon confirmed; below 45 or any high concern is red. The model reports evidence; this fixed rule, not the model, sets the colour.")}
                </p>
                <div className="ledger mt-4">
                  <div className="ledger-row"><span className="ledger-num">100</span><span /></div>
                  {why.deductions.map((d, i) => (
                    <div key={i} className="ledger-row">
                      <span className="ledger-num ledger-minus">−{d.penalty}</span>
                      <span className="t-small">
                        <b className="font-semibold text-white">{t(content.checkLabels[d.check] ?? d.check)}</b>
                        <span className="muted"> · {statusLabel(d.status, d.severity)}</span>
                      </span>
                    </div>
                  ))}
                  <div className="ledger-row ledger-total">
                    <span className="ledger-num ledger-sum">{why.points}</span>
                    <span className="ledger-sum self-center font-semibold">{t(light.title)}</span>
                  </div>
                  {!why.deductions.length && (
                    <p className="mt-3 t-small muted">{t("No points deducted: every core check was verified and no concern was found.")}</p>
                  )}
                </div>
              </div>
            </aside>
          </div>

          <div className="mt-14 grid gap-10 lg:grid-cols-2">
            <section aria-labelledby="ask-title">
              <h3 id="ask-title" className="sec-title">{t("Questions for the clinic")}</h3>
              <ol className="mt-5 space-y-3">
                {(report.questions_to_ask?.length ? report.questions_to_ask
                  : [t("Which surgeon will operate, and what is their specialist registration number?")])
                  .map((q, i) => (
                    <li key={q} className="question">
                      <span className="question-n" aria-hidden="true">{i + 1}</span>
                      <span>{q}</span>
                    </li>
                  ))}
              </ol>
            </section>
            <section aria-labelledby="book-title">
              <div className="flex items-baseline justify-between gap-3">
                <h3 id="book-title" className="sec-title">{t("Before you book")}</h3>
                <span className="digits t-small font-semibold text-scrub">{ticked.filter(Boolean).length}/{ticked.length}</span>
              </div>
              <p className="mt-1 t-small text-ink-3">{t("General checklist for any procedure abroad. Not medical advice.")}</p>
              <div className="progress mt-3" aria-hidden="true">
                <span style={{ width: `${(100 * ticked.filter(Boolean).length) / ticked.length}%` }} />
              </div>
              <ul className="mt-4 space-y-2">
                {content.checklist.map((item, i) => (
                  <li key={item}>
                    <label className={`todo ${ticked[i] ? "is-done" : ""}`}>
                      <input type="checkbox" className="sr-only" checked={ticked[i]}
                             onChange={() => setTicked(ticked.map((v, j) => (j === i ? !v : v)))} />
                      <span className="todo-box" aria-hidden="true">
                        <svg viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="2.2"><path d="m2.5 6.2 2.2 2.2 4.8-4.9" strokeLinecap="round" strokeLinejoin="round" /></svg>
                      </span>
                      <span className="todo-text">{t(item)}</span>
                    </label>
                  </li>
                ))}
              </ul>
            </section>
          </div>

          <section aria-labelledby="src-title" className="mt-14">
            <h3 id="src-title" className="sec-title">{t("Sources ({n})", { n: allUrls.length })}</h3>
            <ul className="mt-5 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {allUrls.map((u) => (
                <li key={u} className="min-w-0">
                  <a href={u} target="_blank" rel="noopener" className={`source ${isGov(u) ? "gov" : ""}`} title={u}>
                    <span className="source-mark" aria-hidden="true">{isGov(u) ? "🏛" : domain(u).replace(/^www\./, "").charAt(0).toUpperCase()}</span>
                    <span className="min-w-0">
                      <span className="block truncate font-semibold text-ink">{domain(u)}</span>
                      <span className="block truncate t-small text-ink-3">{pathOf(u) || "/"}</span>
                    </span>
                  </a>
                </li>
              ))}
            </ul>
          </section>

          {!result.sample && (
            <p className="mt-10 t-small text-ink-3 no-print">
              {t("🔗 Share this check: the link in your address bar opens it with the same clinic and procedure; while the evidence is fresh it loads instantly and free.")}
            </p>
          )}
        </>
      )}
    </article>
  );
}

/** The report as a Markdown file, built in the browser from the same data the page shows. */
function downloadMarkdown(result: CheckResult, t: T) {
  const { report, risk, query } = result;
  const name = report.clinic_name || query.name;
  const lines = [
    `# ClinicGuard: ${name}`,
    "",
    `${[query.location, t(query.procedure)].filter(Boolean).join(", ")}`,
    "",
    `**${t(content.lights[risk.light].title)}: ${risk.points} / 100**`,
    "",
    report.summary ?? "",
    "",
    `## ${t("Checks")}`,
    ...report.findings.flatMap((f) => [
      `- **${t(content.checkLabels[f.check] ?? f.check)}** (${content.status[f.status] ? t(content.status[f.status].label) : f.status}${f.severity ? `, ${t(f.severity)}` : ""}): ${f.detail ?? ""}`,
      ...(f.source_urls ?? []).map((u) => `  - ${u}`),
    ]),
    "",
    `## ${t("Questions for the clinic")}`,
    ...(report.questions_to_ask ?? []).map((q, i) => `${i + 1}. ${q}`),
    "",
    `_${t("Summarises public sources. Not medical advice.")}_`,
    "",
  ];
  const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `clinicguard-${name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")}.md`;
  a.click();
  URL.revokeObjectURL(a.href);
}

function pathOf(url: string): string {
  try {
    const p = new URL(url).pathname;
    return p === "/" ? "" : p;
  } catch {
    return "";
  }
}

function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
}
