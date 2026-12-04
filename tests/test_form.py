"""Search form: separate clinic and surgeon fields, city picks the country, and the no-match state (offline)."""
import json
from pathlib import Path
from types import SimpleNamespace as NS

from clinicguard import agent
from clinicguard.advisor import is_unmatched
from clinicguard.places import country_for

APP = str(Path(__file__).resolve().parents[1] / "app.py")
URL = "https://registry.example/a"


def test_city_picks_country():
    assert country_for("İstanbul") == country_for("istanbul ") == "Turkey"
    assert country_for("Warszawa") == "Poland" and country_for("Mexico City") == "Mexico"
    assert country_for("Atlantis") is None and country_for("") is None


def test_surgeon_field_gets_a_title_only_when_missing():
    assert agent.as_surgeon("Abdullah Etöz") == "Dr. Abdullah Etöz"
    assert agent.as_surgeon("Op. Dr. Ayşe X") == "Op. Dr. Ayşe X" and agent.as_surgeon("  ") == ""
    assert agent.as_surgeon("Mr. John Smith") == "Mr. John Smith"  # UK surgeons: no "Dr. Mr."


def test_courtesy_title_still_counts_as_a_named_surgeon(monkeypatch, tmp_path):
    r, prompt = run(monkeypatch, tmp_path, "Harley Clinic", "Mr. John Smith")
    assert "Surgeon: Mr. John Smith" in prompt
    assert [f["status"] for f in r.report["findings"] if f["check"] == "surgeon_credentials"] == ["verified"]


class Client:
    """Fake model: one search, then a report that verifies every check it is asked about."""
    def __init__(self):
        self.prompts = []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **kw):
        msgs = kw["messages"]
        self.prompts.append(msgs[1]["content"])
        if msgs[-1]["role"] == "user":
            call = NS(id="1", function=NS(name="web_search", arguments=json.dumps({"query": "q"})))
        else:
            findings = [{"check": c, "status": "verified", "detail": "d", "source_urls": [URL]}
                        for c in ("surgeon_credentials", "clinic_license", "accreditation", "pricing")]
            call = NS(id="2", function=NS(name="submit_report", arguments=json.dumps(
                {"clinic_name": "X", "procedure": "Rhinoplasty", "summary": "s", "findings": findings})))
        return NS(choices=[NS(message=NS(content="", tool_calls=[call]))], usage=NS(prompt_tokens=1, completion_tokens=1))


class Tavily:
    def search(self, query, include_domains=None):
        return [{"url": URL, "title": "t", "content": "c"}]

    def extract(self, urls):
        return [{"url": u, "content": "p"} for u in urls]


def run(monkeypatch, tmp_path, clinic, surgeon):
    from clinicguard import config
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setattr(agent, "_registry_hits", lambda *a, **k: [])
    client = Client()
    r = agent.run(clinic, "Rhinoplasty", client=client, tavily=Tavily(), surgeon=surgeon)
    return r, client.prompts[0]


def test_clinic_and_surgeon_together(monkeypatch, tmp_path):
    r, prompt = run(monkeypatch, tmp_path, "Acibadem Maslak", "Abdullah Etöz")
    assert "Clinic: Acibadem Maslak\nSurgeon: Dr. Abdullah Etöz" in prompt
    surgeon = [f for f in r.report["findings"] if f["check"] == "surgeon_credentials"]
    assert surgeon and surgeon[0]["status"] == "verified"  # a named surgeon is researched, not set to not_found


def test_surgeon_alone_and_clinic_alone(monkeypatch, tmp_path):
    _, prompt = run(monkeypatch, tmp_path, "", "Abdullah Etöz")
    assert "Clinic: not given\nSurgeon: Dr. Abdullah Etöz" in prompt
    r, prompt = run(monkeypatch, tmp_path, "Memorial Sisli", "")
    assert "Clinic / surgeon: Memorial Sisli" in prompt
    assert [f["status"] for f in r.report["findings"] if f["check"] == "surgeon_credentials"] == ["not_found"]


def test_is_unmatched():
    assert is_unmatched({"findings": [{"check": "reviews", "status": "not_found"}]})
    assert not is_unmatched({"findings": [{"check": "reviews", "status": "concern", "severity": "low"}]})


def _app(tmp_path, monkeypatch, result=None):
    from streamlit.testing.v1 import AppTest

    from clinicguard import config, samples
    monkeypatch.setattr(samples, "SAMPLES_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("CLINICGUARD_AUTO_REGISTRY", "0")
    monkeypatch.delenv("CLINICGUARD_PASSWORD", raising=False)
    calls = []

    def fake_run(target, procedure, provider_name="nebius", on_event=None, client=None, tavily=None,
                 use_cache=True, store=None, location="", surgeon=""):
        calls.append((target, surgeon))
        return result or agent.RunResult(provider="b", model="m", error="stop")
    monkeypatch.setattr(agent, "run", fake_run)
    return AppTest.from_file(APP, default_timeout=30), calls


def test_form_city_enter_selects_country_and_needs_clinic_and_surgeon(tmp_path, monkeypatch):
    at, calls = _app(tmp_path, monkeypatch)
    at.run()
    at.selectbox(key="w_country_en").select("Other").run()
    at.text_input(key="f_city").input("Antalya").run()
    assert at.selectbox(key="w_country_en").value == "Turkey"
    at.button(key="run").click().run()
    assert any("Enter both the clinic and the surgeon" in w.value for w in at.warning) and calls == []
    at.text_input(key="f_surgeon").input("Abdullah Etöz").run()
    at.button(key="run").click().run()  # a surgeon's name alone is not enough
    assert any("Enter both" in w.value for w in at.warning) and calls == []
    at.text_input(key="f_surgeon").input("").run()
    at.text_input(key="f_name").input("Acibadem Maslak").run()
    at.button(key="run").click().run()  # nor a clinic alone
    assert any("Enter both" in w.value for w in at.warning) and calls == []
    at.text_input(key="f_surgeon").input("Abdullah Etöz").run()
    assert at.selectbox(key="w_title_en").options[:4] == ["Dr.", "Prof. Dr.", "Assoc. Prof. Dr.", "Asst. Prof. Dr."]
    at.selectbox(key="w_title_en").select("Op. Dr.").run()
    at.button(key="run").click().run()
    assert not at.exception and calls == [("Acibadem Maslak", "Op. Dr. Abdullah Etöz")]


def test_titles_are_shown_in_the_ui_language(tmp_path, monkeypatch):
    shown = {"en": "Assoc. Prof. Dr.", "tr": "Doç. Dr.", "de": "Assoz. Prof. Dr.", "ru": "Доцент",
             "es": "Prof. Titular Dr.", "zh": "副教授"}
    for code, label in shown.items():  # a fresh page per language (AppTest cannot re-send a relabelled box)
        at, _ = _app(tmp_path, monkeypatch)
        at.session_state["lang"] = code
        at.session_state["f_title"] = "Assoc. Prof. Dr."  # a title picked before switching language
        at.run()
        box = at.selectbox(key=f"w_title_{code}")
        assert box.options[2] == label and at.session_state[f"w_title_{code}"] == "Assoc. Prof. Dr.", code
        if code == "zh":
            assert not any(o.startswith(("Doç", "Dr. Öğr")) for o in box.options)


def test_the_agent_gets_one_spelling_whatever_the_language(tmp_path, monkeypatch):
    at, calls = _app(tmp_path, monkeypatch)
    at.session_state["lang"] = "en"
    at.run()
    at.selectbox(key="w_title_en").select("Assoc. Prof. Dr.").run()
    at.text_input(key="f_name").input("Acibadem Maslak").run()
    at.text_input(key="f_surgeon").input("Ayşe Kaya").run()
    at.button(key="run").click().run()
    assert calls == [("Acibadem Maslak", "Assoc. Prof. Dr. Ayşe Kaya")]


def test_title_typed_into_the_name_wins_and_shared_links_split_it(tmp_path, monkeypatch):
    at, calls = _app(tmp_path, monkeypatch)
    at.query_params.update(clinic="Acibadem Maslak", surgeon="Prof. Dr. Ayşe Kaya")  # links keep any spelling
    at.run()
    assert at.selectbox(key="w_title_en").value == "Prof. Dr." and at.text_input(key="f_surgeon").value == "Ayşe Kaya"
    at.text_input(key="f_surgeon").input("Doç. Dr. Ayşe Kaya").run()
    at.button(key="run").click().run()
    assert calls == [("Acibadem Maslak", "Doç. Dr. Ayşe Kaya")]


def test_no_match_shows_not_found_instead_of_a_score(tmp_path, monkeypatch):
    nothing = agent.RunResult(provider="b", model="m", report={
        "clinic_name": "Nowhere Clinic", "procedure": "Rhinoplasty", "summary": "",
        "findings": [{"check": "clinic_license", "status": "not_found", "detail": "", "source_urls": []}]},
        risk={"light": "red", "points": 40, "reasons": []})
    at, _ = _app(tmp_path, monkeypatch, result=nothing)
    at.run()
    at.text_input(key="f_name").input("Nowhere Clinic").run()
    at.text_input(key="f_surgeon").input("Jane Doe").run()
    at.button(key="run").click().run()
    page = " ".join(m.value for m in at.markdown)
    assert not at.exception and "No match found" in page and "40" not in page.split("No match found")[1][:200]
