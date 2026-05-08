from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Property:
    listing_id: str
    source: str  # "rightmove" | "zoopla"
    url: str
    address: str
    postcode: str
    price: int
    bedrooms: int
    property_type: str  # "detached" | "semi-detached" | "terraced" | "flat" | "other"
    description: str = ""
    thumbnail_url: str = ""
    floorplan_urls: list[str] = field(default_factory=list)

    # EPC enrichment
    epc_floor_area_sqm: Optional[float] = None
    epc_energy_rating: Optional[str] = None

    # Floorplan analysis
    ground_floor_width_m: Optional[float] = None
    floorplan_analysed: bool = False

    # Schools enrichment
    nearest_school_name: Optional[str] = None
    nearest_school_rating: Optional[str] = None  # "Outstanding" | "Good"
    nearest_school_distance_km: Optional[float] = None

    # Geocoding
    latitude: Optional[float] = None
    longitude: Optional[float] = None

    @property
    def price_per_sqm(self) -> Optional[float]:
        if self.price and self.epc_floor_area_sqm:
            return self.price / self.epc_floor_area_sqm
        return None

    @property
    def display_address(self) -> str:
        return self.address if self.address else self.postcode


@dataclass
class LandRegistrySale:
    address: str
    postcode: str
    price: int
    date: str
    property_type: str
    floor_area_sqm: Optional[float] = None

    @property
    def price_per_sqm(self) -> Optional[float]:
        if self.price and self.floor_area_sqm:
            return self.price / self.floor_area_sqm
        return None


@dataclass
class RoadPriceAnalysis:
    road_name: str
    postcode_prefix: str
    sales: list[LandRegistrySale]
    median_price_per_sqm: Optional[float] = None
    mean_price_per_sqm: Optional[float] = None
    min_price_per_sqm: Optional[float] = None
    max_price_per_sqm: Optional[float] = None
    sales_with_sqm: int = 0
