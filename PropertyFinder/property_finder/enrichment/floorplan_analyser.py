import base64
import logging
import os
import re
import requests
from openai import OpenAI
from property_finder.models import Property

logger = logging.getLogger(__name__)

_client: OpenAI | None = None
_cache: dict[str, float | None] = {}

PROMPT = (
    "This is a UK residential property floorplan. "
    "Look at the dimensions shown on the plan. "
    "What is the total width of the ground floor at its widest point, in metres? "
    "Reply with ONLY a single number (e.g. 9.5). "
    "If you cannot determine the width, reply with 'unknown'."
)


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    return _client


def _image_url_to_base64(url: str) -> str | None:
    try:
        r = requests.get(url, timeout=10)
        if r.status_code == 200:
            ext = url.split(".")[-1].lower()
            mime = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "gif": "gif", "webp": "webp"}.get(ext, "jpeg")
            return f"data:image/{mime};base64,{base64.b64encode(r.content).decode()}"
    except Exception as e:
        logger.debug("Could not fetch floorplan image %s: %s", url, e)
    return None


def analyse_floorplan(image_url: str) -> float | None:
    """Return estimated ground floor width in metres, or None if indeterminate."""
    if image_url in _cache:
        return _cache[image_url]

    b64 = _image_url_to_base64(image_url)
    if not b64:
        _cache[image_url] = None
        return None

    try:
        client = _get_client()
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": PROMPT},
                        {"type": "image_url", "image_url": {"url": b64, "detail": "low"}},
                    ],
                }
            ],
            max_tokens=20,
        )
        answer = response.choices[0].message.content.strip()
        match = re.search(r"(\d+(?:\.\d+)?)", answer)
        width = float(match.group(1)) if match else None
        _cache[image_url] = width
        return width
    except Exception as e:
        logger.warning("Floorplan analysis failed for %s: %s", image_url, e)
        _cache[image_url] = None
        return None


def enrich_property(prop: Property) -> Property:
    if prop.floorplan_analysed:
        return prop
    for url in prop.floorplan_urls:
        width = analyse_floorplan(url)
        if width is not None:
            prop.ground_floor_width_m = width
            break
    prop.floorplan_analysed = True
    return prop


def enrich_batch(properties: list[Property]) -> list[Property]:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        logger.warning("OPENAI_API_KEY not set — skipping floorplan analysis")
        return properties
    return [enrich_property(p) if p.floorplan_urls else p for p in properties]
