"""Open-Meteo adapter on a recorded real response (M4, V-8/V-12) + failure handling."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from trips.config import HttpProviderConfig, OpenMeteoConfig
from trips.domain.types import Deadline, GridKey, HourlyWeather, LatLon, WeatherSeries
from trips.domain.weather_alignment import nearest_hour, sample_at, snap_key
from trips.providers.open_meteo import OpenMeteoWeatherProvider, normalize_location
from trips.providers.http import HttpTransport
from trips.tests.fakes.clock import FixedClock

FIX = Path(__file__).resolve().parent.parent / "fixtures" / "open_meteo" / "two_points_9d.json"
UTC = timezone.utc


def recorded():
    return json.loads(FIX.read_text(encoding="utf-8"))


def test_recorded_units_and_horizon():
    s = normalize_location(recorded()[0])
    assert len(s.hours) == 217
    first = min(s.hours)
    assert first.tzinfo is UTC
    assert s.horizon_end_utc == max(s.hours)
    h = s.hours[first]
    assert h.sustained_wind_mph is not None and h.rain_in_per_hr is not None and h.snow_in_per_hr is not None


def _loc(units, **cols):
    hours = ["2026-11-27T14:00", "2026-11-27T15:00"]
    hourly = {"time": hours}
    for name in ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall"):
        hourly[name] = cols.get(name, [1.0, 1.0])
    return {"hourly_units": units, "hourly": hourly}


OK_UNITS = {"wind_speed_10m": "mp/h", "wind_gusts_10m": "mp/h", "rain": "inch", "showers": "inch", "snowfall": "inch"}


def test_metric_units_converted():
    units = {"wind_speed_10m": "km/h", "wind_gusts_10m": "km/h", "rain": "mm", "showers": "mm", "snowfall": "cm"}
    s = normalize_location(_loc(units, wind_speed_10m=[16.09344, 0], rain=[12.7, 0], showers=[12.7, 0], snowfall=[2.54, 0]))
    h = s.hours[datetime(2026, 11, 27, 14, tzinfo=UTC)]
    assert h.sustained_wind_mph == pytest.approx(10.0)
    assert h.rain_in_per_hr == pytest.approx(1.0)  # rain + showers
    assert h.snow_in_per_hr == pytest.approx(1.0)


def test_unknown_unit_becomes_missing_not_guessed():
    units = dict(OK_UNITS, snowfall="furlongs")
    h = normalize_location(_loc(units)).hours[datetime(2026, 11, 27, 14, tzinfo=UTC)]
    assert h.snow_in_per_hr is None
    assert h.sustained_wind_mph == 1.0


def test_negative_clamped_and_null_missing():
    s = normalize_location(_loc(OK_UNITS, rain=[-0.2, None], showers=[0.0, 0.0]))
    assert s.hours[datetime(2026, 11, 27, 14, tzinfo=UTC)].rain_in_per_hr == 0.0
    assert s.hours[datetime(2026, 11, 27, 15, tzinfo=UTC)].rain_in_per_hr is None


def test_horizon_is_last_usable_hour():
    s = normalize_location(
        _loc(OK_UNITS, wind_speed_10m=[5, None], rain=[0, None], showers=[0, None], snowfall=[0, None])
    )
    assert s.horizon_end_utc == datetime(2026, 11, 27, 14, tzinfo=UTC)


# --- alignment -----------------------------------------------------------------------------

@pytest.mark.parametrize(
    "minute,expected_hour", [(20, 14), (29, 14), (30, 15), (40, 15)]
)
def test_nearest_hour_half_up(minute, expected_hour):
    assert nearest_hour(datetime(2026, 11, 27, 14, minute, tzinfo=UTC)).hour == expected_hour


def test_snap_key_0_1_deg():
    k = snap_key(LatLon(41.8781, -87.6298), 0.1)
    assert k.point == LatLon(41.9, -87.6)


def test_sample_beyond_horizon_is_none_never_copied():
    t0 = datetime(2026, 11, 27, 14, tzinfo=UTC)
    h = HourlyWeather(t0, 10, 15, 0, 0)
    s = WeatherSeries(hours={t0: h}, horizon_end_utc=t0)
    assert sample_at(s, t0 + timedelta(minutes=10)) == h
    assert sample_at(s, t0 + timedelta(hours=1)) is None
    assert sample_at(WeatherSeries({}, None, fetch_failed=True), t0) is None


# --- provider (mock transport) -----------------------------------------------------------------

def _provider(handler, batch_size=1):
    clock = FixedClock()
    cfg = OpenMeteoConfig(HttpProviderConfig("https://om.example/v1/forecast", 3, 10, 1, 2), batch_size, 2)
    transport = HttpTransport("open_meteo", httpx.Client(transport=httpx.MockTransport(handler)), cfg.http, clock)
    return OpenMeteoWeatherProvider(cfg, transport, ThreadPoolExecutor(2)), clock


KEYS = [GridKey(419, -876, 0.1), GridKey(397, -1050, 0.1)]
START = datetime(2026, 11, 27, 1, tzinfo=UTC)


def test_batches_and_maps_locations_in_order():
    rec = recorded()

    def handler(req):
        lat = req.url.params["latitude"]
        return httpx.Response(200, json=rec[0] if lat.startswith("39.7") else rec[1])

    provider, clock = _provider(handler, batch_size=1)
    res = provider.get_hourly(KEYS, START, START + timedelta(hours=48), Deadline.after(clock, 20))
    assert set(res.series) == set(KEYS)
    assert res.failed_count == 0


def test_partial_failure_marks_only_failed_keys():
    rec = recorded()

    def handler(req):
        if req.url.params["latitude"].startswith("41.9"):
            return httpx.Response(503)
        return httpx.Response(200, json=rec[1])

    provider, clock = _provider(handler, batch_size=1)
    res = provider.get_hourly(KEYS, START, START + timedelta(hours=48), Deadline.after(clock, 20))
    assert res.failed_count == 1 and not res.all_failed
    assert res.series[KEYS[0]].fetch_failed


def test_total_failure_never_raises():
    provider, clock = _provider(lambda req: httpx.Response(500), batch_size=5)
    res = provider.get_hourly(KEYS, START, START + timedelta(hours=48), Deadline.after(clock, 20))
    assert res.all_failed


def test_location_count_mismatch_fails_chunk():
    provider, clock = _provider(lambda req: httpx.Response(200, json=[recorded()[0]]), batch_size=5)
    assert provider.get_hourly(KEYS, START, START, Deadline.after(clock, 20)).all_failed
