"""Balanced score with Google ratings (offline: fake HTTP and fake model)."""
import json
from types import SimpleNamespace as NS

import pytest

from clinicguard import agent, google_reviews
from clinicguard.advisor import explain_score
from clinicguard.scoring import score
from clinicguard.store import Store

real_lookup = google_reviews.lookup  # conftest switches the network lookup off via the empty key


def f(check, status="verified", **kw):
    return {"check": check, "status": status, "detail": "d", "source_urls": ["https://a.example"], **kw}


GOOD = [f("surgeon_credentials"), f("clinic_license")]
WEAK = GOOD + [f("accreditation", "not_found"), f("reviews", "concern", severity="medium")]  # 65


def report(findings, rating=None, count=200):
    r = {"findings": findings}
    if rating is not None:
        r["google"] = {"rating": rating, "count": count, "url": "https://maps.google.com/x"}
    return r


@pytest.mark.parametrize("findings,rating,points,light", [
    (GOOD, 4.8, 97, "green"), (GOOD, 3.0, 67, "yellow"), (GOOD, 2.0, 40, "red"), (GOOD, 1.0, 0, "red"),
    (WEAK, 4.8, 65, "yellow"), (WEAK, 2.0, 36, "red"),
])
def test_approved_examples(findings, rating, points, light):
    risk = score(report(findings, rating))
    assert (risk["points"], risk["light"]) == (points, light)


def test_fifty_reviews_is_the_cut_off():
    assert score(report(GOOD, 1.0, 49))["points"] == 100
    assert score(report(GOOD, 1.0, 50))["points"] == 0


@pytest.mark.parametrize("missing", ["surgeon_credentials", "clinic_license"])
def test_no_green_without_licence_and_surgeon(missing):
    findings = [f(c, "not_found" if c == missing else "verified") for c in ("surgeon_credentials", "clinic_license")]
    risk = score(report(findings, 5.0))
    assert (risk["points"], risk["light"]) == (75, "yellow")


def test_breakdown_explains_the_rating():
    why = explain_score(report(GOOD, 3.0))
    d = why["deductions"][0]
    assert (d["check"], d["penalty"]) == ("google_reviews", 33) and "3.0" in d["detail"]
    assert explain_score(report(GOOD, 5.0))["deductions"] == []


# --- finding the right place on Google ---

def places(*names, rating=4.2, count=300):
    body = {"places": [{"displayName": {"text": n}, "rating": rating, "userRatingCount": count,
                        "googleMapsUri": "https://maps.google.com/" + str(i)} for i, n in enumerate(names)]}
    seen = []

    def post(url, **kw):
        seen.append((url, kw))
        return NS(raise_for_status=lambda: None, json=lambda: body)
    return post, seen


def test_lookup_returns_the_matching_place():
    post, seen = places("Acıbadem Maslak Hastanesi", "Some Other Clinic")
    got = real_lookup("Acibadem Maslak Hospital", "Istanbul, Turkey", key="k", post=post)
    assert got == {"rating": 4.2, "count": 300, "url": "https://maps.google.com/0"}
    url, kw = seen[0]
    assert url == "https://places.googleapis.com/v1/places:searchText" and kw["headers"]["X-Goog-Api-Key"] == "k"


@pytest.mark.parametrize("names", [("Different Hospital",), ("Acibadem Maslak", "Acibadem Maslak Dental"), ()],
                         ids=["wrong place", "ambiguous", "nothing"])
def test_lookup_never_guesses(names):
    assert real_lookup("Acibadem Maslak Hospital", "Istanbul", key="k", post=places(*names)[0]) is None


def test_lookup_without_key_or_on_error_is_none():
    def boom(*a, **k):
        raise RuntimeError("down")
    assert real_lookup("Acibadem Maslak", key="", post=boom) is None
    assert real_lookup("Acibadem Maslak", key="k", post=boom) is None


# --- in the agent ---

class Script:
    def __init__(self, **extra):
        args = {"clinic_name": "Acibadem Maslak", "procedure": "p", "summary": "s",
                "findings": [f(c, source_urls=["https://a.example"]) for c in (
                    "surgeon_credentials", "clinic_license", "accreditation", "malpractice_news", "pricing")], **extra}
        calls = [("web_search", {"query": "q"}), ("submit_report", args)]
        replies = iter([NS(choices=[NS(message=NS(content="", tool_calls=[
            NS(id=n, function=NS(name=n, arguments=json.dumps(a)))]))], usage=None) for n, a in calls])
        self.chat = NS(completions=NS(create=lambda **kw: next(replies)))


class Search:
    def search(self, query, include_domains=None):
        return [{"url": "https://a.example", "title": "t", "content": "c"}]


def test_rating_counts_but_is_not_stored(monkeypatch):
    monkeypatch.setattr(google_reviews, "lookup",
                        lambda *a, **k: {"rating": 2.0, "count": 90, "url": "https://maps.google.com/x"})
    store = Store(":memory:")
    r = agent.run("Acibadem Maslak", "p", client=Script(), tavily=Search(), store=store, surgeon="Jane Doe")
    assert r.report["google"]["rating"] == 2.0 and r.risk["light"] == "red"
    assert "google" not in store.latest_report("Acibadem Maslak, Dr. Jane Doe", "p")


def test_model_cannot_supply_its_own_rating():
    client = Script(google={"rating": 5.0, "count": 999, "url": "x"})
    r = agent.run("Acibadem Maslak", "p", client=client, tavily=Search(), use_cache=False, surgeon="Jane Doe")
    assert "google" not in r.report


def test_ui_shows_the_rating_with_its_source(tmp_path, monkeypatch):
    from test_samples import SAMPLE, _app
    sample = json.loads(json.dumps(SAMPLE))
    sample["report"]["google"] = {"rating": 2.0, "count": 12, "url": "https://maps.google.com/x"}
    (tmp_path / "s.json").write_text(json.dumps(sample), encoding="utf-8")
    at = _app(tmp_path, monkeypatch)
    at.run()
    next(b for b in at.button if "sample" in (b.label + str(b.key)).lower()).click().run()
    assert not at.exception
    page = " ".join(m.value for m in at.markdown)
    assert "[2.0 stars from 12 reviews on Google Maps · too few reviews to count](https://maps.google.com/x)" in page
