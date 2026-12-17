"""Deterministic risk score. The model reports evidence; this code, not the model, turns it into a verdict."""

CORE_CHECKS = {"surgeon_credentials", "clinic_license"}
PENALTY_NOT_FOUND = {"surgeon_credentials": 25, "clinic_license": 25, "accreditation": 10}
PENALTY_CONCERN = {"low": 10, "medium": 25, "high": 50}
MIN_REVIEWS = 50  # fewer Google reviews than this say too little to count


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

    points = credentials = max(points, 0)
    google = report.get("google") or {}
    if google.get("rating") and google.get("count", 0) >= MIN_REVIEWS:
        # harmonic mean of credentials and rating (1 star = 0, 5 stars = 100): the weaker side dominates.
        # A rating can only lower the score, so bought praise never buys a better colour.
        rating = (google["rating"] - 1) / 4 * 100
        total = credentials + rating
        points = min(credentials, round(2 * credentials * rating / total) if total else 0)
        if points < credentials:
            reasons.append(f"google_reviews: {google['rating']} stars from {google['count']} reviews")

    confirmed = CORE_CHECKS <= {f.get("check") for f in findings if f.get("status") == "verified"}
    light = "red" if high_concern or points < 45 else "yellow" if points < 75 or not confirmed else "green"
    return {"points": points, "light": light, "reasons": reasons, "credentials": credentials}
