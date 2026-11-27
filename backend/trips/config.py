"""Typed application configuration (BA-6, BIA §5.7).

`load_app_config(env)` turns raw environment strings into frozen dataclasses and
validates them once at startup. Services receive these objects; nothing else reads
environment variables or Django settings directly.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


class ConfigError(ValueError):
    """Raised at startup when configuration is invalid (fail fast)."""


@dataclass(frozen=True)
class Secret:
    """Wraps a credential so it is never printed by repr()/str() or logs."""

    value: str

    def __repr__(self) -> str:
        return "Secret(***)" if self.value else "Secret(<empty>)"

    __str__ = __repr__

    def __bool__(self) -> bool:
        return bool(self.value)


@dataclass(frozen=True)
class VehicleConfig:
    max_gross_lb: int
    empty_truck_lb: int
    height_in: int
    width_in: int
    length_in: int

    @property
    def max_cargo_lb(self) -> int:
        return self.max_gross_lb - self.empty_truck_lb


@dataclass(frozen=True)
class PlanningConfig:
    departure_max_days: int
    departure_grace_min: int
    timing_tolerance_pct: float
    weather_snap_deg: float
    display_simplify_m: float
    plan_budget_s: float
    same_location_threshold_mi: float


@dataclass(frozen=True)
class HeatmapConfig:
    max_cells: int
    cell_deg_steps: tuple[float, ...]
    buffer_mi: float
    hours: int
    heatmap_budget_s: float
    max_polyline_points: int
    max_polyline_chars: int


@dataclass(frozen=True)
class HttpProviderConfig:
    url: str
    connect_s: float
    read_s: float
    retry_max: int
    backoff_cap_s: float


@dataclass(frozen=True)
class HereConfig:
    api_key: Secret
    http: HttpProviderConfig


@dataclass(frozen=True)
class OpenMeteoConfig:
    http: HttpProviderConfig
    batch_size: int
    max_workers: int


@dataclass(frozen=True)
class MapboxGeocodingConfig:
    token: Secret
    http: HttpProviderConfig
    country: str = "us"


@dataclass(frozen=True)
class AppConfig:
    debug: bool
    vehicle: VehicleConfig
    planning: PlanningConfig
    heatmap: HeatmapConfig
    here: HereConfig
    open_meteo: OpenMeteoConfig
    mapbox: MapboxGeocodingConfig


# --- parsing helpers -------------------------------------------------------------

def _get(env: Mapping[str, str], name: str, default: str | None = None) -> str:
    raw = env.get(name)
    if raw is None:
        # Windows upper-cases environment variable names (os.environ), e.g. "Api_key" → "API_KEY".
        raw = env.get(name.upper())
    if raw is None or raw.strip() == "":
        if default is None:
            return ""
        return default
    return raw.strip()


def _int(env: Mapping[str, str], name: str, default: int) -> int:
    try:
        return int(_get(env, name, str(default)))
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer") from exc


def _float(env: Mapping[str, str], name: str, default: float) -> float:
    try:
        return float(_get(env, name, str(default)))
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number") from exc


def parse_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _secret(env: Mapping[str, str], *names: str) -> Secret:
    """First non-empty variable wins. Extra names are legacy aliases."""
    for name in names:
        value = _get(env, name)
        if value:
            return Secret(value)
    return Secret("")


# --- loader ----------------------------------------------------------------------

def load_app_config(env: Mapping[str, str]) -> AppConfig:
    debug = parse_bool(_get(env, "DJANGO_DEBUG", "false"))
    connect_s = _float(env, "HTTP_CONNECT_TIMEOUT_S", 3)
    retry_max = _int(env, "HTTP_RETRY_MAX", 1)
    backoff_cap = _float(env, "HTTP_RETRY_BACKOFF_CAP_S", 2)

    vehicle = VehicleConfig(
        max_gross_lb=_int(env, "MAX_GROSS_VEHICLE_WEIGHT_LB", 80000),
        empty_truck_lb=_int(env, "EMPTY_TRUCK_WEIGHT_LB", 35000),
        height_in=_int(env, "TRUCK_HEIGHT_IN", 162),
        width_in=_int(env, "TRUCK_WIDTH_IN", 102),
        length_in=_int(env, "TRUCK_LENGTH_IN", 840),
    )
    planning = PlanningConfig(
        departure_max_days=_int(env, "DEPARTURE_MAX_DAYS_AHEAD", 7),
        departure_grace_min=_int(env, "DEPARTURE_PAST_GRACE_MIN", 15),
        timing_tolerance_pct=_float(env, "ROUTE_TIMING_TOLERANCE_PCT", 5),
        weather_snap_deg=_float(env, "WEATHER_SNAP_DEG", 0.1),
        display_simplify_m=_float(env, "DISPLAY_SIMPLIFY_TOLERANCE_M", 15),
        plan_budget_s=_float(env, "PLAN_TIME_BUDGET_S", 25),
        same_location_threshold_mi=_float(env, "SAME_LOCATION_THRESHOLD_MI", 1),
    )
    steps_raw = _get(env, "HEATMAP_CELL_DEG_STEPS", "0.25,0.5")  # S-6
    try:
        steps = tuple(float(s) for s in steps_raw.split(",") if s.strip())
    except ValueError as exc:
        raise ConfigError("HEATMAP_CELL_DEG_STEPS must be comma-separated numbers") from exc
    heatmap = HeatmapConfig(
        max_cells=_int(env, "HEATMAP_MAX_CELLS", 400),
        cell_deg_steps=steps,
        buffer_mi=_float(env, "HEATMAP_BUFFER_MI", 20),
        hours=48,
        heatmap_budget_s=_float(env, "HEATMAP_TIME_BUDGET_S", 20),
        max_polyline_points=_int(env, "HEATMAP_MAX_POLYLINE_POINTS", 20000),
        max_polyline_chars=_int(env, "HEATMAP_MAX_POLYLINE_CHARS", 200000),
    )
    here = HereConfig(
        # `Api_key` is the legacy name used in the owner's existing backend/.env (T2.00).
        api_key=_secret(env, "HERE_API_KEY", "Api_key"),
        http=HttpProviderConfig(
            url=_get(env, "HERE_ROUTING_URL", "https://router.hereapi.com/v8/routes"),
            connect_s=connect_s,
            read_s=_float(env, "HERE_READ_TIMEOUT_S", 10),
            retry_max=retry_max,
            backoff_cap_s=backoff_cap,
        ),
    )
    open_meteo = OpenMeteoConfig(
        http=HttpProviderConfig(
            url=_get(env, "OPEN_METEO_URL", "https://api.open-meteo.com/v1/forecast"),
            connect_s=connect_s,
            read_s=_float(env, "OPEN_METEO_READ_TIMEOUT_S", 10),
            retry_max=retry_max,
            backoff_cap_s=backoff_cap,
        ),
        batch_size=_int(env, "WEATHER_BATCH_SIZE", 100),
        max_workers=_int(env, "WEATHER_MAX_WORKERS", 4),
    )
    mapbox = MapboxGeocodingConfig(
        token=_secret(env, "MAPBOX_GEOCODING_TOKEN"),
        http=HttpProviderConfig(
            url=_get(env, "MAPBOX_GEOCODING_URL", "https://api.mapbox.com/search/geocode/v6/forward"),
            connect_s=connect_s,
            read_s=_float(env, "MAPBOX_READ_TIMEOUT_S", 4),
            retry_max=0,  # BIA §10.2: no retry for geocoding
            backoff_cap_s=0,
        ),
    )
    config = AppConfig(debug, vehicle, planning, heatmap, here, open_meteo, mapbox)
    validate_app_config(config)
    return config


def validate_app_config(config: AppConfig) -> None:
    v = config.vehicle
    if v.max_gross_lb <= v.empty_truck_lb:
        raise ConfigError("MAX_GROSS_VEHICLE_WEIGHT_LB must be greater than EMPTY_TRUCK_WEIGHT_LB")
    steps = config.heatmap.cell_deg_steps
    if not steps or any(s <= 0 for s in steps) or list(steps) != sorted(set(steps)):
        raise ConfigError("HEATMAP_CELL_DEG_STEPS must be positive and strictly ascending")
    for name, http in (
        ("HERE", config.here.http),
        ("OPEN_METEO", config.open_meteo.http),
        ("MAPBOX", config.mapbox.http),
    ):
        if http.connect_s <= 0 or http.read_s <= 0:
            raise ConfigError(f"{name} timeouts must be positive")
        if http.retry_max not in (0, 1):
            raise ConfigError("HTTP_RETRY_MAX must be 0 or 1")
    if not config.debug:
        missing = [
            name
            for name, secret in (
                ("HERE_API_KEY", config.here.api_key),
                ("MAPBOX_GEOCODING_TOKEN", config.mapbox.token),
            )
            if not secret
        ]
        if missing:
            raise ConfigError(f"Missing required secrets in production: {', '.join(missing)}")
