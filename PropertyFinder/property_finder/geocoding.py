import re
import requests
from typing import Optional

_cache: dict[str, tuple[float, float]] = {}


def normalise_postcode(postcode: str) -> str:
    return re.sub(r"\s+", "", postcode.upper().strip())


def postcode_to_latlon(postcode: str) -> Optional[tuple[float, float]]:
    """Return (lat, lon) for a UK postcode using postcodes.io. Returns None on failure."""
    pc = normalise_postcode(postcode)
    if pc in _cache:
        return _cache[pc]
    try:
        r = requests.get(f"https://api.postcodes.io/postcodes/{pc}", timeout=5)
        if r.status_code == 200:
            data = r.json().get("result", {})
            lat, lon = data.get("latitude"), data.get("longitude")
            if lat and lon:
                _cache[pc] = (float(lat), float(lon))
                return _cache[pc]
    except Exception:
        pass
    return None


def location_to_postcodes(location: str) -> list[str]:
    """Try to resolve a free-text location (town/area) to a list of nearby postcodes."""
    try:
        r = requests.get(
            "https://api.postcodes.io/postcodes",
            params={"q": location, "limit": 5},
            timeout=5,
        )
        if r.status_code == 200:
            results = r.json().get("result") or []
            return [res["postcode"] for res in results if res.get("postcode")]
    except Exception:
        pass
    return []
