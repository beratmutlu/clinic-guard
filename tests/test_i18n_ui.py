"""Six UI languages, a pick-only language menu, no auto-scrolling chat box, and the vertical progress list."""
import json
import re
from pathlib import Path

from clinicguard.i18n import LANGS, TABLES, TR, translate

APP = str(Path(__file__).resolve().parents[1] / "app.py")
PH = re.compile(r"\{[a-z_]+\}")
TAG = re.compile(r"</?[a-z]+[^>]*>")


def test_exactly_the_six_chosen_languages():
    assert list(LANGS) == ["en", "de", "tr", "ru", "es", "zh"]


def test_every_language_translates_every_string_and_keeps_placeholders():
    for code in ("de", "ru", "es", "zh"):
        table = TABLES[code]
        missing = [k for k in TR if k not in table]
        assert not missing, (code, missing[:5])
        for k, v in table.items():
            assert sorted(PH.findall(k)) == sorted(PH.findall(v)), (code, k)
            assert sorted(TAG.findall(k)) == sorted(TAG.findall(v)), (code, k)
    assert translate("{n} verified", "de", n=3) == "3 verifiziert"
    assert translate("Unknown text", "zh") == "Unknown text"  # falls back to English


def _app(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    from clinicguard import config, samples
    monkeypatch.setattr(samples, "SAMPLES_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("CLINICGUARD_AUTO_REGISTRY", "0")
    monkeypatch.delenv("CLINICGUARD_PASSWORD", raising=False)
    return AppTest.from_file(APP, default_timeout=30)


def test_language_is_picked_from_a_list_not_typed(tmp_path, monkeypatch):
    at = _app(tmp_path, monkeypatch).run()
    assert not at.exception
    assert all(s.key != "lang" for s in at.selectbox)  # no searchable box for the language
    lang = at.radio(key="lang")
    assert lang.options == list(LANGS.values())
    lang.set_value("de").run()
    assert any("So funktioniert es" in m.value for m in at.markdown)


def test_report_page_has_no_chat_input_so_it_does_not_jump_to_the_bottom(tmp_path, monkeypatch):
    from clinicguard.samples import as_result
    sample = json.loads((Path(__file__).resolve().parents[1] / "clinicguard" / "sample_reports" /
                         "acibadem-maslak-rhinoplasty.json").read_text(encoding="utf-8"))
    monkeypatch.setenv("NEBIUS_API_KEY", "test-key")
    monkeypatch.setenv("NEBIUS_BASE_URL", "https://example.invalid/v1/")
    monkeypatch.setenv("NEBIUS_MODEL", "test-model")
    at = _app(tmp_path, monkeypatch)
    at.session_state["result"] = as_result(sample)
    at.session_state["query"] = {"name": "A", "location": "", "procedure": "Rhinoplasty", "provider": "nebius",
                                 "sample": "2026-12-02"}
    at.session_state["chat"] = []
    at.run()
    assert not at.exception and len(at.chat_input) == 0
    assert at.text_input(key="adv_q") is not None


def test_progress_list_marks_done_active_and_waiting():
    src = Path(APP).read_text(encoding="utf-8")
    body = src[src.index("def steps_html"):src.index("def run_check(")]
    ns = {"STEPS": [("cache", "Saved evidence"), ("search", "Searching sources"), ("read", "Reading primary sources"),
                    ("score", "Scoring"), ("registry", "Government registry")],
          "esc": lambda s: s, "t": lambda s, **v: s.format(**v) if v else s}
    exec(body, ns)
    html = ns["steps_html"]({"done": {"cache"}, "active": "search", "searches": 2, "reads": 0, "cached": "",
                             "registry": False})
    assert "<li class='done'><span class='cg-dot'>✓</span>Saved evidence" in html
    assert "<li class='active'><span class='cg-dot'><i class='cg-spin'></i></span>Searching sources" in html
    assert "<li class='todo'><span class='cg-dot'></span>Reading primary sources" in html
    assert "Government registry" not in html  # hidden unless the registry answered
