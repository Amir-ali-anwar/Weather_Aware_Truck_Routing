"""Open-Meteo hourly forecast adapter (BIA §6.3). Verified in M4 (one recorded request):

- multi-location `latitude=a,b&longitude=c,d` returns a JSON **array** (single location → object)
- `start_hour` / `end_hour` (UTC, `YYYY-MM-DDTHH:MM`) limit the window
- units: wind `mp/h`, rain/showers/snowfall `inch`; times naive ISO in GMT (V-8)
- grid ≈ 0.05–0.08°, finer than our 0.1° snapping (V-12)
V-11 (max locations per request / quota counting) is still unverified → batch size stays configurable.
"""
from __future__ import annotations

import contextvars
import logging
import math
from concurrent.futures import Executor
from datetime import datetime, timezone
from typing import Any, Sequence

from trips.config import OpenMeteoConfig
from trips.domain.types import Deadline, GridKey, HourlyWeather, WeatherBatchResult, WeatherSeries
from trips.domain.weather_alignment import is_usable

from .errors import ProviderBadResponse, ProviderError
from .http import HttpTransport

log = logging.getLogger(__name__)
PROVIDER = "open_meteo"
HOURLY = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"

_WIND_TO_MPH = {"mp/h": 1.0, "mph": 1.0, "km/h": 1 / 1.609344, "m/s": 2.2369362921, "kn": 1.150779448}
_PRECIP_TO_IN = {"inch": 1.0, "in": 1.0, "mm": 1 / 25.4, "cm": 1 / 2.54}


def _convert(value: Any, factor: float | None, name: str) -> float | None:
    if factor is None or value is None or isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    if value < 0:
        log.warning("negative %s clamped to 0", name)
        value = 0.0
    return float(value) * factor


def _parse_hour(raw: Any) -> datetime | None:
    if not isinstance(raw, str):
        return None
    try:
        t = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return (t.replace(tzinfo=timezone.utc) if t.tzinfo is None else t.astimezone(timezone.utc)).replace(
        minute=0, second=0, microsecond=0
    )


def normalize_location(loc: Any) -> WeatherSeries:
    if not isinstance(loc, dict) or not isinstance(loc.get("hourly"), dict):
        raise ProviderBadResponse(PROVIDER, "missing hourly block")
    hourly, units = loc["hourly"], loc.get("hourly_units") or {}
    times = hourly.get("time")
    if not isinstance(times, list):
        raise ProviderBadResponse(PROVIDER, "missing hourly.time")
    wind_f = _WIND_TO_MPH.get(units.get("wind_speed_10m"))
    gust_f = _WIND_TO_MPH.get(units.get("wind_gusts_10m"))
    rain_f = _PRECIP_TO_IN.get(units.get("rain"))
    shower_f = _PRECIP_TO_IN.get(units.get("showers"))
    snow_f = _PRECIP_TO_IN.get(units.get("snowfall"))  # unknown unit → None (A-9), never a guess

    def col(name: str) -> list:
        values = hourly.get(name)
        return values if isinstance(values, list) and len(values) == len(times) else [None] * len(times)

    wind, gust, rain, showers, snow = (col(n) for n in HOURLY.split(","))
    hours: dict[datetime, HourlyWeather] = {}
    horizon: datetime | None = None
    for i, raw_t in enumerate(times):
        t = _parse_hour(raw_t)
        if t is None:
            continue
        r = _convert(rain[i], rain_f, "rain")
        s = _convert(showers[i], shower_f, "showers")
        h = HourlyWeather(
            time_utc=t,
            sustained_wind_mph=_convert(wind[i], wind_f, "wind"),
            gust_mph=_convert(gust[i], gust_f, "gust"),
            rain_in_per_hr=None if r is None or s is None else r + s,
            snow_in_per_hr=_convert(snow[i], snow_f, "snowfall"),
        )
        hours[t] = h
        if is_usable(h) and (horizon is None or t > horizon):
            horizon = t
    return WeatherSeries(hours=hours, horizon_end_utc=horizon)


def _failed() -> WeatherSeries:
    return WeatherSeries(hours={}, horizon_end_utc=None, fetch_failed=True)


class OpenMeteoWeatherProvider:
    def __init__(self, cfg: OpenMeteoConfig, transport: HttpTransport, executor: Executor) -> None:
        self._cfg = cfg
        self._transport = transport
        self._executor = executor

    def _fetch_chunk(self, keys: Sequence[GridKey], start: datetime, end: datetime, deadline: Deadline) -> dict:
        params = [
            ("latitude", ",".join(f"{k.point.lat:.4f}" for k in keys)),
            ("longitude", ",".join(f"{k.point.lon:.4f}" for k in keys)),
            ("hourly", HOURLY),
            ("wind_speed_unit", "mph"),
            ("precipitation_unit", "inch"),
            ("timezone", "UTC"),
            ("start_hour", start.strftime("%Y-%m-%dT%H:%M")),
            ("end_hour", end.strftime("%Y-%m-%dT%H:%M")),
        ]
        try:
            body = self._transport.get_json(self._cfg.http.url, params, deadline)
            locations = body if isinstance(body, list) else [body]
            if len(locations) != len(keys):
                raise ProviderBadResponse(PROVIDER, "location count mismatch")
            return {k: normalize_location(loc) for k, loc in zip(keys, locations)}
        except ProviderError as exc:
            log.warning("weather chunk failed (%d keys): %s", len(keys), type(exc).__name__)
            return {k: _failed() for k in keys}

    def get_hourly(
        self, points: Sequence[GridKey], start_utc: datetime, end_utc: datetime, deadline: Deadline
    ) -> WeatherBatchResult:
        """Never raises for partial or total failure: failed keys carry fetch_failed=True."""
        keys = sorted(set(points))
        if not keys:
            return WeatherBatchResult(series={})
        start = start_utc.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
        end = end_utc.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
        size = max(1, self._cfg.batch_size)
        chunks = [keys[i : i + size] for i in range(0, len(keys), size)]
        futures = [
            # copy_context so the request id reaches log lines from executor threads
            self._executor.submit(contextvars.copy_context().run, self._fetch_chunk, chunk, start, end, deadline)
            for chunk in chunks
        ]
        series: dict[GridKey, WeatherSeries] = {}
        for chunk, fut in zip(chunks, futures):
            try:
                series.update(fut.result())
            except Exception:  # defensive: a crashed chunk degrades, never crashes the request
                log.exception("weather chunk crashed")
                series.update({k: _failed() for k in chunk})
        return WeatherBatchResult(series=series)
