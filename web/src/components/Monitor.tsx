"use client";

import type { ReactNode } from "react";

export type MonitorTone = "idle" | "green" | "yellow" | "red";

/** One heartbeat: baseline, P wave, QRS spike, T wave. Repeated to fill the trace. */
export function beats(count: number, w: number, h: number, spike = 1): string {
  const mid = h * 0.62;
  let d = `M0 ${mid}`;
  for (let i = 0; i < count; i++) {
    const x = i * w;
    d += ` L${x + w * 0.18} ${mid}`
      + ` Q${x + w * 0.23} ${mid - h * 0.1} ${x + w * 0.28} ${mid}`
      + ` L${x + w * 0.38} ${mid}`
      + ` L${x + w * 0.41} ${mid + h * 0.08}`
      + ` L${x + w * 0.45} ${mid - (mid - h * 0.06) * spike}`
      + ` L${x + w * 0.49} ${mid + h * 0.22}`
      + ` L${x + w * 0.52} ${mid}`
      + ` L${x + w * 0.64} ${mid}`
      + ` Q${x + w * 0.71} ${mid - h * 0.17} ${x + w * 0.78} ${mid}`
      + ` L${x + w} ${mid}`;
  }
  return d;
}

/** One beat's shape. w: relative width (shorter = faster rate); p: P wave; r: R spike; s: S dip;
 * t: T wave (negative = inverted); tw: T wave pulled off centre; wide: a broad, misplaced beat; jitter: shaky baseline. */
type Beat = { w: number; p: number; r: number; s: number; t: number; tw?: number; wide?: boolean; jitter?: number };

const N: Beat = { w: 1, p: 0.1, r: 1, s: 0.22, t: 0.17 };

/** Green is a calm, even rhythm; yellow drifts a little; red is fast and irregular, as if something were wrong.
 * The patterns are fixed, so the trace looks the same on every render. */
const RHYTHMS: Record<MonitorTone, Beat[]> = {
  idle: [N, N, N, N],
  green: [N, N, N, N],
  yellow: [
    N,
    { w: 0.82, p: 0.06, r: 0.82, s: 0.18, t: 0.12, tw: 0.04 },
    { w: 1.08, p: 0.1, r: 0.96, s: 0.26, t: 0.21, tw: -0.02 },
    { w: 0.78, p: 0, r: 0.72, s: 0.14, t: 0.09, tw: 0.05 },
    { w: 1, p: 0.08, r: 0.92, s: 0.22, t: 0.15 },
  ],
  red: [
    { w: 0.7, p: 0, r: 1.08, s: 0.3, t: -0.14, jitter: 0.03 },
    { w: 1.05, p: 0.04, r: 0.55, s: 0.12, t: 0.22, tw: 0.06, jitter: 0.04 },
    { w: 0.55, p: 0, r: 1.1, s: 0.34, t: -0.2, wide: true, jitter: 0.02 },
    { w: 0.6, p: 0, r: 0.7, s: 0.2, t: -0.1, tw: -0.05, jitter: 0.05 },
    { w: 0.95, p: 0.03, r: 1, s: 0.28, t: 0.06, jitter: 0.03 },
    { w: 0.5, p: 0, r: 0.62, s: 0.16, t: -0.16, wide: true, jitter: 0.04 },
    { w: 0.75, p: 0, r: 0.9, s: 0.3, t: -0.08, tw: 0.04, jitter: 0.05 },
  ],
};

/** The verdict's trace: a fixed rhythm stretched to w × h. */
export function rhythm(tone: MonitorTone, w: number, h: number): string {
  const list = RHYTHMS[tone];
  const unit = w / list.reduce((a, b) => a + b.w, 0);
  const mid = h * 0.62;
  let x0 = 0, flip = 1, d = `M0 ${mid}`;
  // a flat stretch, or a shaky one when the beat has jitter
  const flat = (from: number, to: number, j = 0) => {
    if (j) { flip = -flip; d += ` L${(from + to) / 2} ${mid + flip * j * h}`; }
    d += ` L${to} ${mid}`;
  };
  for (const b of list) {
    const W = b.w * unit, at = (f: number) => x0 + W * f;
    flat(x0, at(0.18), b.jitter);
    if (b.p) d += ` Q${at(0.23)} ${mid - h * b.p} ${at(0.28)} ${mid}`;
    const peak = mid - (mid - h * 0.06) * b.r;
    if (b.wide) {
      d += ` L${at(0.34)} ${mid + h * 0.06} L${at(0.44)} ${peak} L${at(0.58)} ${mid + h * b.s} L${at(0.64)} ${mid}`;
    } else {
      d += ` L${at(0.38)} ${mid} L${at(0.41)} ${mid + h * 0.08} L${at(0.45)} ${peak} L${at(0.49)} ${mid + h * b.s} L${at(0.52)} ${mid}`;
      flat(at(0.52), at(0.64), b.jitter);
    }
    const tw = b.tw ?? 0;
    d += ` Q${at(0.71 + tw)} ${mid - h * b.t} ${at(0.8)} ${mid}`;
    flat(at(0.8), x0 + W, b.jitter);
    x0 += W;
  }
  return d;
}

/**
 * The patient monitor: ClinicGuard's one bold element. A trace sweeps while evidence is gathered and takes
 * the verdict's colour when the fixed rule has scored it. Readouts underneath are the evidence counts.
 */
export default function Monitor({ tone = "idle", busy = false, caption, big, readouts, children, className = "" }: {
  tone?: MonitorTone;
  busy?: boolean;
  caption?: ReactNode;
  big?: ReactNode;
  readouts?: { label: string; value: ReactNode }[];
  children?: ReactNode;
  className?: string;
}) {
  const trace = rhythm(tone, 600, 120);
  return (
    <div className={`monitor tone-${tone} ${busy ? "is-busy" : ""} ${className}`}>
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">{caption}</div>
        <span className="monitor-live" aria-hidden="true" />
      </div>

      <div className="mt-3 grid items-center gap-4 sm:grid-cols-[1fr_auto]">
        <div className="monitor-screen">
          <svg viewBox="0 0 600 120" preserveAspectRatio="none" aria-hidden="true" className="block h-24 w-full sm:h-28">
            <path d={trace} pathLength={1} className="trace-base" />
            <path d={trace} pathLength={1} className="trace-comet" />
          </svg>
        </div>
        {big && <div className="monitor-big">{big}</div>}
      </div>

      {readouts?.length ? (
        <dl className="monitor-readouts">
          {readouts.map((r) => (
            <div key={r.label}>
              <dt>{r.label}</dt>
              <dd>{r.value}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      {children}
    </div>
  );
}
