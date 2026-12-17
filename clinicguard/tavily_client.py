"""Minimal Tavily REST client. Without an API key it uses Tavily's keyless mode (search/extract only)."""
import time

import httpx

BASE_URL = "https://api.tavily.com"
# Tool results are re-sent on every step, so they dominate token cost; keep them short.
MAX_PAGE_CHARS = 4000
MAX_SNIPPET_CHARS = 600
RETRIES = 3  # on 429 / 5xx; keyless mode is rate limited


class Tavily:
    def __init__(self, api_key: str = ""):
        self.api_key = api_key

    def _post(self, path: str, payload: dict) -> dict:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        else:
            headers["X-Tavily-Access-Mode"] = "keyless"
        for attempt in range(RETRIES + 1):
            r = httpx.post(BASE_URL + path, json=payload, headers=headers, timeout=60)
            if r.status_code in (429, 500, 502, 503) and attempt < RETRIES:
                # rate limited or briefly down: wait (Retry-After if given) and try again
                wait = r.headers.get("retry-after", "")
                time.sleep(min(float(wait), 20) if wait.replace(".", "", 1).isdigit() else 2 * 2 ** attempt)
                continue
            r.raise_for_status()
            return r.json()

    def search(self, query: str, max_results: int = 5, include_domains: list[str] | None = None) -> list[dict]:
        payload = {"query": query, "max_results": max_results, "search_depth": "basic"}
        if include_domains:
            payload["include_domains"] = include_domains
        data = self._post("/search", payload)
        return [{"url": x["url"], "title": x.get("title", ""),
                 "content": (x.get("content") or "")[:MAX_SNIPPET_CHARS]}
                for x in data.get("results", [])]

    def extract(self, urls: list[str], max_chars: int = MAX_PAGE_CHARS) -> list[dict]:
        data = self._post("/extract", {"urls": urls})
        return [{"url": x["url"], "content": (x.get("raw_content") or "")[:max_chars]}
                for x in data.get("results", [])]
