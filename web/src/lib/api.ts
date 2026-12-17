// Client for the Python API (server/main.py). Same origin: on Vercel a rewrite sends /api/v1 to the
// backend service; in development next.config.ts proxies it to uvicorn on port 8000.
import type { Light } from "./content";

export type Finding = {
  check: string;
  status: "verified" | "not_found" | "concern" | string;
  severity?: "low" | "medium" | "high";
  detail?: string;
  source_urls?: string[];
};

export type Report = {
  clinic_name?: string;
  surgeon_name?: string;
  procedure?: string;
  summary?: string;
  findings: Finding[];
  questions_to_ask?: string[];
  google?: { rating: number; count: number; url: string };
};

export type Deduction = { check: string; status: string; severity?: string; penalty: number; detail?: string };

export type CheckResult = {
  report: Report;
  risk: { points: number; light: Light; reasons: string[] };
  why: { points: number; light: Light; deductions: Deduction[] };
  unmatched: boolean;
  translated: boolean;
  query: { name: string; location: string; procedure: string };
  sample: string | null;
  model: string;
  cached_checks: string[];
  events: string[];
};

export type Meta = {
  password_required: boolean;
  registry: { sources: string[]; moh_facilities: number; updated: string | null };
  samples: { id: string; name: string; location: string; procedure: string; recorded: string; light: Light; points: number }[];
  recent: { target: string; procedure: string; light: Light; points: number }[];
};

export type Candidate = { name: string; title?: string; specialty?: string; where?: string; url: string };

export type CheckQuery = { clinic: string; surgeon: string; procedure: string; location: string; lang: string };

/** An HTTP error with the API's `detail` code: "sign-in", "daily-limit", "wrong", "locked"... */
export class ApiError extends Error {
  constructor(public status: number, public code: string) {
    super(code);
  }
}

const BASE = "/api/v1";

async function request(path: string, init: RequestInit = {}, password = ""): Promise<Response> {
  const headers = new Headers(init.headers);
  if (init.body) headers.set("Content-Type", "application/json");
  if (password) headers.set("X-Access-Password", password);
  const res = await fetch(BASE + path, { ...init, headers });
  if (!res.ok) {
    let code = `http-${res.status}`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") code = body.detail;
    } catch {}
    throw new ApiError(res.status, code);
  }
  return res;
}

export const getMeta = async (): Promise<Meta> => (await request("/meta")).json();

export const getSample = async (id: string, lang: string): Promise<CheckResult> =>
  (await request(`/samples/${encodeURIComponent(id)}?lang=${lang}`)).json();

/** A recent check, opened from its saved report: free and without a password. */
export async function openSaved(target: string, procedure: string, lang: string): Promise<CheckResult> {
  return (await request("/saved", { method: "POST", body: JSON.stringify({ target, procedure, lang }) })).json();
}

export async function signIn(password: string): Promise<void> {
  await request("/sign-in", { method: "POST", body: JSON.stringify({ password }) });
}

export async function findSurgeons(q: CheckQuery, password: string): Promise<Candidate[]> {
  const res = await request("/surgeons", { method: "POST", body: JSON.stringify(q) }, password);
  return (await res.json()).candidates ?? [];
}

/** Run a check. Steps arrive through onStep while the agent works; resolves with the finished report. */
export async function runCheck(q: CheckQuery, password: string, onStep: (msg: string) => void,
                               signal?: AbortSignal): Promise<CheckResult> {
  const res = await request("/check", { method: "POST", body: JSON.stringify(q), signal }, password);
  const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    let cut: number;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      let event = "message", data = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event: ")) event = line.slice(7);
        else if (line.startsWith("data: ")) data += line.slice(6);
      }
      if (!data) continue; // heartbeat
      const payload = JSON.parse(data);
      if (event === "step") onStep(payload.message);
      else if (event === "result") return payload as CheckResult;
      else if (event === "error") throw new ApiError(500, payload.error || "error");
    }
  }
  throw new ApiError(500, "The stream ended before a report arrived.");
}
