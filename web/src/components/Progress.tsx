"use client";

import { type T, content } from "@/lib/content";

import Monitor from "./Monitor";

export type StepState = { done: string[]; active: string; searches: number; reads: number; cached: string; registry: boolean };

export const startSteps = (): StepState =>
  ({ done: [], active: "cache", searches: 0, reads: 0, cached: "", registry: false });

/** Same mapping from agent events to steps as app.py run_check. */
export function nextSteps(s: StepState, msg: string, t: T): StepState {
  const done = new Set(s.done);
  const n = { ...s };
  if (msg.startsWith("Reusing")) {
    n.cached = `${t("reused")} ${msg.split(":").slice(1).join(":").trim()}`;
  } else if (msg.toLowerCase().includes("registry")) {
    n.registry = true;
    done.add("cache"); done.add("registry");
  } else if (msg.startsWith("Searching")) {
    done.add("cache");
    n.active = "search"; n.searches += 1;
  } else if (msg.startsWith("Reading")) {
    done.add("cache"); done.add("search");
    n.active = "read"; n.reads += 1;
  } else if (msg.startsWith("Grounding") || msg.startsWith("Checking claims")) {
    n.active = "verify";
  } else if (msg.startsWith("Report accepted") || msg.startsWith("All checks are fresh")) {
    content.steps.forEach((x) => done.add(x.key));
    n.active = "";
  }
  n.done = [...done];
  return n;
}

export default function Progress({ t, steps }: { t: T; steps: StepState }) {
  const visible = content.steps.filter((s) => s.key !== "registry" || steps.registry);
  const active = visible.find((s) => s.key === steps.active);
  return (
    <div className="grid max-w-4xl gap-6 md:grid-cols-[1fr_17rem]" role="status" aria-live="polite">
      <Monitor
        busy
        caption={<p className="text-[1.0625rem] font-semibold text-white">{t(active?.label ?? "Thinking…")}</p>}
        readouts={[
          { label: t("Searching sources"), value: steps.searches },
          { label: t("Reading primary sources"), value: steps.reads },
          ...(steps.cached ? [{ label: t("Saved evidence"), value: steps.cached }] : []),
        ]}
      />
      <ol className="space-y-3 self-center">
        {visible.map((s) => {
          const cls = steps.done.includes(s.key) ? "step-done" : s.key === steps.active ? "step-active" : "";
          return (
            <li key={s.key} className={`flex items-center gap-3 ${cls ? "text-ink" : "text-ink-3"} ${cls}`}>
              <span className="step-dot">
                {cls === "step-done" && (
                  <svg viewBox="0 0 12 12" className="h-2.5 w-2.5" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                    <path d="m2.5 6.2 2.2 2.2 4.8-4.9" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                )}
              </span>
              {t(s.label)}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
