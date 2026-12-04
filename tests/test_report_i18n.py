"""Finished reports are shown in the UI language: free text translated once, names/URLs/score untouched."""
import json
from pathlib import Path
from types import SimpleNamespace as NS

from clinicguard import report_i18n
from clinicguard.report_i18n import translate_report  # the real function (conftest stubs it for app tests)

APP = str(Path(__file__).resolve().parents[1] / "app.py")
REPORT = {"clinic_name": "Acibadem Maslak", "summary": "Licensed hospital.", "questions_to_ask": ["Who operates?"],
          "findings": [{"check": "clinic_license", "status": "verified", "detail": "Listed by the Ministry.",
                        "source_urls": ["https://saglik.gov.tr/x"]},
                       {"check": "reviews", "status": "concern", "severity": "low", "detail": "Two complaints.",
                        "source_urls": ["https://sikayetvar.com/y"]}]}
TR = {"summary": "Lisanslı hastane.", "details": ["Bakanlık listesinde.", "İki şikâyet."],
      "questions": ["Kim ameliyat edecek?"]}


class Client:
    def __init__(self, reply):
        self.calls, self.reply = 0, reply
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **kw):
        self.calls += 1
        return NS(choices=[NS(message=NS(content=self.reply))])


def test_translates_free_text_once_and_keeps_everything_else(tmp_path):
    db = str(tmp_path / "t.db")
    client = Client("<think>ok</think>```json\n" + json.dumps(TR, ensure_ascii=False) + "\n```")
    out = translate_report(REPORT, "tr", "nebius", client=client, db_path=db)
    assert out["summary"] == "Lisanslı hastane." and out["questions_to_ask"] == ["Kim ameliyat edecek?"]
    assert [f["detail"] for f in out["findings"]] == TR["details"]
    assert [(f["check"], f["status"], f["source_urls"]) for f in out["findings"]] == \
        [(f["check"], f["status"], f["source_urls"]) for f in REPORT["findings"]]
    assert out["clinic_name"] == "Acibadem Maslak" and REPORT["summary"] == "Licensed hospital."  # no mutation
    again = translate_report(REPORT, "tr", "nebius", client=client, db_path=db)
    assert again == out and client.calls == 1  # second time from SQLite


def test_english_and_bad_replies_fall_back_to_the_original(tmp_path):
    db = str(tmp_path / "t.db")
    assert translate_report(REPORT, "en", "nebius", client=Client("x"), db_path=db) is REPORT
    short = dict(TR, details=["only one"])
    for reply in ("not json", json.dumps(short)):
        assert translate_report(REPORT, "de", "nebius", client=Client(reply), db_path=db) is REPORT

    class Broken:
        chat = NS(completions=NS(create=lambda **k: (_ for _ in ()).throw(RuntimeError("down"))))
    assert translate_report(REPORT, "zh", "nebius", client=Broken(), db_path=db) is REPORT


def test_report_page_shows_the_translation(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    from clinicguard import agent, config, samples
    monkeypatch.setattr(samples, "SAMPLES_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.delenv("CLINICGUARD_PASSWORD", raising=False)
    monkeypatch.setattr(report_i18n, "translate_report",
                        lambda r, lang, *a, **k: dict(r, summary=f"[{lang}] {r['summary']}"))
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["lang"] = "de"
    at.session_state["result"] = agent.RunResult(provider="b", model="m", report=REPORT,
                                                 risk={"light": "green", "points": 90, "reasons": []})
    at.session_state["query"] = {"name": "A", "location": "", "procedure": "Rhinoplasty", "provider": "nebius",
                                 "sample": False}
    at.session_state["chat"] = []
    at.run()
    page = " ".join(m.value for m in at.markdown)
    assert not at.exception and "[de] Licensed hospital." in page
    assert any("Automatisch aus dem englischen Bericht übersetzt" in c.value for c in at.caption)
