"""Strict encoded-polyline codec, precision 6, lat/lon order (Google algorithm; BIA-18)."""
from __future__ import annotations

from typing import Iterable

from .types import LatLon


class PolylineError(ValueError):
    def __init__(self, position: int, reason: str) -> None:
        super().__init__(f"{reason} at position {position}")
        self.position = position
        self.reason = reason


def _encode_value(v: int, out: list[str]) -> None:
    v = ~(v << 1) if v < 0 else (v << 1)
    while v >= 0x20:
        out.append(chr((0x20 | (v & 0x1F)) + 63))
        v >>= 5
    out.append(chr(v + 63))


def encode(points: Iterable[LatLon], precision: int = 6) -> str:
    factor = 10**precision
    out: list[str] = []
    prev_lat = prev_lon = 0
    for p in points:
        lat, lon = round(p.lat * factor), round(p.lon * factor)
        _encode_value(lat - prev_lat, out)
        _encode_value(lon - prev_lon, out)
        prev_lat, prev_lon = lat, lon
    return "".join(out)


def decode(text: str, precision: int = 6) -> list[LatLon]:
    factor = 10**precision
    values: list[int] = []
    i, n = 0, len(text)
    while i < n:
        result = shift = 0
        start = i
        while True:
            if i >= n:
                raise PolylineError(start, "truncated value")
            c = ord(text[i])
            if not 63 <= c <= 126:
                raise PolylineError(i, "invalid character")
            b = c - 63
            i += 1
            result |= (b & 0x1F) << shift
            shift += 5
            if b < 0x20:
                break
            if shift > 60:
                raise PolylineError(start, "value too long")
        values.append(~(result >> 1) if result & 1 else result >> 1)
    if len(values) % 2:
        raise PolylineError(n, "odd number of values")
    points: list[LatLon] = []
    lat = lon = 0
    for k in range(0, len(values), 2):
        lat += values[k]
        lon += values[k + 1]
        try:
            points.append(LatLon(lat / factor, lon / factor))
        except ValueError:
            raise PolylineError(k, "coordinate out of range") from None
    return points
