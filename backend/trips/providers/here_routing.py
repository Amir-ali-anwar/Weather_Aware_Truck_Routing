"""HERE Routing v8 truck adapter (BIA §6.2, verified in T2.00; D-016, D-017).

Provider JSON stays here: it is parsed into domain types and never leaves this module.
"""
from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import Any

import flexpolyline

from trips.config import HereConfig
from trips.domain.types import (
    Deadline,
    LatLon,
    RawRoute,
    RouteNotice,
    RouteNoticeKind,
    RoutingResult,
    SpanTiming,
    VehicleProfile,
)
from trips.domain.units import in_to_cm_ceil, lb_to_kg_ceil

from .errors import ProviderBadResponse
from .http import HttpTransport

log = logging.getLogger(__name__)

PROVIDER = "here"

# D-017 / BIA §6.2.1: explicit, verified list. Never a broad pattern.
RESTRICTION_CODES = frozenset({"violatedAdminWideVehicleRestriction", "violatedVehicleRestriction"})
_KNOWN_NON_RESTRICTION = frozenset({"tollTransponder", "noRouteFound"})


def build_params(
    origin: LatLon,
    destination: LatLon,
    departure_utc: datetime,
    vehicle: VehicleProfile,
    max_alternatives: int,
    api_key: str,
) -> list[tuple[str, str]]:
    return [
        ("transportMode", "truck"),
        ("origin", f"{origin.lat},{origin.lon}"),
        ("destination", f"{destination.lat},{destination.lon}"),
        ("departureTime", departure_utc.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")),
        ("alternatives", str(max_alternatives)),
        ("return", "polyline,summary,routeLabels"),
        ("spans", "length,duration,dynamicSpeedInfo"),  # D-016
        ("vehicle[grossWeight]", str(lb_to_kg_ceil(vehicle.gross_weight_lb))),
        ("vehicle[height]", str(in_to_cm_ceil(vehicle.height_in))),
        ("vehicle[width]", str(in_to_cm_ceil(vehicle.width_in))),
        ("vehicle[length]", str(in_to_cm_ceil(vehicle.length_in))),
        ("apiKey", api_key),
    ]


def _num(x: Any) -> float | None:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    return float(x) if math.isfinite(x) else None


def _parse_time(raw: Any) -> datetime | None:
    if not isinstance(raw, str):
        return None
    try:
        t = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo is None:
        return None
    return t.astimezone(timezone.utc)


def classify_notice(raw: dict) -> RouteNotice:
    code = str(raw.get("code", ""))
    severity = str(raw.get("severity", ""))
    if code in RESTRICTION_CODES:
        kind = RouteNoticeKind.RESTRICTION_VIOLATION
    else:
        kind = RouteNoticeKind.OTHER
        if code not in _KNOWN_NON_RESTRICTION:
            log.warning("HERE notice with unknown code kept (route not invalidated): code=%s severity=%s", code, severity)
    return RouteNotice(kind=kind, code=code, severity=severity)


def parse_route(raw: dict, provider_index: int) -> RawRoute:
    sections = raw.get("sections")
    if not isinstance(sections, list) or not sections:
        raise ProviderBadResponse(PROVIDER, "route without sections")

    points: list[LatLon] = []
    spans: list[SpanTiming] | None = []
    length_m = 0.0
    duration: float | None = 0.0
    notices: list[RouteNotice] = []
    departure = _parse_time((sections[0].get("departure") or {}).get("time"))
    arrival = _parse_time((sections[-1].get("arrival") or {}).get("time"))
    if departure is None:
        raise ProviderBadResponse(PROVIDER, "missing departure time")

    for section in sections:
        try:
            sec_points = [LatLon(lat, lon) for lat, lon, *_ in flexpolyline.decode(section["polyline"])]
        except (KeyError, ValueError, TypeError, IndexError):
            raise ProviderBadResponse(PROVIDER, "invalid polyline") from None
        if len(sec_points) < 2:
            raise ProviderBadResponse(PROVIDER, "polyline with fewer than 2 points")
        # Sections share their boundary point: count it once.
        shift = len(points) - 1 if points else 0
        if points:
            sec_points = sec_points[1:]
        points.extend(sec_points)

        summary = section.get("summary") or {}
        sec_len = _num(summary.get("length"))
        if sec_len is None:
            raise ProviderBadResponse(PROVIDER, "missing section length")
        length_m += sec_len
        sec_dur = _num(summary.get("duration"))
        duration = None if (duration is None or sec_dur is None) else duration + sec_dur

        raw_spans = section.get("spans")
        if spans is not None and isinstance(raw_spans, list) and raw_spans:
            for s in raw_spans:
                offset = s.get("offset") if isinstance(s, dict) else None
                if not isinstance(offset, int) or isinstance(offset, bool):
                    spans = None  # malformed → timing validation will reject the route
                    break
                spans.append(SpanTiming(offset + shift, _num(s.get("length")), _num(s.get("duration"))))
        else:
            spans = None

        notices.extend(classify_notice(n) for n in section.get("notices") or [] if isinstance(n, dict))

    labels = tuple(
        str(lbl["name"]["value"])
        for lbl in raw.get("routeLabels") or []
        if isinstance(lbl, dict) and isinstance(lbl.get("name"), dict) and lbl["name"].get("value")
    )
    return RawRoute(
        provider_index=provider_index,
        points=tuple(points),
        spans=tuple(spans) if spans else None,
        length_m=length_m,
        duration_s=duration,
        departure_utc=departure,
        arrival_utc=arrival,
        label_names=labels,
        notices=tuple(notices),
    )


def parse_response(body: Any) -> RoutingResult:
    if not isinstance(body, dict) or not isinstance(body.get("routes"), list):
        raise ProviderBadResponse(PROVIDER, "missing routes array")
    # HTTP 200 + routes [] (+ noRouteFound) → no routes; the service decides (NO_TRUCK_ROUTE).
    return RoutingResult(routes=tuple(parse_route(r, i) for i, r in enumerate(body["routes"])))


class HereTruckRoutingProvider:
    def __init__(self, cfg: HereConfig, transport: HttpTransport) -> None:
        self._cfg = cfg
        self._transport = transport

    def get_routes(
        self,
        origin: LatLon,
        destination: LatLon,
        departure_utc: datetime,
        vehicle: VehicleProfile,
        max_alternatives: int,
        deadline: Deadline,
    ) -> RoutingResult:
        params = build_params(origin, destination, departure_utc, vehicle, max_alternatives, self._cfg.api_key.value)
        body = self._transport.get_json(self._cfg.http.url, params, deadline)
        return parse_response(body)
