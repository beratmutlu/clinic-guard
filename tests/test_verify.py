"""Claim check: cited pages must support each finding (offline: fake model and fake Tavily)."""
import json
from types import SimpleNamespace as NS

import pytest

from clinicguard import agent, verify
from clinicguard.store import Store
from clinicguard.verify import check_findings  # the real one: conftest replaces the module attribute

PAGE = "The hospital holds JCI accreditation since 2010."
QUOTE = "holds JCI accreditation"
URL = "https://news.example/a"


def link(url=URL, supports=True, quote=QUOTE, publisher="independent"):
    return {"url": url, "supports": supports, "quote": quote, "publisher": publisher}


class Model:
    def __init__(self, *replies):
        self.replies = iter(replies)
        self.calls = 0
        self.chat = NS(completions=NS(create=self._create))

    def _create(self, **kw):
        self.calls += 1
        reply = next(self.replies)
        text = reply if isinstance(reply, str) else json.dumps({"links": reply})
        return NS(choices=[NS(message=NS(content=text))], usage=NS(prompt_tokens=50, completion_tokens=5))


class Pages:
    def __init__(self, content=PAGE, broken=False):
        self.content, self.broken, self.max_chars = content, broken, []

    def extract(self, urls, max_chars=None):
        self.max_chars.append(max_chars)
        if self.broken:
            raise RuntimeError("down")
        return [{"url": u, "content": self.content} for u in urls]


def finding(check="accreditation", status="verified", urls=(URL,), **kw):
    return {"check": check, "status": status, "detail": "d", "source_urls": list(urls), **kw}


def check(f, model, pages=None):
    return check_findings([f], "X", "", model, "m", pages or Pages())


def test_supported_link_is_kept():
    f = finding()
    r = check(f, Model([link()]))
    assert r.findings == [f] and r.downgraded == set() and r.unchecked == set()
    assert (r.prompt_tokens, r.completion_tokens) == (50, 5)


def test_unsupported_link_is_removed():
    other = "https://news.example/b"
    r = check(finding(urls=(URL, other)), Model([link(), link(other, supports=False)]))
    assert r.findings[0]["status"] == "verified" and r.findings[0]["source_urls"] == [URL]


@pytest.mark.parametrize("quote", ["won a national safety award", "JCI"], ids=["invented", "short"])
def test_bad_quote_does_not_count(quote):
    r = check(finding(), Model([link(quote=quote)]))
    assert r.findings[0]["status"] == "not_found" and r.findings[0]["source_urls"] == [] and r.downgraded == {0}
    assert r.findings[0]["detail"] == "The cited pages did not confirm this."


@pytest.mark.parametrize("publisher", ["clinic", "blog?"])
def test_clinic_only_or_unknown_source_cannot_verify(publisher):
    r = check(finding(), Model([link(publisher=publisher)]))
    assert r.findings[0]["status"] == "not_found" and "only the clinic" in r.findings[0]["detail"].lower()


def test_clinic_source_can_still_support_a_concern():
    f = finding("pricing", "concern", severity="medium")
    assert check(f, Model([link(publisher="clinic")])).findings == [f]


def test_downgraded_concern_loses_its_severity():
    r = check(finding("reviews", "concern", severity="low"), Model([link(supports=False)]))
    assert "severity" not in r.findings[0]


def test_official_domain_overrides_the_model():
    url = "https://shgmturizmdb.saglik.gov.tr/x"
    r = check(finding(urls=(url,)), Model([link(url, publisher="clinic")]))
    assert r.findings[0]["status"] == "verified"


@pytest.mark.parametrize("url", ["https://saglik.gov.tr.example.com/x", "https://clinic.govind.com/x",
                                 "https://notisaps.org/x", "https://gov.example.com/"])
def test_lookalike_hosts_are_not_official(url):
    assert not verify.is_official(url)


@pytest.mark.parametrize("url", ["https://www.saglik.gov.tr/x", "https://isaps.org/members", "https://cdc.gov"])
def test_real_official_hosts(url):
    assert verify.is_official(url)


@pytest.mark.parametrize("model,pages", [(Model(), Pages(broken=True)), (Model("sure, looks fine"), Pages())],
                         ids=["unreadable", "bad reply"])
def test_failure_keeps_finding_unchecked(model, pages):
    r = check(finding(), model, pages)
    assert r.findings[0]["status"] == "verified" and r.findings[0]["source_urls"] == [URL]
    assert "not double-checked" in r.findings[0]["detail"].lower() and r.unchecked == {0}


def test_reply_wrapped_in_think_block_is_read():
    reply = "<think>{hm}</think>\n" + json.dumps({"links": [link()]})
    assert check(finding(), Model(reply)).findings[0]["status"] == "verified"


def test_url_not_cited_is_ignored():
    r = check(finding(), Model([link(), link("https://extra.example")]))
    assert r.findings[0]["source_urls"] == [URL]


def test_long_page_is_read_further():
    pages = Pages()
    check(finding(), Model([link()]), pages)
    assert pages.max_chars == [12_000]


def test_not_found_findings_are_not_sent():
    model = Model()
    r = check(finding(status="not_found", urls=()), model)
    assert model.calls == 0 and r.unchecked == set()


# --- wired into the agent ---

A, B = "https://registry.example/a", "https://registry.example/b"
SUMMARY = "Some claims could not be confirmed on the cited pages. See each check below."


class Script:
    def __init__(self, *findings):
        args = {"clinic_name": "X", "procedure": "Rhinoplasty", "summary": "model summary", "findings": list(findings)}
        calls = [("web_search", {"query": "q"}), ("submit_report", args)]
        self.replies = iter([NS(choices=[NS(message=NS(content="", tool_calls=[
            NS(id=n, function=NS(name=n, arguments=json.dumps(a)))]))],
            usage=NS(prompt_tokens=100, completion_tokens=20)) for n, a in calls])
        self.chat = NS(completions=NS(create=lambda **kw: next(self.replies)))


class Search:
    def search(self, query, include_domains=None):
        return [{"url": u, "title": "t", "content": "c"} for u in (A, B)]


def fake_check(seen, downgrade=(), unchecked=(), trim=False):
    def run(findings, clinic, surgeon, client, model, tavily):
        seen.extend(f["check"] for f in findings)
        out, down, skip = [], set(), set()
        for i, f in enumerate(findings):
            if f["check"] in downgrade:
                down.add(i)
                f = {"check": f["check"], "status": "not_found", "detail": "no", "source_urls": []}
            elif f["check"] in unchecked:
                skip.add(i)
            elif trim:
                f = {**f, "source_urls": f["source_urls"][:1]}
            out.append(f)
        return verify.Checked(out, skip, down, 7, 3)
    return run


def investigate(monkeypatch, checks=("accreditation", "pricing"), store=None, **kw):
    seen = []
    monkeypatch.setattr(verify, "check_findings", fake_check(seen, **kw))
    store = store or Store(":memory:")
    findings = [finding(c, urls=(A, B)) for c in checks]
    r = agent.run("X", "Rhinoplasty", client=Script(*findings), tavily=Search(), store=store)
    assert r.error is None
    return r, store, seen


def status_of(r, check):
    return [f["status"] for f in r.report["findings"] if f["check"] == check]


def test_downgraded_claim_lowers_the_score(monkeypatch):
    base = investigate(monkeypatch)[0]
    r = investigate(monkeypatch, downgrade={"accreditation"})[0]
    assert status_of(r, "accreditation") == ["not_found"] and r.risk["points"] == base.risk["points"] - 10


def test_unconfirmed_no_news_claim_costs_nothing(monkeypatch):
    base = investigate(monkeypatch, checks=("malpractice_news",))[0]
    r = investigate(monkeypatch, checks=("malpractice_news",), downgrade={"malpractice_news"})[0]
    assert r.risk["points"] == base.risk["points"]


def test_summary_is_replaced_after_a_downgrade(monkeypatch):
    assert investigate(monkeypatch)[0].report["summary"] == "model summary"
    assert investigate(monkeypatch, downgrade={"pricing"})[0].report["summary"] == SUMMARY


def test_downgraded_and_unchecked_findings_are_not_cached(monkeypatch):
    _, store, _ = investigate(monkeypatch, downgrade={"accreditation"}, unchecked={"pricing"})
    cached = {f["check"] for f in store.fresh_findings("X", "Rhinoplasty")}
    assert not cached & {"accreditation", "pricing"}


def test_checked_links_are_what_gets_cached(monkeypatch):
    _, store, _ = investigate(monkeypatch, trim=True)
    assert [f["source_urls"] for f in store.fresh_findings("X", "Rhinoplasty")] == [[A], [A]]


def test_registry_and_cached_findings_are_not_rechecked(monkeypatch):
    _, store, first = investigate(monkeypatch, checks=("accreditation",))
    assert first == ["accreditation"]  # never the code-made surgeon note
    _, _, second = investigate(monkeypatch, checks=("accreditation", "pricing"), store=store)
    assert second == ["pricing"]


def test_checker_tokens_are_counted(monkeypatch):
    r = investigate(monkeypatch)[0]
    assert (r.prompt_tokens, r.completion_tokens) == (207, 43)


def test_checker_crash_does_not_lose_the_report(monkeypatch):
    def boom(*a):
        raise RuntimeError("down")
    monkeypatch.setattr(verify, "check_findings", boom)
    store = Store(":memory:")
    r = agent.run("X", "Rhinoplasty", client=Script(finding(urls=(A,))), tavily=Search(), store=store)
    assert r.report and status_of(r, "accreditation") == ["verified"]
    assert store.fresh_findings("X", "Rhinoplasty") == []


# --- review fixes ---

@pytest.mark.parametrize("url,publisher", [
    ("https://www.acibadem.com.tr/jci", "independent"),       # the clinic's own site, mislabelled
    ("https://saglik.gov.tr.example.com/x", "official"),      # look-alike host, mislabelled
])
def test_model_label_cannot_get_past_the_strict_rule(url, publisher):
    r = check_findings([finding(urls=(url,))], "Acibadem Maslak Hospital", "",
                       Model([link(url, publisher=publisher)]), "m", Pages())
    assert r.findings[0]["status"] == "not_found"


def test_markdown_in_the_page_does_not_break_the_quote():
    page = "The hospital **holds** [JCI accreditation](https://x.example) since 2010."
    assert check(finding(), Model([link()]), Pages(page)).findings[0]["status"] == "verified"


def test_page_missing_from_the_reply_is_unchecked_not_removed():
    r = check(finding(), Model([]))
    assert r.findings[0]["status"] == "verified" and r.unchecked == {0}


def test_unconfirmed_no_news_claim_keeps_the_summary(monkeypatch):
    r = investigate(monkeypatch, checks=("malpractice_news",), downgrade={"malpractice_news"})[0]
    assert r.report["summary"] == "model summary"


def test_checker_crash_marks_findings_unchecked(monkeypatch):
    def boom(*a):
        raise RuntimeError("down")
    monkeypatch.setattr(verify, "check_findings", boom)
    r = agent.run("X", "Rhinoplasty", client=Script(finding(urls=(A,))), tavily=Search(), store=Store(":memory:"))
    detail = next(f["detail"] for f in r.report["findings"] if f["check"] == "accreditation")
    assert "not double-checked" in detail.lower()


def test_made_up_link_claim_is_not_cached_as_a_miss(monkeypatch):
    store = Store(":memory:")
    script = Script(finding(urls=("https://made-up.example",)))
    args = script.replies
    replies = list(args)
    script.chat = NS(completions=NS(create=lambda **kw: replies.pop(0) if len(replies) > 1 else replies[0]))
    agent.run("X", "Rhinoplasty", client=script, tavily=Search(), store=store)
    assert [f for f in store.fresh_findings("X", "Rhinoplasty") if f["check"] == "accreditation"] == []
