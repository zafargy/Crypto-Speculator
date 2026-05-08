import re
import json
import logging
from bs4 import BeautifulSoup
from property_finder.models import Property
from property_finder.scrapers.base import get

logger = logging.getLogger(__name__)

DOMAIN = "zoopla.co.uk"
BASE = "https://www.zoopla.co.uk"


def _build_search_url(location: str, min_price: int, max_price: int,
                      min_beds: int, max_beds: int, prop_type: str, page: int) -> str:
    pt_map = {
        "detached": "detached",
        "semi-detached": "semi-detached",
        "terraced": "terraced",
        "flat": "flats",
    }
    pt = pt_map.get(prop_type, "")
    slug = re.sub(r"[^\w\s-]", "", location.lower()).strip().replace(" ", "-")
    params = (
        f"price_min={min_price}&price_max={max_price}"
        f"&beds_min={min_beds}&beds_max={max_beds}"
        f"&pn={page + 1}"
    )
    if pt:
        params += f"&property_type={pt}"
    return f"{BASE}/for-sale/property/{slug}/?{params}"


def _extract_json_data(soup: BeautifulSoup) -> list[dict]:
    """Zoopla embeds listing data as __NEXT_DATA__ JSON."""
    script = soup.find("script", id="__NEXT_DATA__")
    if not script:
        return []
    try:
        data = json.loads(script.string)
        listings = (
            data.get("props", {})
            .get("pageProps", {})
            .get("initialProps", {})
            .get("searchResults", {})
            .get("listings", {})
            .get("regular", [])
        )
        return listings
    except Exception as e:
        logger.debug("Zoopla JSON parse error: %s", e)
    return []


def _parse_listing(raw: dict) -> dict | None:
    try:
        listing_id = f"zp_{raw.get('listingId', '')}"
        price = int(re.sub(r"[^\d]", "", str(raw.get("price", "0"))) or 0)
        address = raw.get("address", "")
        beds = int(raw.get("numBedrooms", 0) or 0)
        raw_type = (raw.get("propertyType") or "other").lower()
        type_map = {
            "detached": "detached",
            "semi-detached": "semi-detached",
            "terraced": "terraced",
            "flat": "flat",
            "maisonette": "flat",
            "bungalow": "detached",
        }
        prop_type = type_map.get(raw_type, "other")

        postcode_match = re.search(
            r"\b([A-Z]{1,2}\d{1,2}[A-Z]?\s*\d[A-Z]{2})\b", address, re.I
        )
        postcode = postcode_match.group(1).upper() if postcode_match else ""

        image = ""
        images = raw.get("images", [])
        if images:
            image = images[0].get("src", "")

        listing_url = raw.get("listingUris", {}).get("detail", "")
        if listing_url and not listing_url.startswith("http"):
            listing_url = BASE + listing_url

        floorplans = []
        for img in raw.get("floorplans", []):
            src = img.get("image", {}).get("src", "")
            if src:
                floorplans.append(src)

        return {
            "listing_id": listing_id,
            "source": "zoopla",
            "url": listing_url,
            "address": address,
            "postcode": postcode,
            "price": price,
            "bedrooms": beds,
            "property_type": prop_type,
            "thumbnail_url": image,
            "floorplan_urls": floorplans,
        }
    except Exception as e:
        logger.debug("Zoopla listing parse error: %s", e)
        return None


def search(
    location: str,
    min_price: int = 0,
    max_price: int = 2_000_000,
    min_beds: int = 1,
    max_beds: int = 10,
    prop_type: str = "any",
    max_pages: int = 3,
) -> list[Property]:
    """Search Zoopla and return a list of Property objects."""
    results: list[Property] = []
    seen_ids: set[str] = set()

    for page in range(max_pages):
        url = _build_search_url(location, min_price, max_price, min_beds, max_beds, prop_type, page)
        try:
            r = get(url, DOMAIN)
            soup = BeautifulSoup(r.text, "lxml")
            listings = _extract_json_data(soup)
            if not listings:
                break
            for raw in listings:
                data = _parse_listing(raw)
                if not data or data["listing_id"] in seen_ids:
                    continue
                seen_ids.add(data["listing_id"])
                results.append(Property(**data))
        except Exception as e:
            logger.error("Zoopla search error on page %d: %s", page, e)
            break

    logger.info("Zoopla returned %d listings for '%s'", len(results), location)
    return results
