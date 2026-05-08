import os
import logging
import requests
from rapidfuzz import process, fuzz
from property_finder.models import Property

logger = logging.getLogger(__name__)

EPC_API_BASE = "https://epc.opendatacommunities.org/api/v1/domestic/search"
_postcode_cache: dict[str, list[dict]] = {}


def _get_epc_records(postcode: str, api_key: str) -> list[dict]:
    """Fetch all EPC records for a postcode, cached per postcode."""
    pc = postcode.replace(" ", "").upper()
    if pc in _postcode_cache:
        return _postcode_cache[pc]

    try:
        r = requests.get(
            EPC_API_BASE,
            params={"postcode": postcode, "size": 100},
            headers={
                "Accept": "application/json",
                "Authorization": f"Basic {api_key}",
            },
            timeout=10,
        )
        if r.status_code == 200:
            rows = r.json().get("rows", [])
            _postcode_cache[pc] = rows
            return rows
        logger.warning("EPC API returned %d for postcode %s", r.status_code, postcode)
    except Exception as e:
        logger.warning("EPC lookup failed for %s: %s", postcode, e)

    _postcode_cache[pc] = []
    return []


def _normalise_address(addr: str) -> str:
    import re
    return re.sub(r"[^a-z0-9\s]", "", addr.lower()).strip()


def enrich_property(prop: Property, api_key: str) -> Property:
    """Attempt to fill in EPC floor area and energy rating for a property."""
    if not prop.postcode or not api_key:
        return prop

    records = _get_epc_records(prop.postcode, api_key)
    if not records:
        return prop

    address_map = {
        _normalise_address(r.get("address", "") + " " + r.get("posttown", "")): r
        for r in records
    }
    candidates = list(address_map.keys())
    query = _normalise_address(prop.address)

    if not query or not candidates:
        return prop

    match, score, _ = process.extractOne(query, candidates, scorer=fuzz.token_set_ratio)
    if score >= 75:
        record = address_map[match]
        try:
            prop.epc_floor_area_sqm = float(record.get("total-floor-area", 0) or 0) or None
        except (ValueError, TypeError):
            pass
        prop.epc_energy_rating = record.get("current-energy-rating")

    return prop


def enrich_batch(properties: list[Property], api_key: str | None = None) -> list[Property]:
    """Enrich a list of properties with EPC data. Uses EPC_API_KEY env var if not passed."""
    key = api_key or os.getenv("EPC_API_KEY", "")
    if not key:
        logger.warning("EPC_API_KEY not set — skipping EPC enrichment")
        return properties
    return [enrich_property(p, key) for p in properties]
