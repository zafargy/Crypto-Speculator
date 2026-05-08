import json
import re
import logging
from bs4 import BeautifulSoup
from property_finder.models import Property
from property_finder.scrapers.base import get

logger = logging.getLogger(__name__)

DOMAIN = "rightmove.co.uk"
BASE = "https://www.rightmove.co.uk"

PROPERTY_TYPES = {
    "any": "",
    "detached": "DETACHED",
    "semi-detached": "SEMI_DETACHED",
    "terraced": "TERRACED",
    "flat": "FLAT",
}


def _build_search_url(location_id: str, min_price: int, max_price: int,
                      min_beds: int, max_beds: int, prop_type: str, index: int) -> str:
    pt = PROPERTY_TYPES.get(prop_type, "")
    params = (
        f"locationIdentifier={location_id}"
        f"&minPrice={min_price}&maxPrice={max_price}"
        f"&minBedrooms={min_beds}&maxBedrooms={max_beds}"
        f"&index={index}"
        f"&propertyTypes={pt}"
        "&channel=BUY"
        "&sortType=6"
    )
    return f"{BASE}/property-for-sale/find.html?{params}"


def _resolve_location_id(location: str) -> str | None:
    """Use Rightmove's typeahead API to get a locationIdentifier."""
    try:
        r = get(
            f"{BASE}/typeAhead/uknoauth",
            DOMAIN,
            params={"input": location, "numberOfSuggestions": 5},
        )
        data = r.json()
        suggestions = data.get("typeAheadLocations", [])
        if suggestions:
            return suggestions[0].get("locationIdentifier")
    except Exception as e:
        logger.warning("Rightmove location lookup failed: %s", e)
    return None


def _parse_listing_card(card) -> dict | None:
    """Extract property data from a search result card element."""
    try:
        prop_id = card.get("id", "").replace("property-", "")
        if not prop_id:
            return None

        price_el = card.select_one("[class*='propertyCard-priceValue']")
        price_text = price_el.get_text(strip=True) if price_el else "0"
        price = int(re.sub(r"[^\d]", "", price_text) or 0)

        address_el = card.select_one("[class*='propertyCard-address']")
        address = address_el.get_text(strip=True) if address_el else ""

        beds_el = card.select_one("[class*='propertyCard-details'] h2")
        beds_text = beds_el.get_text(strip=True) if beds_el else ""
        beds_match = re.search(r"(\d+)\s*bed", beds_text, re.I)
        beds = int(beds_match.group(1)) if beds_match else 0

        type_match = re.search(
            r"(detached|semi-detached|terraced|flat|bungalow|maisonette)",
            beds_text,
            re.I,
        )
        prop_type = type_match.group(1).lower() if type_match else "other"

        img_el = card.select_one("img[src*='media.rightmove']")
        thumbnail = img_el["src"] if img_el else ""

        postcode_match = re.search(
            r"\b([A-Z]{1,2}\d{1,2}[A-Z]?\s*\d[A-Z]{2})\b", address, re.I
        )
        postcode = postcode_match.group(1).upper() if postcode_match else ""

        return {
            "listing_id": f"rm_{prop_id}",
            "source": "rightmove",
            "url": f"{BASE}/properties/{prop_id}",
            "address": address,
            "postcode": postcode,
            "price": price,
            "bedrooms": beds,
            "property_type": prop_type,
            "thumbnail_url": thumbnail,
        }
    except Exception as e:
        logger.debug("Card parse error: %s", e)
        return None


def _fetch_floorplan_urls(property_url: str) -> list[str]:
    """Fetch the detail page and extract floorplan image URLs."""
    try:
        r = get(property_url, DOMAIN)
        soup = BeautifulSoup(r.text, "lxml")
        script = soup.find("script", string=re.compile(r"window\.PAGE_MODEL"))
        if script:
            match = re.search(r"window\.PAGE_MODEL\s*=\s*(\{.*\})", script.string, re.S)
            if match:
                data = json.loads(match.group(1))
                images = (
                    data.get("propertyData", {})
                    .get("floorplans", [])
                )
                return [img.get("url", "") for img in images if img.get("url")]
        fps = soup.select("img[src*='floorplan'], img[alt*='loorplan']")
        return [img["src"] for img in fps if img.get("src")]
    except Exception as e:
        logger.debug("Floorplan fetch error for %s: %s", property_url, e)
    return []


def search(
    location: str,
    min_price: int = 0,
    max_price: int = 2_000_000,
    min_beds: int = 1,
    max_beds: int = 10,
    prop_type: str = "any",
    max_pages: int = 5,
    fetch_floorplans: bool = True,
) -> list[Property]:
    """Search Rightmove and return a list of Property objects."""
    location_id = _resolve_location_id(location)
    if not location_id:
        logger.warning("Could not resolve Rightmove location for: %s", location)
        return []

    results: list[Property] = []
    seen_ids: set[str] = set()

    for page in range(max_pages):
        index = page * 24
        url = _build_search_url(
            location_id, min_price, max_price, min_beds, max_beds, prop_type, index
        )
        try:
            r = get(url, DOMAIN)
            soup = BeautifulSoup(r.text, "lxml")
            cards = soup.select("[class*='propertyCard']:not([class*='propertyCard-contact'])")
            if not cards:
                break
            for card in cards:
                data = _parse_listing_card(card)
                if not data or data["listing_id"] in seen_ids:
                    continue
                seen_ids.add(data["listing_id"])
                prop = Property(**data)
                if fetch_floorplans and prop.url:
                    prop.floorplan_urls = _fetch_floorplan_urls(prop.url)
                results.append(prop)
        except Exception as e:
            logger.error("Rightmove search error on page %d: %s", page, e)
            break

    logger.info("Rightmove returned %d listings for '%s'", len(results), location)
    return results
