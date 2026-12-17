"""Offline tests: a scripted fake model and fake Tavily exercise the agent loop without API keys."""
import json
from types import SimpleNamespace as NS

import pytest

from clinicguard import agent, config
from clinicguard.scoring import score
from clinicguard.store import DAY, REQUIRED_CHECKS, Store, entity_key


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """Never touch the real evidence store from tests."""
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "test.db"))


def call(id_, name, args):
    return NS(id=id_, function=NS(name=name, arguments=json.dumps(args)))


def reply(*tool_calls):
    return NS(choices=[NS(message=NS(content="", tool_calls=list(tool_calls)))],
              usage=NS(prompt_tokens=100, completion_tokens=20))


class FakeClient:
    def __init__(self, script):
        self.script = iter(script)
        self.calls = []
        self.chat = NS(completions=NS(create=self._create))

    def _create(self, **kw):
        self.calls.append([dict(m) for m in kw["messages"]])
        return next(self.script)


class FakeTavily:
    def search(self, query, include_domains=None):
        return [{"url": "https://registry.example/surgeon", "title": "t", "content": "c"}]

    def extract(self, urls):
        return [{"url": u, "content": "page"} for u in urls]


def report(url):
    return {"clinic_name": "X", "procedure": "Rhinoplasty", "summary": "s",
            "findings": [{"check": "surgeon_credentials", "status": "verified", "detail": "d", "source_urls": [url]},
                         {"check": "clinic_license", "status": "verified", "detail": "d",
                          "source_urls": ["https://registry.example/surgeon/"]}]}


def test_grounded_report_is_accepted():
    client = FakeClient([reply(call("1", "web_search", {"query": "q"})),
                         reply(call("2", "submit_report", report("https://registry.example/surgeon")))])
    r = agent.run("X", "Rhinoplasty", client=client, tavily=FakeTavily())
    assert r.error is None and r.report and r.grounded_ratio == 1.0
    # "X" names no surgeon, so the surgeon is unconfirmed: 75 points, but no green
    assert (r.risk["light"], r.risk["points"]) == ("yellow", 75) and r.steps == 2


def test_ungrounded_citation_triggers_repair():
    client = FakeClient([reply(call("1", "web_search", {"query": "q"})),
                         reply(call("2", "submit_report", report("https://made-up.example"))),
                         reply(call("3", "submit_report", report("https://registry.example/surgeon")))])
    r = agent.run("Op. Dr. X", "Rhinoplasty", client=client, tavily=FakeTavily())  # a named surgeon is researched
    assert r.grounded_ratio == 1.0 and any("Grounding check failed" in e for e in r.events)


def test_missing_keys_reported():
    r = agent.run("X", "Rhinoplasty", provider_name="nebius") if not config.provider("nebius").api_key else None
    if r:
        assert "NEBIUS_API_KEY" in r.error


def test_scoring_rules():
    assert score({"findings": [{"check": "malpractice_news", "status": "concern", "severity": "high"}]})["light"] == "red"
    assert score({"findings": []})["light"] == "yellow"  # both core checks missing: 100 - 50


URL = "https://registry.example/surgeon"


def full_report(url=URL, checks=REQUIRED_CHECKS):
    return {"clinic_name": "X", "procedure": "Rhinoplasty", "summary": "first summary",
            "findings": [{"check": c, "status": "verified", "detail": c, "source_urls": [url]} for c in checks]}


def investigate(target="X", procedure="Rhinoplasty", report=None, **kw):
    client = FakeClient([reply(call("1", "web_search", {"query": "q"})),
                         reply(call("2", "submit_report", report or full_report()))])
    return agent.run(target, procedure, client=client, tavily=FakeTavily(), **kw), client


def test_entity_key_normalises_turkish_names():
    assert entity_key("Acıbadem  Maslak") == entity_key("ACIBADEM maslak!") == "acibadem maslak"


def test_repeat_query_is_served_from_store_without_model_calls():
    first, _ = investigate()
    assert first.cached_checks == []
    second = agent.run("x ", "Rhinoplasty", client=FakeClient([]), tavily=FakeTavily())
    assert second.error is None and second.steps == 0 and second.prompt_tokens == 0
    # no surgeon named: surgeon_credentials is set by code each run, not read from the store
    assert second.cached_checks == sorted(set(REQUIRED_CHECKS) - {"surgeon_credentials"})
    assert second.report["summary"] == "first summary" and second.risk == first.risk


def test_partial_cache_only_investigates_missing_checks():
    investigate(report=full_report(checks=["clinic_license", "accreditation"]))
    # the model re-reports clinic_license as a concern; the cached finding must win
    r, client = investigate(report=full_report(checks=REQUIRED_CHECKS) | {"findings": [
        {"check": c, "status": "concern" if c == "clinic_license" else "verified", "severity": "high",
         "detail": c, "source_urls": [URL]} for c in REQUIRED_CHECKS]})
    prompt = client.calls[0][1]["content"]
    assert "Investigate only: malpractice_news, reviews, pricing" in prompt  # surgeon: none named
    lic = [f for f in r.report["findings"] if f["check"] == "clinic_license"]
    assert lic == [{"check": "clinic_license", "status": "verified", "detail": "clinic_license", "source_urls": [URL]}]
    assert r.cached_checks == ["accreditation", "clinic_license"]


def test_expired_evidence_is_ignored(tmp_path):
    store = Store(tmp_path / "s.db")
    store.save("X", "Rhinoplasty", {}, {}, [{"check": "malpractice_news", "status": "verified", "source_urls": [URL]},
                                            {"check": "accreditation", "status": "verified", "source_urls": [URL]}],
               now=0)
    fresh = store.fresh_findings("X", "Rhinoplasty", now=8 * DAY)  # news TTL 7 days, accreditation 90
    assert [f["check"] for f in fresh] == ["accreditation"]


def test_pricing_is_scoped_to_procedure(tmp_path):
    store = Store(tmp_path / "s.db")
    store.save("X", "Rhinoplasty", {}, {}, [{"check": "pricing", "status": "verified", "source_urls": [URL]}])
    assert store.fresh_findings("X", "Rhinoplasty") and not store.fresh_findings("X", "Hair transplant")


def test_ungrounded_findings_are_not_stored():
    bad = full_report(url="https://made-up.example")
    client = FakeClient([reply(call(str(i), "submit_report", bad)) for i in range(3)])
    r = agent.run("X", "Rhinoplasty", client=client, tavily=FakeTavily())
    assert r.report and r.grounded_ratio == 0.0  # accepted after repairs ran out
    assert all(not f["source_urls"] for f in Store(config.DB_PATH).fresh_findings("X", "Rhinoplasty"))


def test_cache_off_neither_reads_nor_writes(tmp_path):
    investigate(use_cache=False)
    assert not (tmp_path / "test.db").exists()


def test_not_found_only_batches_expire_after_three_days(tmp_path):
    store = Store(tmp_path / "s.db")
    store.save("X", "Rhinoplasty", {}, {}, [
        {"check": "surgeon_credentials", "status": "not_found", "source_urls": []},
        {"check": "reviews", "status": "concern", "severity": "low", "source_urls": [URL]},
        {"check": "reviews", "status": "not_found", "source_urls": []}], now=0)
    checks = lambda day: sorted({f["check"] for f in store.fresh_findings("X", "Rhinoplasty", now=day * DAY)})
    assert checks(2) == ["reviews", "surgeon_credentials"]
    assert checks(4) == ["reviews"]  # a batch with a real finding keeps the full 14 days


def test_cached_summary_comes_from_the_same_procedure(tmp_path):
    store = Store(tmp_path / "s.db")
    store.save("X", "Rhinoplasty", {"summary": "nose"}, {}, [], now=1)
    store.save("X", "Hair transplant", {"summary": "hair"}, {}, [], now=2)
    assert store.latest_report("X", "Rhinoplasty")["summary"] == "nose"
    assert store.latest_report("X", "Liposuction")["summary"] == "hair"  # falls back to the newest


# --- T5: registry lookup before the model loop (fake registry, no database) ---

REG_URL = "https://shgmturizmdb.saglik.gov.tr/TR-94834/yetkili-hastaneler.html"
_real_registry_hits = agent._registry_hits


@pytest.fixture(autouse=True)
def no_real_registry(monkeypatch):
    """Keep every test hermetic: never read a local data/registries.db."""
    monkeypatch.setattr(agent, "_registry_hits", lambda target, city=None, source=None: [])


def reg_hit(name="Özel X Hastanesi", score=1.0):
    return {"source": "moh_health_tourism", "name": name, "city": "İstanbul", "url": REG_URL, "score": score}


def fake_registry(monkeypatch, hits):
    monkeypatch.setattr(agent, "_registry_hits", lambda target, city=None, source=None: hits)


def license_findings(r):
    return [f for f in r.report["findings"] if f["check"] == "clinic_license"]


def test_single_exact_registry_hit_verifies_licence_without_the_model(monkeypatch):
    fake_registry(monkeypatch, [reg_hit(), reg_hit("Özel X Ortopedi", 0.92)])
    r, client = investigate()
    prompt = client.calls[0][1]["content"]
    assert "Investigate only:" in prompt and "clinic_license" not in prompt.split("Investigate only:")[1]
    lic = license_findings(r)
    assert len(lic) == 1 and lic[0]["status"] == "verified" and lic[0]["source_urls"] == [REG_URL]
    assert r.grounded_ratio == 1.0 and "clinic_license" not in r.cached_checks


def test_ambiguous_or_partial_registry_hits_change_nothing(monkeypatch):
    for hits in ([reg_hit(), reg_hit("Özel X Hastanesi")], [reg_hit(score=0.925)], []):
        fake_registry(monkeypatch, hits)
        r, client = investigate(use_cache=False)
        assert "clinic_license" in client.calls[0][1]["content"].split("Investigate only:")[1]
        assert license_findings(r)[0]["source_urls"] == [URL]  # the model's own finding


def test_registry_errors_are_skipped_silently(monkeypatch, tmp_path):
    from clinicguard import registries
    db = tmp_path / "reg.db"
    db.write_text("")
    monkeypatch.setattr(registries, "DB_PATH", str(db))
    monkeypatch.setattr(registries, "lookup", lambda *a, **k: 1 / 0)
    assert _real_registry_hits("X") == []
    monkeypatch.setattr(registries, "DB_PATH", str(tmp_path / "missing.db"))
    assert _real_registry_hits("X") == []


def test_unretrieved_url_never_reaches_the_report():
    bad = full_report() | {"findings": [
        {"check": "surgeon_credentials", "status": "verified", "detail": "d", "source_urls": ["https://made-up.example"]},
        {"check": "reviews", "status": "concern", "severity": "low", "detail": "d",
         "source_urls": [URL, "https://made-up.example/2"]}]}
    client = FakeClient([reply(call("1", "web_search", {"query": "q"}))]
                        + [reply(call(str(i), "submit_report", bad)) for i in range(2, 5)])
    r = agent.run("X", "Rhinoplasty", client=client, tavily=FakeTavily(), use_cache=False)
    by_check = {f["check"]: f for f in r.report["findings"]}
    assert by_check["surgeon_credentials"]["status"] == "not_found"
    assert by_check["surgeon_credentials"]["source_urls"] == []
    assert by_check["reviews"]["source_urls"] == [URL]


def test_not_found_next_to_real_evidence_is_dropped():
    dup = full_report() | {"findings": [
        {"check": "reviews", "status": "concern", "severity": "low", "detail": "d", "source_urls": [URL]},
        {"check": "reviews", "status": "not_found", "detail": "d", "source_urls": []},
        {"check": "pricing", "status": "not_found", "detail": "a", "source_urls": []},
        {"check": "pricing", "status": "not_found", "detail": "b", "source_urls": []}]}
    r, _ = investigate(report=dup, use_cache=False)
    assert [(f["check"], f["status"]) for f in r.report["findings"]] == [("reviews", "concern"), ("pricing", "not_found"),
                                                                    ("surgeon_credentials", "not_found")]


# --- location: goes to the model, scopes the Turkish registry, never changes the cache key ---

def test_location_reaches_the_model_and_keeps_the_cache_key():
    r, client = investigate(location="Istanbul, Turkey")
    assert "Location: Istanbul, Turkey" in client.calls[0][1]["content"]
    again = agent.run("X", "Rhinoplasty", client=FakeClient([]), tavily=FakeTavily(), location="Istanbul, Turkey")
    assert again.steps == 0 and again.cached_checks  # same name, served from the store


def test_registry_only_for_turkey_and_with_the_city(monkeypatch):
    calls = []
    monkeypatch.setattr(agent, "_registry_hits", lambda target, city=None, source=None: calls.append(city) or [reg_hit()])
    assert agent._registry_finding("X", "Budapest, Hungary") is None and calls == []
    assert agent._registry_finding("X", "İstanbul, Türkiye")["status"] == "verified" and calls == ["istanbul"]
    assert agent._registry_finding("X", "Turkey") and calls[-1] is None
    assert agent._registry_finding("X", "") and calls[-1] is None


# --- G8: a surgeon's private practice in the registry (authorisation note, never a specialty claim) ---

def practice_hit(name="Op. Dr. Ayşe X Muayenehanesi", score=1.0):
    return reg_hit(name, score) | {"category": "private_practice"}


def test_surgeon_names_are_recognised():
    assert agent.looks_like_surgeon("Op. Dr. Ayşe X") and agent.looks_like_surgeon("Prof. Dr. Y")
    assert agent.looks_like_surgeon("Doç. Dr. Z") and not agent.looks_like_surgeon("Drake Clinic")
    assert not agent.looks_like_surgeon("Acibadem Maslak Hospital")


def test_single_practice_hit_adds_an_authorisation_note_not_credentials(monkeypatch):
    fake_registry(monkeypatch, [practice_hit()])
    r, client = investigate(target="Op. Dr. Ayşe X", use_cache=False)
    notes = [f for f in r.report["findings"] if f["check"] == "other" and REG_URL in f["source_urls"]]
    assert len(notes) == 1 and "not the surgeon's specialty" in notes[0]["detail"]
    assert any(e.startswith("Registry: ") and "private practice" in e for e in r.events)
    # the practice never settles the surgeon's credentials or the clinic licence: the model still checks both
    prompt = client.calls[0][1]["content"]
    assert "surgeon_credentials" in prompt.split("Investigate only:")[1]
    assert "clinic_license" in prompt.split("Investigate only:")[1]


def test_practice_rule_needs_exactly_one_exact_practice(monkeypatch):
    for hits in ([practice_hit(), practice_hit("Op. Dr. Ayşe X Muayenehanesi 2")], [practice_hit(score=0.92)], []):
        fake_registry(monkeypatch, hits)
        assert agent._practice_finding("Op. Dr. Ayşe X") is None
    fake_registry(monkeypatch, [practice_hit()])
    assert agent._practice_finding("Ayşe X Clinic") is None  # not a surgeon's name
    assert agent._practice_finding("Op. Dr. Ayşe X", "Budapest, Hungary") is None  # registry is Turkish


def test_clinic_queries_keep_the_t5_rule(monkeypatch):
    fake_registry(monkeypatch, [reg_hit(), practice_hit("Özel X Muayenehanesi")])
    assert agent._registry_finding("X") is None  # two exact hits across categories: ambiguous, as before
    fake_registry(monkeypatch, [practice_hit("X Muayenehanesi")])
    assert agent._registry_finding("X")["check"] == "clinic_license"


# --- quality rules (Berat 14:45): no surgeon picked for the patient; reviews need a complaint search ---

def test_no_surgeon_named_means_not_found_even_if_the_model_picks_one():
    r, client = investigate(target="Acibadem Maslak Hospital", use_cache=False)  # full_report verifies a surgeon
    surgeon = [f for f in r.report["findings"] if f["check"] == "surgeon_credentials"]
    assert surgeon == [agent.NO_SURGEON]
    assert "surgeon_credentials" not in client.calls[0][1]["content"].split("Investigate only:")[1]
    assert "Never choose a surgeon on the patient's behalf" in client.calls[0][0]["content"]
    assert r.risk["points"] <= 75  # the -25 for an unnamed surgeon always applies


def test_named_surgeon_is_still_researched():
    r, client = investigate(target="Acibadem Maslak, Op. Dr. X", use_cache=False)
    assert "Investigate only:" not in client.calls[0][1]["content"]
    assert [f["status"] for f in r.report["findings"] if f["check"] == "surgeon_credentials"] == ["verified"]


def test_reviews_need_a_complaint_platform_search():
    def run(query):
        client = FakeClient([reply(call("1", "web_search", {"query": query})),
                             reply(call("2", "submit_report", full_report()))])
        r = agent.run("Op. Dr. X", "Rhinoplasty", client=client, tavily=FakeTavily(), use_cache=False)
        return [f["status"] for f in r.report["findings"] if f["check"] == "reviews"]
    assert run("X reviews") == ["not_found"]
    assert run("X şikayet") == ["verified"] and run("X patient complaints") == ["verified"]


def test_tavily_retries_after_rate_limit(monkeypatch):
    import httpx

    from clinicguard import tavily_client
    calls = []

    def fake_post(url, **kw):
        calls.append(url)
        req = httpx.Request("POST", url)
        if len(calls) < 3:
            return httpx.Response(429, headers={"retry-after": "0"}, request=req)
        return httpx.Response(200, json={"results": [{"url": "https://a.example", "content": "c"}]}, request=req)

    monkeypatch.setattr(tavily_client.httpx, "post", fake_post)
    monkeypatch.setattr(tavily_client.time, "sleep", lambda s: None)
    hits = tavily_client.Tavily("").search("q")
    assert len(calls) == 3 and hits[0]["url"] == "https://a.example"


def test_failed_search_does_not_end_the_check():
    class DownTavily(FakeTavily):
        def search(self, query, include_domains=None):
            raise RuntimeError("429")

    client = FakeClient([reply(call("1", "web_search", {"query": "q"})),
                         reply(call("2", "submit_report", {"clinic_name": "X", "procedure": "Rhinoplasty",
                                                            "summary": "s", "findings": []}))])
    r = agent.run("X", "Rhinoplasty", client=client, tavily=DownTavily(), use_cache=False)
    assert r.error is None and r.report is not None
    assert any("Search unavailable" in e for e in r.events)


def test_last_steps_offer_only_submit_report(monkeypatch):
    monkeypatch.setattr(config, "MAX_STEPS", 4)
    seen_tools = []

    class Recorder(FakeClient):
        def _create(self, **kw):
            seen_tools.append([t["function"]["name"] for t in kw["tools"]])
            return super()._create(**kw)

    client = Recorder([reply(call("1", "web_search", {"query": "q"})), reply(call("2", "web_search", {"query": "q"})),
                       reply(call("3", "submit_report", {"clinic_name": "X", "procedure": "Rhinoplasty",
                                                          "summary": "s", "findings": []}))])
    r = agent.run("X", "Rhinoplasty", client=client, tavily=FakeTavily(), use_cache=False)
    assert r.report is not None and r.error is None
    assert seen_tools[0] != ["submit_report"] and seen_tools[2] == ["submit_report"]


def test_complaints_marked_verified_become_a_low_concern():
    sik = "https://www.sikayetvar.com/acibadem/maslak"
    found = {"check": "reviews", "status": "verified", "source_urls": [sik],
             "detail": "Şikayetvar lists multiple patient grievances, indicating a pattern of complaints."}
    clean = {"check": "reviews", "status": "verified", "source_urls": [sik],
             "detail": "No significant complaints were found on Şikayetvar."}
    other = {"check": "reviews", "status": "verified", "source_urls": ["https://trustpilot.example"],
             "detail": "Some complaints on a review site."}
    out = agent._flag_complaint_patterns([found, clean, other])
    assert (out[0]["status"], out[0]["severity"]) == ("concern", "low")
    assert out[1]["status"] == "verified" and out[2]["status"] == "verified"
