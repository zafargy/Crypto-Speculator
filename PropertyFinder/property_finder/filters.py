from dataclasses import dataclass
from typing import Optional
from property_finder.models import Property


@dataclass
class SearchCriteria:
    min_price: int = 0
    max_price: int = 2_000_000
    min_beds: int = 1
    max_beds: int = 10
    property_type: str = "any"
    min_sqm: Optional[float] = None
    max_school_distance_km: Optional[float] = None
    min_ground_floor_width_m: Optional[float] = None


def apply_filters(properties: list[Property], criteria: SearchCriteria) -> list[Property]:
    filtered = []
    for prop in properties:
        # Floor area filter — only exclude if we have data AND it fails
        if criteria.min_sqm is not None and prop.epc_floor_area_sqm is not None:
            if prop.epc_floor_area_sqm < criteria.min_sqm:
                continue

        # School distance filter — only exclude if we have data AND it fails
        if criteria.max_school_distance_km is not None and prop.nearest_school_distance_km is not None:
            if prop.nearest_school_distance_km > criteria.max_school_distance_km:
                continue

        # Width filter — only exclude if we analysed a floorplan AND it fails
        if (
            criteria.min_ground_floor_width_m is not None
            and prop.floorplan_analysed
            and prop.ground_floor_width_m is not None
        ):
            if prop.ground_floor_width_m < criteria.min_ground_floor_width_m:
                continue

        filtered.append(prop)
    return filtered


def deduplicate(properties: list[Property]) -> list[Property]:
    """Remove duplicate listings across sources by normalised address."""
    import re

    def normalise(addr: str) -> str:
        return re.sub(r"[^a-z0-9]", "", addr.lower())

    seen: dict[str, Property] = {}
    for prop in properties:
        key = normalise(prop.address) if prop.address else prop.listing_id
        if key not in seen:
            seen[key] = prop
        else:
            # Prefer Rightmove entries (better floorplan data)
            if prop.source == "rightmove":
                seen[key] = prop
    return list(seen.values())
