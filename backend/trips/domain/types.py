"""Domain value types (pure stdlib, BA-1). Frozen dataclasses + enums + time primitives."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, IntEnum
from typing import Protocol


# --- time primitives (BIA-3 rev.) -----------------------------------------------------

class Clock(Protocol):
    def now_utc(self) -> datetime: ...

    def monotonic(self) -> float: ...

    def sleep(self, seconds: float) -> None: ...


@dataclass(frozen=True)
class Deadline:
    expires_at_monotonic: float

    @classmethod
    def after(cls, clock: Clock, seconds: float) -> "Deadline":
        return cls(clock.monotonic() + seconds)

    def remaining(self, clock: Clock) -> float:
        return max(0.0, self.expires_at_monotonic - clock.monotonic())

    def expired(self, clock: Clock) -> bool:
        return self.remaining(clock) <= 0.0


# --- geometry ---------------------------------------------------------------------------

@dataclass(frozen=True)
class LatLon:
    lat: float
    lon: float

    def __post_init__(self) -> None:
        if not (math.isfinite(self.lat) and math.isfinite(self.lon)):
            raise ValueError("coordinates must be finite")
        if not (-90 <= self.lat <= 90 and -180 <= self.lon <= 180):
            raise ValueError("coordinates out of range")


# --- vehicle (D-011, D-015) -------------------------------------------------------------

@dataclass(frozen=True)
class WeightBreakdown:
    cargo_lb: float
    empty_truck_lb: float
    gross_lb: float


@dataclass(frozen=True)
class VehicleProfile:
    """What the router receives: GROSS weight + dimensions (D-011)."""

    gross_weight_lb: float
    height_in: int
    width_in: int
    length_in: int


@dataclass(frozen=True)
class RiskContext:
    """What the risk engine receives: CARGO weight only (D-011)."""

    cargo_weight_lb: float


# --- routes -----------------------------------------------------------------------------

class RouteNoticeKind(Enum):
    RESTRICTION_VIOLATION = "restriction_violation"
    OTHER = "other"


@dataclass(frozen=True)
class RouteNotice:
    kind: RouteNoticeKind
    code: str
    severity: str


@dataclass(frozen=True)
class SpanTiming:
    """One provider timing span: covers points [offset, next span's offset] (D-016).

    `duration_s` / `length_m` may be None or non-finite when the provider data is bad;
    validation (route_profile.validate_timing) rejects such routes, never repairs them.
    """

    offset: int
    length_m: float | None
    duration_s: float | None


@dataclass(frozen=True)
class RawRoute:
    """A provider route normalized to domain units; not yet validated."""

    provider_index: int
    points: tuple[LatLon, ...]
    spans: tuple[SpanTiming, ...] | None
    length_m: float
    duration_s: float | None
    departure_utc: datetime
    arrival_utc: datetime | None
    label_names: tuple[str, ...] = ()
    notices: tuple[RouteNotice, ...] = ()


@dataclass(frozen=True)
class RoutingResult:
    routes: tuple[RawRoute, ...]


@dataclass(frozen=True)
class RouteProfile:
    """A timing-validated route: cumulative miles/seconds per point (BA-12)."""

    route: RawRoute
    cum_miles: tuple[float, ...]
    cum_seconds: tuple[float, ...]

    @property
    def length_mi(self) -> float:
        return self.cum_miles[-1]

    @property
    def duration_s(self) -> float:
        return self.cum_seconds[-1]


# --- risk -------------------------------------------------------------------------------

class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def api_name(self) -> str:
        return self.name.lower()


class WeatherStatus(Enum):
    COMPLETE = "complete"
    INCOMPLETE = "incomplete"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True, order=True)
class GridKey:
    """Snapped weather location (BIA-6): integer cell indices at `snap_deg` resolution."""

    lat_idx: int
    lon_idx: int
    snap_deg: float

    @property
    def point(self) -> LatLon:
        return LatLon(round(self.lat_idx * self.snap_deg, 6), round(self.lon_idx * self.snap_deg, 6))


@dataclass(frozen=True)
class HourlyWeather:
    """Normalized weather for one hour; every value may be missing (A-8, A-9, D-014)."""

    time_utc: datetime
    sustained_wind_mph: float | None
    gust_mph: float | None
    rain_in_per_hr: float | None
    snow_in_per_hr: float | None


@dataclass(frozen=True)
class WeatherSeries:
    hours: dict  # datetime (aware UTC, on the hour) -> HourlyWeather
    horizon_end_utc: datetime | None  # last hour with any usable value (A-13)
    fetch_failed: bool = False


@dataclass(frozen=True)
class WeatherBatchResult:
    series: dict  # GridKey -> WeatherSeries

    @property
    def all_failed(self) -> bool:
        return bool(self.series) and all(s.fetch_failed for s in self.series.values())

    @property
    def failed_count(self) -> int:
        return sum(1 for s in self.series.values() if s.fetch_failed)


@dataclass(frozen=True)
class Notice:
    code: str
    severity: str  # "info" | "warning"
    message: str
    details: dict = field(default_factory=dict)
