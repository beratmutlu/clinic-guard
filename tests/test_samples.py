"""Offline tests for demo-mode samples and a smoke test of the web UI."""
import json
from pathlib import Path

from clinicguard.samples import as_result, load_samples

SAMPLE = {"query": {"name": "A Clinic", "location": "Istanbul, Turkey", "procedure": "Rhinoplasty"},
          "report": {"clinic_name": "A Clinic", "procedure": "Rhinoplasty", "summary": "s",
                     "findings": [{"check": "clinic_license", "status": "verified", "detail": "listed",
                                   "source_urls": ["https://shgmturizmdb.saglik.gov.tr/TR-94834/x.html"]}]},
          "risk": {"light": "yellow", "points": 75, "reasons": []},
          "metrics": {"latency_s": 140, "cost_usd": 1.9, "prompt_tokens": 1000, "completion_tokens": 10,
                      "grounded_ratio": 1.0, "model": "gpt-5.5"}, "recorded": "2026-12-02"}


def test_load_samples_skips_broken_files(tmp_path):
    (tmp_path / "good.json").write_text(json.dumps(SAMPLE), encoding="utf-8")
    (tmp_path / "bad.json").write_text("{not json", encoding="utf-8")
    (tmp_path / "partial.json").write_text(json.dumps({"report": {}}), encoding="utf-8")
    samples = load_samples(tmp_path)
    assert [s["id"] for s in samples] == ["good"]
    r = as_result(samples[0])
    assert r.risk["points"] == 75 and r.cost_usd == 1.9 and r.model == "gpt-5.5" and r.error is None


def test_ui_landing_example_and_sample(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    from clinicguard import config, samples
    (tmp_path / "s.json").write_text(json.dumps(SAMPLE), encoding="utf-8")
    monkeypatch.setattr(samples, "SAMPLES_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
    assert not at.exception
    assert any("Is this clinic safe?" in m.value for m in at.markdown)
    next(b for b in at.button if b.key and b.key.startswith("ex-")).click().run()
    assert at.text_input(key="f_name").value == "Acibadem Maslak Hospital"
    at.button(key="sample-s").click().run()
    assert not at.exception
    page = " ".join(m.value for m in at.markdown)
    assert "Sample report recorded" in page and "government registry" in page and "saglik.gov.tr" in page
    assert len(at.tabs) == 5  # checks, why, questions, sources, before you book


def test_friendly_errors_and_keyless_advisor(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    from clinicguard import config, samples
    (tmp_path / "s.json").write_text(json.dumps(SAMPLE), encoding="utf-8")
    monkeypatch.setattr(samples, "SAMPLES_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    for k in ("BASELINE_API_KEY", "NEBIUS_API_KEY"):
        monkeypatch.setenv(k, "")
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
    at.button(key="sample-s").click().run()
    assert not at.exception
    assert any("advisor needs a model key" in i.value for i in at.info)  # no chat box without keys
    assert len(at.chat_input) == 0


def _app(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    from clinicguard import config, samples
    monkeypatch.setattr(samples, "SAMPLES_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    return AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30)


def test_shared_link_prefills_form_and_country_note(tmp_path, monkeypatch):
    at = _app(tmp_path, monkeypatch)
    at.query_params.update(clinic="Memorial Sisli", city="Istanbul", country="Turkey", procedure="Facelift")
    at.run()
    assert not at.exception
    assert at.text_input(key="f_name").value == "Memorial Sisli"
    assert at.selectbox(key="w_procedure_en").value == "Facelift"
    assert any("Government registry connected" in m.value for m in at.markdown)
    at.selectbox(key="w_country_en").select("Hungary").run()
    assert any("No government registry connected for Hungary" in m.value for m in at.markdown)


def test_recent_check_reopens_from_saved_evidence(tmp_path, monkeypatch):
    from clinicguard import agent, config
    from clinicguard.store import Store
    Store(str(tmp_path / "t.db")).save("Old Clinic", "Rhinoplasty", {"summary": "x"},
                                       {"light": "green", "points": 90}, [])
    calls = []
    monkeypatch.setattr(agent, "run", lambda target, procedure, *a, **k: calls.append((target, procedure, k))
                        or agent.RunResult(provider="b", model="m", error="stop"))
    at = _app(tmp_path, monkeypatch).run()
    at.button(key="recent-Old Clinic-Rhinoplasty").click().run()
    assert not at.exception
    assert calls and calls[0][:2] == ("Old Clinic", "Rhinoplasty") and calls[0][2]["use_cache"] is True


def test_end_user_page_has_no_model_picker_unless_admin(tmp_path, monkeypatch):
    at = _app(tmp_path, monkeypatch).run()
    assert not at.exception and not any(r.label == "Model" for r in at.radio) and len(at.sidebar) == 0
    page = " ".join(m.value for m in at.markdown)
    assert "How it works" in page and "What the colours mean" in page and "Methodology" in page
    at2 = _app(tmp_path, monkeypatch)
    at2.query_params["admin"] = "1"
    at2.run()
    assert any(r.label == "Model" for r in at2.radio)  # operator settings only behind ?admin=1


def test_palette_contrast_with_white_text():
    def lum(hex_):
        rgb = [int(hex_[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    for colour in ("#1a7f4b", "#8a5a00", "#b42318", "#0b2540", "#1d5a87", "#5f6b7a"):
        assert (1.05) / (lum(colour) + 0.05) >= 4.5, colour  # WCAG AA for white text (G7)


def test_every_input_and_button_is_labelled(tmp_path, monkeypatch):
    """G7: screen readers get a name for every control on the landing page and the report page."""
    (tmp_path / "s.json").write_text(json.dumps(SAMPLE), encoding="utf-8")
    at = _app(tmp_path, monkeypatch).run()
    at.button(key="sample-s").click().run()
    controls = [*at.text_input, *at.selectbox, *at.button, *at.checkbox]
    assert controls and all((c.label or "").strip() for c in controls)


def test_sample_report_shows_suggestion_chips_and_html_download(tmp_path, monkeypatch):
    """G6 UI: three follow-up chips; G3 UI: printable HTML download next to Markdown."""
    (tmp_path / "s.json").write_text(json.dumps(SAMPLE), encoding="utf-8")
    monkeypatch.setenv("NEBIUS_API_KEY", "test-key")  # any non-placeholder value: the advisor UI is enabled
    monkeypatch.setenv("NEBIUS_BASE_URL", "https://example.invalid/v1/")
    monkeypatch.setenv("NEBIUS_MODEL", "test-model")
    at = _app(tmp_path, monkeypatch).run()
    at.button(key="sample-s").click().run()
    assert not at.exception
    chips = [b.label for b in at.button if b.key and b.key.startswith("idea-")]
    assert 1 <= len(chips) <= 3
    assert [d.label for d in at.get("download_button")] == ["⬇ Report (Markdown)", "⬇ Report (HTML, printable)"]


def test_surgeon_practice_note_gets_badge_and_label(tmp_path, monkeypatch):
    """G8 UI: the registry practice note is shown as 'Practice authorisation', never as surgeon credentials."""
    note = {"check": "other", "status": "verified", "source_urls": ["https://shgmturizmdb.saglik.gov.tr/TR-94836/x.html"],
            "detail": "The Ministry of Health lists a private practice under this name. This confirms the "
                      "practice's authorisation, not the surgeon's specialty."}
    sample = json.loads(json.dumps(SAMPLE))
    sample["report"]["findings"].append(note)
    (tmp_path / "s.json").write_text(json.dumps(sample), encoding="utf-8")
    at = _app(tmp_path, monkeypatch).run()
    at.button(key="sample-s").click().run()
    page = " ".join(m.value for m in at.markdown)
    assert "practice authorised" in page and "Practice authorisation" in page
    assert "Surgeon credentials · <span style='font-weight:500'>Verified" not in page


def test_every_ui_string_has_a_turkish_translation():
    """G2: every literal passed to t() in app.py, and every list value shown through t(), is in the TR table."""
    import ast

    from clinicguard.i18n import TR
    tree = ast.parse((Path(__file__).resolve().parents[1] / "app.py").read_text(encoding="utf-8"))
    used = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "t" and node.args:
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                used.add(arg.value)
            elif isinstance(arg, ast.JoinedStr):
                pass  # dynamic keys are checked through the lists below
    import importlib.util
    spec = importlib.util.spec_from_file_location("labels", Path(__file__).resolve().parents[1] / "app.py")
    from clinicguard.advisor import CHECK_LABELS
    lists = {"Low risk", "Ask before booking", "Serious concerns", "Verified", "No evidence found", "Concern",
             *CHECK_LABELS.values()}
    missing = sorted(k for k in used | lists if k not in TR)
    assert not missing, missing


def test_ui_renders_in_turkish(tmp_path, monkeypatch):
    (tmp_path / "s.json").write_text(json.dumps(SAMPLE), encoding="utf-8")
    at = _app(tmp_path, monkeypatch)
    at.query_params["lang"] = "tr"
    at.run()
    assert not at.exception
    page = " ".join(m.value for m in at.markdown)
    assert "Bu klinik güvenli mi?" in page and "Nasıl çalışır" in page and "Renkler ne anlama gelir" in page
    assert "Is this clinic safe?" not in page and "How it works" not in page
    assert at.text_input(key="f_name").label == "Klinik" and at.text_input(key="f_surgeon").label == "Cerrah"
    assert at.button(key="run").label == "Güvenlik kontrolünü başlat"
    # AppTest cannot click while translated selectboxes are on the page (it re-matches their display values),
    # so the report page is opened by loading the sample into the session, as show_sample() does.
    from clinicguard.samples import as_result
    at2 = _app(tmp_path, monkeypatch)
    at2.session_state["lang"] = "tr"
    at2.session_state["result"] = as_result(SAMPLE)
    at2.session_state["query"] = {"name": "A Clinic", "location": "Istanbul, Turkey", "procedure": "Rhinoplasty",
                                  "provider": "baseline", "sample": "2026-12-02"}
    at2.session_state["chat"] = []
    at2.run()
    assert not at2.exception
    at = at2
    assert [tab.label for tab in at.tabs][:3] == ["Kontroller", "Bu puan neden", "Kliniğe sorulacaklar"]
    page = " ".join(m.value for m in at.markdown)
    assert "Rezervasyondan önce sorun" in page and "doğrulandı" in page


def test_daily_limit_blocks_new_research_but_not_cached_clinics(tmp_path, monkeypatch):
    from clinicguard import agent
    from clinicguard.store import Store
    monkeypatch.setenv("CLINICGUARD_DAILY_LIMIT", "1")
    store = Store(str(tmp_path / "t.db"))
    store.record_run()
    calls = []
    monkeypatch.setattr(agent, "run", lambda *a, **k: calls.append(a) or agent.RunResult(provider="b", model="m",
                                                                                        error="stop"))
    at = _app(tmp_path, monkeypatch).run()
    at.text_input(key="f_name").input("Brand New Clinic")
    at.text_input(key="f_surgeon").input("Jane Doe")
    at.button(key="run").click().run()
    assert not at.exception and not calls
    assert any("free checks are used up" in w.value for w in at.warning)
    assert store.runs_today() == 1


def test_poland_shows_its_registry_note(tmp_path, monkeypatch):
    at = _app(tmp_path, monkeypatch).run()
    at.selectbox(key="w_country_en").select("Poland").run()
    assert any("RPWDL" in m.value for m in at.markdown)
