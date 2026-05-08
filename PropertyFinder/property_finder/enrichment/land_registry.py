import re
import logging
import statistics
import requests
from property_finder.models import Property, LandRegistrySale, RoadPriceAnalysis
from property_finder.enrichment import epc as epc_module

logger = logging.getLogger(__name__)

SPARQL_URL = "https://landregistry.data.gov.uk/landregistry/query"

SPARQL_TEMPLATE = """
PREFIX lrppi: <http://landregistry.data.gov.uk/def/ppi/>
PREFIX lrcommon: <http://landregistry.data.gov.uk/def/common/>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

SELECT ?price ?date ?paon ?saon ?street ?postcode ?propertyType
WHERE {{
  ?trans a lrppi:TransactionRecord ;
         lrppi:pricePaid ?price ;
         lrppi:transactionDate ?date ;
         lrppi:propertyAddress ?addr .
  ?addr lrcommon:postcode "{postcode}"^^xsd:string .
  OPTIONAL {{ ?addr lrcommon:paon ?paon }}
  OPTIONAL {{ ?addr lrcommon:saon ?saon }}
  OPTIONAL {{ ?addr lrcommon:street ?street }}
  OPTIONAL {{ ?addr lrcommon:postcode ?postcode }}
  OPTIONAL {{ ?trans lrppi:propertyType ?propertyType }}
  FILTER (?date >= "{from_date}"^^xsd:date)
}}
ORDER BY DESC(?date)
LIMIT 100
"""


def _sparql_query(postcode: str, from_date: str = "2020-01-01") -> list[dict]:
    query = SPARQL_TEMPLATE.format(postcode=postcode, from_date=from_date)
    try:
        r = requests.get(
            SPARQL_URL,
            params={"query": query, "output": "json"},
            timeout=15,
            headers={"Accept": "application/sparql-results+json"},
        )
        if r.status_code == 200:
            bindings = r.json().get("results", {}).get("bindings", [])
            results = []
            for b in bindings:
                paon = b.get("paon", {}).get("value", "")
                saon = b.get("saon", {}).get("value", "")
                street = b.get("street", {}).get("value", "")
                address = " ".join(filter(None, [saon, paon, street]))
                results.append({
                    "address": address,
                    "postcode": b.get("postcode", {}).get("value", postcode),
                    "price": int(b.get("price", {}).get("value", 0)),
                    "date": b.get("date", {}).get("value", "")[:10],
                    "property_type": b.get("propertyType", {}).get("value", "").split("/")[-1],
                })
            return results
    except Exception as e:
        logger.warning("Land Registry SPARQL error for %s: %s", postcode, e)
    return []


def analyse_road(prop: Property, epc_api_key: str | None = None) -> RoadPriceAnalysis:
    """
    Fetch Land Registry sales for the same postcode, cross-reference with EPC
    for floor area, then calculate price/sqm statistics.
    """
    postcode = prop.postcode
    raw_sales = _sparql_query(postcode)

    sales: list[LandRegistrySale] = []
    for raw in raw_sales:
        sale = LandRegistrySale(
            address=raw["address"],
            postcode=raw["postcode"],
            price=raw["price"],
            date=raw["date"],
            property_type=raw["property_type"],
        )
        sales.append(sale)

    if epc_api_key and sales:
        import os
        key = epc_api_key or os.getenv("EPC_API_KEY", "")
        if key:
            epc_records = epc_module._get_epc_records(postcode, key)
            from rapidfuzz import process, fuzz
            from property_finder.enrichment.epc import _normalise_address

            address_map = {
                _normalise_address(r.get("address", "") + " " + r.get("posttown", "")): r
                for r in epc_records
            }
            candidates = list(address_map.keys())

            for sale in sales:
                if not candidates:
                    break
                query = _normalise_address(sale.address)
                if not query:
                    continue
                match, score, _ = process.extractOne(query, candidates, scorer=fuzz.token_set_ratio)
                if score >= 70:
                    record = address_map[match]
                    try:
                        area = float(record.get("total-floor-area", 0) or 0)
                        if area > 0:
                            sale.floor_area_sqm = area
                    except (ValueError, TypeError):
                        pass

    sqm_prices = [s.price_per_sqm for s in sales if s.price_per_sqm]

    analysis = RoadPriceAnalysis(
        road_name=prop.address.split(",")[-2].strip() if "," in prop.address else postcode,
        postcode_prefix=postcode,
        sales=sales,
        sales_with_sqm=len(sqm_prices),
    )

    if sqm_prices:
        analysis.median_price_per_sqm = round(statistics.median(sqm_prices), 0)
        analysis.mean_price_per_sqm = round(statistics.mean(sqm_prices), 0)
        analysis.min_price_per_sqm = round(min(sqm_prices), 0)
        analysis.max_price_per_sqm = round(max(sqm_prices), 0)

    return analysis
