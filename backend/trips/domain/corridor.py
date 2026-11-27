"""Heatmap corridor cells and the cell-size ladder (BA-9, BIA-15). Never truncated."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

from .geometry import haversine_m, interpolate
from .types import GridKey, LatLon

SAMPLE_STEP_M = 5_000.0
M_PER_MI = 1609.344


@dataclass(frozen=True)
class Cell:
    i: int  # latitude index: cell covers [i*d, (i+1)*d)
    j: int  # longitude index
    deg: float

    @property
    def centre(self) -> LatLon:
        return LatLon((self.i + 0.5) * self.deg, (self.j + 0.5) * self.deg)

    @property
    def weather_key(self) -> GridKey:
        # GridKey.point = idx * snap → with snap = d/2 and idx = 2i+1 this is the cell centre.
        return GridKey(2 * self.i + 1, 2 * self.j + 1, self.deg / 2)

    def ring(self) -> list[tuple[float, float]]:
        """GeoJSON [lon, lat] ring, closed."""
        d = self.deg
        lat0, lon0 = self.i * d, self.j * d
        pts = [(lon0, lat0), (lon0 + d, lat0), (lon0 + d, lat0 + d), (lon0, lat0 + d), (lon0, lat0)]
        return [(round(x, 5), round(y, 5)) for x, y in pts]


@dataclass(frozen=True)
class CorridorChoice:
    cells: tuple[Cell, ...]
    cell_deg: float
    reduced: bool


@dataclass(frozen=True)
class AreaTooLarge:
    required_cells: int
    max_cells: int


def _samples(route: Sequence[LatLon]) -> list[LatLon]:
    out = [route[0]]
    for a, b in zip(route, route[1:]):
        d = haversine_m(a, b)
        n = int(d // SAMPLE_STEP_M)
        for k in range(1, n + 1):
            out.append(interpolate(a, b, k / (n + 1)))
        out.append(b)
    return out


def build_cells(routes: Sequence[Sequence[LatLon]], cell_deg: float, buffer_mi: float) -> list[Cell]:
    """Cells whose centre lies within `buffer_mi` of any route (sampled every ~5 km)."""
    buffer_m = buffer_mi * M_PER_MI
    lat_pad = buffer_m / 111_320.0
    cells: set[tuple[int, int]] = set()
    for route in routes:
        for p in _samples(route):
            lon_pad = lat_pad / max(0.2, math.cos(math.radians(p.lat)))
            i_lo, i_hi = math.floor((p.lat - lat_pad) / cell_deg), math.floor((p.lat + lat_pad) / cell_deg)
            j_lo, j_hi = math.floor((p.lon - lon_pad) / cell_deg), math.floor((p.lon + lon_pad) / cell_deg)
            for i in range(i_lo, i_hi + 1):
                for j in range(j_lo, j_hi + 1):
                    if (i, j) in cells:
                        continue
                    c = LatLon((i + 0.5) * cell_deg, (j + 0.5) * cell_deg)
                    if haversine_m(p, c) <= buffer_m:
                        cells.add((i, j))
    return [Cell(i, j, cell_deg) for i, j in sorted(cells)]


def choose_cells(
    routes: Sequence[Sequence[LatLon]], steps: Sequence[float], max_cells: int, buffer_mi: float
) -> CorridorChoice | AreaTooLarge:
    required = 0
    for k, step in enumerate(steps):
        cells = build_cells(routes, step, buffer_mi)
        if len(cells) <= max_cells:
            return CorridorChoice(tuple(cells), step, reduced=k > 0)
        required = len(cells)
    return AreaTooLarge(required, max_cells)
