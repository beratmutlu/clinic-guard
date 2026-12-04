"""Access gate: password checks, lockout, and the gated UI (offline)."""
from pathlib import Path

from clinicguard import auth

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def test_password_check_and_placeholders(monkeypatch):
    assert auth.password_ok("s3cret", "s3cret") and not auth.password_ok("s3cre", "s3cret")
    assert not auth.password_ok("", "")  # an unset password never matches
    for placeholder in ("", "your-password", "paste-a-password"):
        monkeypatch.setenv("CLINICGUARD_PASSWORD", placeholder)
        assert auth.required_password() == ""
    monkeypatch.setenv("CLINICGUARD_PASSWORD", " s3cret ")
    assert auth.required_password() == "s3cret"


def test_lockout_after_repeated_wrong_passwords():
    state = {}
    assert [auth.try_sign_in(state, "x", "pw", now=0) for _ in range(4)] == ["wrong"] * 4
    assert auth.try_sign_in(state, "x", "pw", now=0) == "locked"
    assert auth.try_sign_in(state, "pw", "pw", now=30) == "locked"  # even the right one waits
    assert auth.try_sign_in(state, "pw", "pw", now=61) == "ok" and auth.signed_in(state, "pw")


def test_no_password_means_no_gate():
    assert auth.signed_in({}, "") and not auth.signed_in({}, "pw")


def _app(tmp_path, monkeypatch, password="s3cret"):
    from streamlit.testing.v1 import AppTest

    from clinicguard import agent, config, samples
    monkeypatch.setattr(samples, "SAMPLES_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("CLINICGUARD_PASSWORD", password)
    monkeypatch.setenv("CLINICGUARD_AUTO_REGISTRY", "0")
    calls = []
    monkeypatch.setattr(agent, "run", lambda target, procedure, *a, **k: calls.append(target)
                        or agent.RunResult(provider="b", model="m", error="stop"))
    return AppTest.from_file(APP, default_timeout=30), calls


def test_new_check_needs_sign_in(tmp_path, monkeypatch):
    at, calls = _app(tmp_path, monkeypatch)
    at.run()
    at.text_input(key="f_name").input("Some Clinic")
    at.text_input(key="f_surgeon").input("Jane Doe")
    at.button(key="run").click().run()
    assert not at.exception and calls == []
    assert any("Sign in to run a new check" in w.value for w in at.warning)

    at.text_input(key="pw").input("wrong")
    at.button(key="sign-in-submit").click().run()
    assert any("Wrong password" in e.value for e in at.error) and calls == []

    at.text_input(key="pw").input("s3cret")
    at.button(key="sign-in-submit").click().run()
    at.button(key="run").click().run()
    assert not at.exception and len(calls) == 1 and calls[0].startswith("Some Clinic")


def test_admin_url_alone_does_not_unlock_operator_settings(tmp_path, monkeypatch):
    at, _ = _app(tmp_path, monkeypatch)
    at.query_params["admin"] = "1"
    at.run()
    assert not at.exception and not any(r.label == "Model" for r in at.radio)  # no model picker without signing in
