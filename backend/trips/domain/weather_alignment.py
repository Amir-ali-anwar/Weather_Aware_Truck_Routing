"""Weather snapping (BIA-6), nearest hour (BIA-5) and horizon cut-off (A-13)."""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from .types import GridKey, HourlyWeather, LatLon, WeatherSeries


def snap_key(point: LatLon, snap_deg: float) -> GridKey:
    return GridKey(round(point.lat / snap_deg), round(point.lon / snap_deg), snap_deg)


def nearest_hour(t: datetime) -> datetime:
    """Nearest whole UTC hour; an exact half hour goes to the later hour (BIA-5)."""
    if t.tzinfo is None:
        raise ValueError("time must be timezone-aware")
    t = t.astimezone(timezone.utc)
    floor = t.replace(minute=0, second=0, microsecond=0)
    return floor + timedelta(hours=1) if (t - floor) >= timedelta(minutes=30) else floor


def floor_hour(t: datetime) -> datetime:
    return t.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def is_usable(h: HourlyWeather | None) -> bool:
    if h is None:
        return False
    return any(
        v is not None and math.isfinite(v)
        for v in (h.sustained_wind_mph, h.rain_in_per_hr, h.snow_in_per_hr)
    )


def sample_at(series: WeatherSeries | None, t: datetime) -> HourlyWeather | None:
    """The forecast for the hour nearest `t`, or None (fetch failed, beyond horizon, missing).

    Never extrapolates, never copies the last available hour (A-13).
    """
    if series is None or series.fetch_failed or series.horizon_end_utc is None:
        return None
    hour = nearest_hour(t)
    if hour > series.horizon_end_utc:
        return None
    sample = series.hours.get(hour)
    return sample if is_usable(sample) else None
