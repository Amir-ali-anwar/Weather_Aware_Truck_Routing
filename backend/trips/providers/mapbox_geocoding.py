"""Mapbox forward geocoding, US only (BIA §6.4, A-15).

V-7 (partly verified live 2026-11-27): Mapbox Geocoding v6 (`/search/geocode/v6/forward`, GeoJSON features with
`properties.full_address` / `name` / `place_formatted` and `geometry.coordinates [lon, lat]`).
Live check: 200 for US queries; "poi" type rejected by v6 (422). Quotas/terms (V-7) still owner-side. Results are never stored.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from trips.config import MapboxGeocodingConfig
from trips.domain.types import Deadline, LatLon

from .errors import ProviderAuthError, ProviderBadResponse
from .http import HttpTransport

PROVIDER = "mapbox_geocoding"
V6_TYPES = ("address", "street", "place", "locality", "postcode")


@dataclass(frozen=True)
class Place:
    label: str
    point: LatLon


def _label(props: dict) -> str | None:
    full = props.get("full_address")
    if isinstance(full, str) and full.strip():
        return full.strip()
    name, ctx = props.get("name"), props.get("place_formatted")
    if isinstance(name, str) and name.strip():
        return f"{name.strip()}, {ctx.strip()}" if isinstance(ctx, str) and ctx.strip() else name.strip()
    return None


def parse_features(body: Any) -> list[Place]:
    if not isinstance(body, dict) or not isinstance(body.get("features"), list):
        raise ProviderBadResponse(PROVIDER, "missing features")
    places: list[Place] = []
    for f in body["features"]:
        if not isinstance(f, dict):
            continue
        coords = (f.get("geometry") or {}).get("coordinates")
        label = _label(f.get("properties") or {})
        if not label or not isinstance(coords, list) or len(coords) < 2:
            continue
        try:
            places.append(Place(label, LatLon(float(coords[1]), float(coords[0]))))
        except (TypeError, ValueError):
            continue
    return places


class MapboxGeocodingProvider:
    def __init__(self, cfg: MapboxGeocodingConfig, transport: HttpTransport) -> None:
        self._cfg = cfg
        self._transport = transport

    def search(self, query: str, limit: int, deadline: Deadline) -> list[Place]:
        if not self._cfg.token:
            raise ProviderAuthError(PROVIDER, "geocoding token not configured")
        params = [
            ("q", query),
            ("country", self._cfg.country),
            ("limit", str(limit)),
            ("autocomplete", "true"),
            # v6 types only (verified live: "poi" is rejected with 422 by v6).
            ("types", ",".join(V6_TYPES)),
            ("access_token", self._cfg.token.value),
        ]
        return parse_features(self._transport.get_json(self._cfg.http.url, params, deadline))
