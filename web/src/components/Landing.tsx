"use client";

import type { Meta } from "@/lib/api";
import type { T } from "@/lib/content";

import { rhythm } from "./Monitor";
import Pathway from "./Pathway";
import TrustBand from "./TrustBand";

const DOT = { green: "bg-ok", yellow: "bg-ask", red: "bg-bad" } as const;

export default function Landing({ t, meta, onReopen }: { t: T; meta: Meta | null; onReopen: (target: string, procedure: string) => void }) {
  const reg = meta?.registry;
  const regStat = reg?.moh_facilities
    ? t("<b>{n}</b><span>licensed facilities from the Turkish Ministry of Health{updated}</span>", {
        n: reg.moh_facilities.toLocaleString("en"),
        updated: reg.updated ? t(", updated {date}", { date: reg.updated }) : "",
      })
    : t("<b>🏛</b><span>Government licence registries checked first where available</span>");
  const facts = [
    regStat,
    t("<b>100%</b><span>of cited sources must be pages the agent actually read; others are removed</span>"),
    t("<b>Fixed rules</b><span>set the colour, not the AI, so every score is explainable</span>"),
    t("<b>Independent</b><span>No clinic commissions, no paid placements</span>"),
  ];
  const recent = (meta?.recent ?? []).filter((r) => r.target.includes(", "));

  return (
    <div className="space-y-20">
      <TrustBand facts={facts} />

      <section id="how-it-works" className="scroll-mt-20">
        <h2 className="t-h2">{t("How it works")}</h2>
        <Pathway t={t} />
      </section>

      <section id="what-the-colours-mean" className="scroll-mt-20">
        <h2 className="t-h2">{t("What the colours mean")}</h2>
        <ul className="mt-8 space-y-4">
          {([
            ["green", "🟢 Low risk", "Licence and surgeon verified, no serious concerns found.", "75–100"],
            ["yellow", "🟡 Ask before booking", "Key evidence missing or minor concerns. Ask the clinic the suggested questions.", "45–74"],
            ["red", "🔴 Serious concerns", "A serious, sourced concern or too little evidence to trust. Review the sources.", "0–44"],
          ] as const).map(([k, b, s, range]) => (
            <li key={k} className={`vital tone-${k}`}>
              <div className="vital-strip">
                <svg viewBox="0 0 300 60" preserveAspectRatio="none" aria-hidden="true" className="block h-14 w-full">
                  <path d={rhythm(k, 300, 60)} pathLength={1} className="trace-base" />
                  <path d={rhythm(k, 300, 60)} pathLength={1} className="trace-comet" />
                </svg>
                <span className="vital-range digits">{range}</span>
              </div>
              <div className="p-5">
                <p className="t-h3">{t(b).replace(/^\S+\s/, "")}</p>
                <p className="mt-2 text-ink-2">{t(s)}</p>
              </div>
            </li>
          ))}
        </ul>
      </section>

      {recent.length > 0 && (
        <section>
          <h2 className="t-h2">{t("Recently checked")}</h2>
          <ul className="mt-6 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {recent.map((r) => (
              <li key={r.target + r.procedure}>
                <button className="recent"
                        onClick={() => onReopen(r.target, r.procedure)}>
                  <span className={`recent-dot ${DOT[r.light] ?? "bg-line"}`} aria-hidden="true" />
                  <span className="min-w-0 flex-1 truncate">{r.target}<span className="block t-small text-ink-3">{t(r.procedure)}</span></span>
                  <span className="digits text-[1.25rem] font-semibold text-ink">{r.points}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <details id="methodology" className="scroll-mt-20 rounded-xl border border-line bg-surface/70 px-5 py-4">
        <summary className="cursor-pointer t-h3">{t("Methodology")}</summary>
        <p className="mt-3 measure text-ink-2">
          {t("An AI agent plans the research and reads public sources; code rejects any citation it did not actually retrieve; a fixed scoring rule sets the colour. Findings are reused for 3 to 90 days depending on the check, then researched again. Accreditation bodies that block automated access (such as JCI) are checked through cited pages instead.")}
        </p>
      </details>
    </div>
  );
}
