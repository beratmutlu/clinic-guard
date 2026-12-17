"use client";

import { use, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { browser } from "react-dom";

import {
  ApiError, type Candidate, type CheckQuery, type CheckResult, type Meta,
  findSurgeons, getMeta, getSample, openSaved, runCheck, signIn,
} from "@/lib/api";
import { type Lang, LANGS, content, fullSurgeon, splitTitle, translate } from "@/lib/content";
import CheckForm, { type FormState } from "./CheckForm";
import Landing from "./Landing";
import Demo from "./Demo";
import Nav, { Shield } from "./Nav";
import Picker from "./Picker";
import Progress, { type StepState, nextSteps, startSteps } from "./Progress";
import ReportView from "./ReportView";

type Phase =
  | { kind: "idle" }
  | { kind: "finding"; label?: string }
  | { kind: "picking"; surgeon: string; candidates: Candidate[] }
  | { kind: "running"; steps: StepState }
  | { kind: "result"; result: CheckResult }
  | { kind: "error"; head: string; todo: string; detail: string };

const EMPTY: FormState = { clinic: "", title: "Dr.", surgeon: "", city: "", country: content.countries[0].name,
                          procedure: content.procedures[0] };

function initialLang(): Lang {
  const q = new URLSearchParams(window.location.search).get("lang");
  if (q && (LANGS as string[]).includes(q)) return q as Lang;
  const saved = localStorage.getItem("cg-lang");
  if (saved && (LANGS as string[]).includes(saved)) return saved as Lang;
  const nav = navigator.language.slice(0, 2);
  return (LANGS as string[]).includes(nav) ? (nav as Lang) : "en";
}

/** A shared link (?clinic=...&surgeon=...&city=...&country=...&procedure=...) pre-fills the form. */
function initialForm(): FormState {
  const q = new URLSearchParams(window.location.search);
  if (!q.get("clinic") && !q.get("surgeon")) return EMPTY;
  const [title, name] = splitTitle(q.get("surgeon") ?? "");
  const country = q.get("country") ?? "";
  const procedure = q.get("procedure") ?? "";
  return {
    clinic: q.get("clinic") ?? "", title, surgeon: name, city: q.get("city") ?? "",
    country: content.countries.some((c) => c.name === country) ? country : "Other",
    procedure: content.procedures.includes(procedure) ? procedure : "Other",
  };
}

export default function App() {
  use(browser("Language, saved password and the form live in the browser."));
  const [lang, setLangState] = useState<Lang>(initialLang);
  const [form, setForm] = useState<FormState>(initialForm);
  const [phase, setPhase] = useState<Phase>({ kind: "idle" });
  const [meta, setMeta] = useState<Meta | null>(null);
  const [password, setPassword] = useState(() => sessionStorage.getItem("cg-pw") ?? "");
  const [notice, setNotice] = useState<{ text: string; sample?: boolean } | null>(null);
  const abort = useRef<AbortController | null>(null);
  const lastSample = useRef<string | null>(null);
  const t = useCallback((text: string, v?: Record<string, string | number>) => translate(lang, text, v), [lang]);

  useEffect(() => {
    document.documentElement.lang = lang;
    localStorage.setItem("cg-lang", lang);
  }, [lang]);

  useEffect(() => {
    getMeta().then(setMeta).catch(() => setMeta(null));
  }, []);

  const signedIn = !meta?.password_required || Boolean(password);
  const location = useMemo(
    () => [form.city.trim(), form.country === "Other" ? "" : form.country].filter(Boolean).join(", "),
    [form.city, form.country],
  );

  function friendly(err: unknown): Phase {
    const raw = err instanceof Error ? err.message : String(err);
    const e = raw.toLowerCase();
    const [head, todo] =
      e.includes("missing settings") ? ["API keys are missing.", "Add them to `.env` (see `.env.example`), or open a sample report."]
      : e.includes("ratelimit") || e.includes("429") || e.includes("rate limit") ? ["The model provider is rate limiting us.", "Wait a minute and try again, or switch model."]
      : e.includes("authentication") || e.includes("401") || e.includes("invalid api key") ? ["The API key was rejected.", "Check the key in `.env` for the selected model."]
      : e.includes("timeout") || e.includes("connect") || e.includes("failed to fetch") ? ["A network request timed out.", "Check the connection and try again."]
      : e.includes("no report after") ? ["The investigation ran out of steps.", "Try again, or add the city to narrow the search."]
      : ["The check could not finish.", "Try again. Details are below."];
    return { kind: "error", head: t(head), todo: t(todo), detail: raw };
  }

  /** Gate problems become a notice above the form, not an error screen. */
  function gateNotice(err: unknown): boolean {
    if (!(err instanceof ApiError)) return false;
    if (err.code === "sign-in") {
      sessionStorage.removeItem("cg-pw");
      setPassword("");
      setNotice({ text: t("Sign in to run a new check. Clinics checked recently open without signing in, and the sample report shows a full result."), sample: true });
    } else if (err.code === "daily-limit") {
      setNotice({ text: t("Today's free checks are used up. Clinics checked recently still open instantly, and the sample report shows a full result. New checks reopen tomorrow."), sample: true });
    } else return false;
    setPhase({ kind: "idle" });
    return true;
  }

  async function start(surgeon: string, f: FormState = form, l: Lang = lang) {
    const where = [f.city.trim(), f.country === "Other" ? "" : f.country].filter(Boolean).join(", ");
    const q: CheckQuery = { clinic: f.clinic.trim(), surgeon, procedure: f.procedure, location: where, lang: l };
    abort.current?.abort();
    abort.current = new AbortController();
    setNotice(null);
    let steps = startSteps();
    setPhase({ kind: "running", steps });
    try {
      const result = await runCheck(q, password, (msg) => {
        steps = nextSteps(steps, msg, t);
        setPhase({ kind: "running", steps });
      }, abort.current.signal);
      setPhase({ kind: "result", result });
      const share = new URLSearchParams(Object.entries({
        clinic: q.clinic, surgeon, city: f.city.trim(), country: f.country, procedure: f.procedure, lang: l,
      }).filter(([, v]) => v));
      window.history.replaceState(null, "", `?${share}`);
      window.scrollTo({ top: 0 });
      getMeta().then(setMeta).catch(() => {});
    } catch (err) {
      if ((err as Error).name === "AbortError") return;
      if (!gateNotice(err)) setPhase(friendly(err));
    }
  }

  async function submit() {
    const surgeon = fullSurgeon(form.title, form.surgeon);
    if (!form.clinic.trim() || !surgeon) {
      setNotice({ text: t("Enter both the clinic and the surgeon's name.") });
      return;
    }
    setNotice(null);
    setPhase({ kind: "finding" });
    try {
      const q = { clinic: form.clinic.trim(), surgeon, procedure: form.procedure, location, lang };
      const found = await findSurgeons(q, password);
      if (found.length > 1) {
        setPhase({ kind: "picking", surgeon, candidates: found });
        return;
      }
    } catch (err) {
      if (gateNotice(err)) return;
      // search trouble: skip the picker, the full check still runs (like the Streamlit app)
    }
    await start(surgeon);
  }

  function pick(c: Candidate | null, typed: string) {
    if (!c) return start(typed);
    const title = content.titleAliases[c.title ?? ""] ?? form.title;
    const next = { ...form, title, surgeon: c.name };
    setForm(next);
    return start(fullSurgeon(title, c.name), next);
  }

  async function openSample(id?: string, l: Lang = lang) {
    const sid = id ?? meta?.samples[0]?.id;
    if (!sid) return;
    lastSample.current = sid;
    setNotice(null);
    setPhase({ kind: "finding" });
    try {
      setPhase({ kind: "result", result: await getSample(sid, l) });
      window.scrollTo({ top: 0 });
    } catch (err) {
      setPhase(friendly(err));
    }
  }

  /** Open a recent check from saved evidence: instant and free while it is fresh. */
  function reopen(target: string, procedure: string) {
    const cut = target.lastIndexOf(", ");
    const clinic = cut > 0 ? target.slice(0, cut) : target;
    const [title, name] = splitTitle(cut > 0 ? target.slice(cut + 2) : "");
    const next = { ...EMPTY, clinic, title, surgeon: name, country: "Other",
                   procedure: content.procedures.includes(procedure) ? procedure : "Other" };
    setForm(next);
    abort.current?.abort();
    setNotice(null);
    setPhase({ kind: "finding", label: t("Open instantly from saved evidence.") });
    openSaved(target, procedure, lang)
      .then((result) => { setPhase({ kind: "result", result }); window.scrollTo({ top: 0 }); })
      // Not saved on this server instance (Vercel keeps evidence per instance): research it as usual.
      .catch(() => start(fullSurgeon(title, name), next));
  }

  async function trySignIn(pw: string): Promise<string | null> {
    try {
      await signIn(pw);
      sessionStorage.setItem("cg-pw", pw);
      setPassword(pw);
      setNotice(null);
      return null;
    } catch (err) {
      return err instanceof ApiError && err.code === "locked"
        ? t("Too many wrong passwords. Wait a minute and try again.") : t("Wrong password.");
    }
  }

  function newCheck() {
    abort.current?.abort();
    setPhase({ kind: "idle" });
    window.history.replaceState(null, "", window.location.pathname);
  }

  function setLang(next: Lang) {
    setLangState(next);
    // A sample opens again in the new language. A finished check keeps its report language: on Vercel the
    // saved evidence lives per instance, so re-running it could start a new, paid check.
    if (phase.kind === "result" && phase.result.sample && lastSample.current) openSample(lastSample.current, next);
  }

  const busy = phase.kind === "finding" || phase.kind === "running";
  const compact = phase.kind !== "idle";

  return (
    <>
      <Nav lang={lang} setLang={setLang} t={t} onHome={newCheck} />
      <main className="flex-1">
        {phase.kind === "result" ? <div className="pt-8" /> : (
        <div className={phase.kind === "idle" ? "hero-photo" : ""}>
        <section className="mx-auto w-full max-w-6xl px-5 pt-10 pb-8 sm:pt-14 no-print">
          {compact ? (
            <h1 className="t-h2">{t("Check another clinic or surgeon")}</h1>
          ) : (
            <div className="grid items-center gap-10 lg:grid-cols-[1.1fr_0.9fr]">
              <div className="measure">
                <p className="hero-badge inline-flex items-center gap-2 rounded-full px-3 py-1 t-small font-semibold">
                  <Shield className="h-4 w-4" />{t("Independent pre-booking check")}
                </p>
                <h1 className="mt-4 t-display">{t("Is this clinic safe? Know before you book surgery abroad.")}</h1>
              </div>
              {(
                <div className="hidden lg:block"><Demo t={t} onSample={() => openSample()} /></div>
              )}
            </div>
          )}
          <CheckForm
            t={t} form={form} setForm={setForm} busy={busy} onSubmit={submit}
            needsSignIn={!signedIn} onSignIn={trySignIn}
            notice={notice} onSample={meta?.samples.length ? () => openSample() : undefined}
            showExamples={phase.kind === "idle"}
          />
          {!compact && (
            <div className="mt-8 lg:hidden"><Demo t={t} onSample={() => openSample()} /></div>
          )}
        </section>
        </div>
        )}

        <div className="mx-auto w-full max-w-6xl px-5 pb-16">
          {phase.kind === "finding" && (
            <p className="flex items-center gap-3 text-ink-2" role="status">
              <span className="step-active"><span className="step-dot" /></span>
              {phase.label ?? t("Looking for the surgeon at this clinic…")}
            </p>
          )}
          {phase.kind === "picking" && <Picker t={t} candidates={phase.candidates} surgeon={phase.surgeon} onPick={pick} />}
          {phase.kind === "running" && <Progress t={t} steps={phase.steps} />}
          {phase.kind === "error" && (
            <div className="rounded-lg border border-bad/30 bg-bad-bg p-5" role="alert">
              <p><b>{phase.head}</b> {phase.todo}</p>
              <details className="mt-3 t-small text-ink-2">
                <summary className="cursor-pointer">{t("Technical details")}</summary>
                <pre className="mt-2 whitespace-pre-wrap">{phase.detail}</pre>
              </details>
              {meta?.samples.length ? (
                <div className="mt-4 flex flex-wrap items-center gap-3">
                  <span className="t-small text-ink-2">{t("Meanwhile, open the sample report to see what a result looks like.")}</span>
                  <button className="btn btn-quiet" onClick={() => openSample()}>{t("📄 See a sample report")}</button>
                </div>
              ) : null}
            </div>
          )}
          {phase.kind === "result" && <ReportView t={t} lang={lang} result={phase.result} onNew={newCheck} />}
          {phase.kind === "idle" && <Landing t={t} meta={meta} onReopen={reopen} />}
        </div>
      </main>
      <footer className="border-t border-line no-print">
        <div className="mx-auto flex max-w-6xl flex-wrap justify-between gap-2 px-5 py-6 t-small text-ink-3">
          <span>{t("🛡️ ClinicGuard · independent, no clinic commissions")}</span>
          <span>{t("Summarises public sources. Not medical advice.")}</span>
        </div>
      </footer>
    </>
  );
}

