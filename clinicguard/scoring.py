"""Deterministic risk score. The model reports evidence; this code, not the model, turns it into a verdict."""

CORE_CHECKS = {"surgeon_credentials", "clinic_license"}
PENALTY_NOT_FOUND = {"surgeon_credentials": 25, "clinic_license": 25, "accreditation": 10}
PENALTY_CONCERN = {"low": 10, "medium": 25, "high": 50}


def score(report: dict) -> dict:
    points, reasons = 100, []
    findings = report.get("findings", [])
    checked = {f.get("check") for f in findings}

    for check in CORE_CHECKS - checked:
        points -= PENALTY_NOT_FOUND[check]
        reasons.append(f"{check}: not checked")

    high_concern = False
    for f in findings:
        check, status = f.get("check"), f.get("status")
        if status == "not_found" and check in PENALTY_NOT_FOUND:
            points -= PENALTY_NOT_FOUND[check]
            reasons.append(f"{check}: no evidence found")
        elif status == "concern":
            sev = f.get("severity", "medium")
            points -= PENALTY_CONCERN.get(sev, 25)
            high_concern |= sev == "high"
            reasons.append(f"{check}: {sev} concern")

    points = max(points, 0)
    light = "red" if high_concern or points < 45 else "yellow" if points < 75 else "green"
    return {"points": points, "light": light, "reasons": reasons}
