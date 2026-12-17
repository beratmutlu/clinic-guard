"""A clinic's overall Google rating and review count, from the Places API (New) Text Search.

Fetched fresh for every check and never stored: Google restricts keeping its content. A wrong clinic's rating
would be worse than none, so anything but exactly one matching place gives no rating. Without
GOOGLE_PLACES_API_KEY nothing is called.
"""
import os

import httpx

from .registries import match_key
from .store import entity_key

URL = "https://places.googleapis.com/v1/places:searchText"
FIELDS = "places.displayName,places.rating,places.userRatingCount,places.googleMapsUri"


def _same_place(clinic: str, found: str, location: str) -> bool:
    place = set(entity_key(location).split())  # city and country words do not identify a clinic
    want, got = (set(match_key(x).split()) - place for x in (clinic, found))
    return bool(want and got) and (want <= got or (len(got) >= 2 and got <= want))


def lookup(clinic: str, location: str = "", key: str | None = None, post=httpx.post) -> dict | None:
    """{"rating", "count", "url"} for the clinic, or None when not configured, not certain or unavailable."""
    key = os.getenv("GOOGLE_PLACES_API_KEY", "").strip() if key is None else key
    if not key or key.startswith("your-") or not clinic.strip():
        return None
    try:
        r = post(URL, json={"textQuery": ", ".join(x for x in (clinic, location) if x)},
                 headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": FIELDS}, timeout=20)
        r.raise_for_status()
        found = [p for p in r.json().get("places", [])
                 if _same_place(clinic, (p.get("displayName") or {}).get("text", ""), location)]
        if len(found) != 1 or not found[0].get("rating"):
            return None
        p = found[0]
        return {"rating": float(p["rating"]), "count": int(p.get("userRatingCount") or 0),
                "url": p.get("googleMapsUri", "")}
    except Exception:  # the rating is optional: a failure never ends a check
        return None
