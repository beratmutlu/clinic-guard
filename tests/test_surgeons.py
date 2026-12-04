"""Same-name surgeons at one clinic: list them, let the patient pick, then check only the chosen one."""
import json
from pathlib import Path
from types import SimpleNamespace as NS

from clinicguard import agent, surgeons
from clinicguard.surgeons import bare_name, find_candidates, full_name  # real functions (conftest stubs the app's)

APP = str(Path(__file__).resolve().parents[1] / "app.py")
A, B = "https://acibadem.com.tr/doktor/ayse-kaya", "https://acibadem.com.tr/doktor/ayse-kaya-2"


class Tavily:
    def search(self, query, max_results=5, include_domains=None):
        return [{"url": A, "title": "Op. Dr. Ayşe Kaya", "content": "Plastic surgery, Maslak"},
                {"url": B, "title": "Uzm. Dr. Ayşe Kaya", "content": "Dermatology, Altunizade"}]


class Client:
    def __init__(self, cands):
        self.reply = json.dumps({"candidates": cands}, ensure_ascii=False)
        self.chat = NS(completions=NS(create=lambda **k: NS(choices=[NS(message=NS(content=self.reply))])))


def test_bare_name_and_full_name():
    assert bare_name("Op. Dr. Ayşe Kaya (Plastic surgery)") == "Ayşe Kaya" == bare_name("Doç. Dr. Ayşe Kaya")
    assert full_name({"name": "Ayşe Kaya", "title": "Op. Dr.", "specialty": "Plastic surgery"}) == \
        "Op. Dr. Ayşe Kaya (Plastic surgery)"
    assert full_name({"name": "Ayşe Kaya", "title": "", "specialty": ""}, "Prof. Dr.") == "Prof. Dr. Ayşe Kaya"


def test_candidates_need_a_returned_page_and_the_same_surname():
    cands = [{"name": "Op. Dr. Ayşe Kaya", "title": "Op. Dr.", "specialty": "Plastic surgery", "url": A},
             {"name": "Ayşe Kaya", "title": "Uzm. Dr.", "specialty": "Dermatology", "url": B},
             {"name": "Ayşe Kaya", "title": "Op. Dr.", "specialty": "Plastic surgery", "url": A},  # duplicate
             {"name": "Ayşe Kaya", "specialty": "ENT", "url": "https://invented.example"},  # not retrieved
             {"name": "Mehmet Öz", "specialty": "Cardiology", "url": A}]  # other surname
    got = find_candidates("Acibadem", "Op. Dr. Ayşe Kaya", "Istanbul", "nebius", client=Client(cands), tavily=Tavily())
    assert [(c["name"], c["specialty"]) for c in got] == [("Ayşe Kaya", "Plastic surgery"), ("Ayşe Kaya", "Dermatology")]


def test_failures_skip_the_picker():
    class Down:
        def search(self, *a, **k):
            raise RuntimeError("down")
    assert find_candidates("Acibadem", "Ayşe Kaya", "", "nebius", client=Client([]), tavily=Down()) == []
    assert find_candidates("", "Ayşe Kaya", "", "nebius", client=Client([]), tavily=Tavily()) == []


def _app(tmp_path, monkeypatch, cands):
    from streamlit.testing.v1 import AppTest

    from clinicguard import config, samples
    monkeypatch.setattr(samples, "SAMPLES_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.delenv("CLINICGUARD_PASSWORD", raising=False)
    monkeypatch.setattr(surgeons, "find_candidates", lambda *a, **k: cands)
    calls = []
    def fake_run(target, procedure, provider_name="nebius", on_event=None, client=None, tavily=None,
                 use_cache=True, store=None, location="", surgeon=""):
        calls.append((target, surgeon))
        return agent.RunResult(provider="b", model="m", error="stop")
    monkeypatch.setattr(agent, "run", fake_run)
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.text_input(key="f_name").input("Acibadem").run()
    at.text_input(key="f_surgeon").input("Ayşe Kaya").run()
    return at, calls


TWO = [{"name": "Ayşe Kaya", "title": "Op. Dr.", "specialty": "Plastic surgery", "where": "Maslak", "url": A},
       {"name": "Ayşe Kaya", "title": "Uzm. Dr.", "specialty": "Dermatology", "where": "Altunizade", "url": B}]


def test_two_matches_wait_for_the_patient_then_check_the_chosen_one(tmp_path, monkeypatch):
    at, calls = _app(tmp_path, monkeypatch, TWO)
    at.button(key="run").click().run()
    page = " ".join(m.value for m in at.markdown)
    assert not at.exception and calls == [] and "We found 2 doctors" in page and "Dermatology" in page
    at.button(key="pick-1").click().run()
    assert calls == [("Acibadem", "Uzm. Dr. Ayşe Kaya (Dermatology)")]
    assert at.text_input(key="f_surgeon").value == "Ayşe Kaya" and at.session_state["f_title"] == "Uzm. Dr."


def test_none_of_these_checks_the_typed_name_and_one_match_runs_at_once(tmp_path, monkeypatch):
    at, calls = _app(tmp_path, monkeypatch, TWO)
    at.button(key="run").click().run()
    at.button(key="pick-none").click().run()
    assert calls == [("Acibadem", "Dr. Ayşe Kaya")]
    at, calls = _app(tmp_path, monkeypatch, TWO[:1])
    at.button(key="run").click().run()
    assert calls == [("Acibadem", "Dr. Ayşe Kaya")]  # a single match needs no question
