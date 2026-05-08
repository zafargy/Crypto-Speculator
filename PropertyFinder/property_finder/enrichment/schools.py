import os
import io
import logging
import requests
import pandas as pd
from haversine import haversine, Unit
from property_finder.models import Property
from property_finder.geocoding import postcode_to_latlon

logger = logging.getLogger(__name__)

CACHE_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "schools_cache.csv")
DFE_FALLBACK_URL = (
    "https://get-information-schools.service.gov.uk/Establishments/Search?"
    "f[Status][]=1&download=true&filetype=csv"
)

_schools_df: pd.DataFrame | None = None
GOOD_RATINGS = {"1", "2", "outstanding", "good"}


def _load_schools() -> pd.DataFrame:
    global _schools_df
    if _schools_df is not None:
        return _schools_df

    if os.path.exists(CACHE_PATH):
        logger.info("Loading schools from cache: %s", CACHE_PATH)
        _schools_df = pd.read_csv(CACHE_PATH, low_memory=False)
        return _schools_df

    logger.info("Downloading DfE schools data...")
    try:
        r = requests.get(DFE_FALLBACK_URL, timeout=30)
        if r.status_code == 200:
            _schools_df = pd.read_csv(io.StringIO(r.text), encoding="utf-8-sig", low_memory=False)
            _schools_df.to_csv(CACHE_PATH, index=False)
            logger.info("Schools data saved to %s (%d schools)", CACHE_PATH, len(_schools_df))
            return _schools_df
    except Exception as e:
        logger.error("Failed to download schools data: %s", e)

    _schools_df = pd.DataFrame()
    return _schools_df


def _filter_good_schools(df: pd.DataFrame) -> pd.DataFrame:
    rating_cols = ["OfstedRating (name)", "OfstedRating", "Ofsted rating"]
    lat_cols = ["Latitude", "lat"]
    lon_cols = ["Longitude", "lon", "lng"]

    rating_col = next((c for c in rating_cols if c in df.columns), None)
    lat_col = next((c for c in lat_cols if c in df.columns), None)
    lon_col = next((c for c in lon_cols if c in df.columns), None)

    if not all([rating_col, lat_col, lon_col]):
        logger.warning("Schools dataframe missing expected columns: %s", list(df.columns[:10]))
        return df

    good = df[df[rating_col].str.lower().isin(GOOD_RATINGS)].copy()
    good = good.dropna(subset=[lat_col, lon_col])
    good["_lat"] = pd.to_numeric(good[lat_col], errors="coerce")
    good["_lon"] = pd.to_numeric(good[lon_col], errors="coerce")
    good = good.dropna(subset=["_lat", "_lon"])
    good["_rating_str"] = good[rating_col].str.strip().str.capitalize()
    name_col = next((c for c in ["EstablishmentName", "School Name", "Name"] if c in df.columns), None)
    if name_col:
        good["_name"] = good[name_col]
    else:
        good["_name"] = "Unknown school"
    return good


def find_nearest_school(lat: float, lon: float, max_km: float = 5.0) -> tuple[str, str, float] | None:
    df = _load_schools()
    if df.empty:
        return None

    good = _filter_good_schools(df)
    if good.empty:
        return None

    prop_coords = (lat, lon)
    best_name, best_rating, best_dist = None, None, float("inf")

    for _, row in good.iterrows():
        dist = haversine(prop_coords, (row["_lat"], row["_lon"]), unit=Unit.KILOMETERS)
        if dist < best_dist:
            best_dist = dist
            best_name = row["_name"]
            best_rating = row["_rating_str"]

    if best_dist <= max_km:
        return best_name, best_rating, round(best_dist, 2)
    return None


def enrich_property(prop: Property) -> Property:
    if prop.latitude and prop.longitude:
        result = find_nearest_school(prop.latitude, prop.longitude)
    elif prop.postcode:
        coords = postcode_to_latlon(prop.postcode)
        if coords:
            prop.latitude, prop.longitude = coords
            result = find_nearest_school(*coords)
        else:
            return prop
    else:
        return prop

    if result:
        prop.nearest_school_name, prop.nearest_school_rating, prop.nearest_school_distance_km = result
    return prop


def enrich_batch(properties: list[Property]) -> list[Property]:
    return [enrich_property(p) for p in properties]
