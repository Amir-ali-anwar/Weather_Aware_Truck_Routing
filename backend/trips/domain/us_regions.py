"""Supported US region extents (OD-2: bounding boxes only)."""
from __future__ import annotations

from enum import Enum

from .types import LatLon


class Region(Enum):
    CONTIGUOUS = "contiguous_us"
    ALASKA = "alaska"
    HAWAII = "hawaii"


# (lat_min, lat_max, lon_min, lon_max) — T2.01 §6.1 / BIA §7.9
BOXES: dict[Region, tuple[float, float, float, float]] = {
    Region.CONTIGUOUS: (24.0, 50.0, -125.5, -66.5),
    Region.ALASKA: (51.0, 71.6, -179.99, -129.5),
    Region.HAWAII: (18.8, 22.4, -160.4, -154.7),
}


def region_of(p: LatLon) -> Region | None:
    for region, (lat_lo, lat_hi, lon_lo, lon_hi) in BOXES.items():
        if lat_lo <= p.lat <= lat_hi and lon_lo <= p.lon <= lon_hi:
            return region
    return None


def in_supported_extent(p: LatLon) -> bool:
    return region_of(p) is not None


def is_rejected_transit(a: Region, b: Region) -> bool:
    """Contiguous US ↔ Alaska routes transit Canada outside every extent (OD-2) → rejected."""
    return {a, b} == {Region.CONTIGUOUS, Region.ALASKA}
