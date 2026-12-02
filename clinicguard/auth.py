"""Access gate for the hosted app: one shared password protects the actions that spend money (a new
model-backed check, the advisor chat). Sample reports and recently checked clinics stay open to everyone.

Set `CLINICGUARD_PASSWORD` in `.env` locally or in Streamlit Cloud secrets (root-level secrets arrive as
environment variables). Unset or a placeholder = no gate, for local development.
"""
import hmac
import os
import time

MAX_FAILS = 5  # wrong passwords in one browser session before a pause
LOCK_SECONDS = 60


def required_password() -> str:
    value = os.getenv("CLINICGUARD_PASSWORD", "").strip()
    return "" if value.startswith(("your-", "paste-")) else value


def password_ok(entered: str, expected: str) -> bool:
    """Constant-time comparison, so timing does not reveal how much of the password matched."""
    return bool(expected) and hmac.compare_digest(entered.encode("utf-8"), expected.encode("utf-8"))


def try_sign_in(state: dict, entered: str, expected: str, now: float | None = None) -> str:
    """Check a password against `expected`, tracking failures in `state` (the Streamlit session).
    Returns "ok", "wrong", or "locked" (too many wrong tries; wait LOCK_SECONDS)."""
    now = time.time() if now is None else now
    if state.get("auth_locked_until", 0) > now:
        return "locked"
    if password_ok(entered, expected):
        state.update(signed_in=True, auth_fails=0, auth_locked_until=0)
        return "ok"
    fails = state.get("auth_fails", 0) + 1
    state["auth_fails"] = fails
    if fails >= MAX_FAILS:
        state.update(auth_fails=0, auth_locked_until=now + LOCK_SECONDS)
        return "locked"
    return "wrong"


def signed_in(state: dict, expected: str) -> bool:
    """No password configured means the gate is off."""
    return not expected or bool(state.get("signed_in"))
