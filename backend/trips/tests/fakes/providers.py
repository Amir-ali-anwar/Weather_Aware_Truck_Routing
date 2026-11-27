"""Fake providers for service/API tests (no network)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from trips.domain.types import HourlyWeather, WeatherBatchResult, WeatherSeries
from trips.providers.errors import ProviderError
from trips.providers.here_routing import parse_response

FIX = Path(__file__).resolve().parent.parent / "fixtures"


class FakeRouting:
    def __init__(self, fixture: str = "R-4b-chicago-denver-speed-spans-alternatives", error: ProviderError | None = None):
        self.fixture = fixture
        self.error = error
        self.calls = []

    def get_routes(self, origin, destination, departure_utc, vehicle, max_alternatives, deadline):
        self.calls.append({"vehicle": vehicle, "departure_utc": departure_utc})
        if self.error:
            raise self.error
        return parse_response(json.loads((FIX / "here" / f"{self.fixture}.json").read_text(encoding="utf-8")))


class FakeWeather:
    """Constant weather for every key/hour; `fail` marks every key failed; `hours` limits the horizon."""

    def __init__(self, wind=10.0, rain=0.0, snow=0.0, fail=False, hours: int | None = None, missing_snow=False, empty=False):
        self.wind, self.rain, self.snow = wind, rain, snow
        self.fail, self.hours, self.missing_snow, self.empty = fail, hours, missing_snow, empty
        self.calls = []

    def get_hourly(self, points, start_utc: datetime, end_utc: datetime, deadline):
        self.calls.append((len(points), start_utc, end_utc))
        series = {}
        for key in points:
            if self.fail:
                series[key] = WeatherSeries({}, None, fetch_failed=True)
                continue
            total = int((end_utc - start_utc).total_seconds() // 3600) + 1
            n = total if self.hours is None else min(total, self.hours)
            hours = {}
            for h in range(n):
                t = start_utc + timedelta(hours=h)
                if self.empty:
                    hours[t] = HourlyWeather(t, None, None, None, None)
                else:
                    hours[t] = HourlyWeather(t, self.wind, self.wind + 5, self.rain, None if self.missing_snow else self.snow)
            horizon = None if self.empty or not hours else max(hours)
            series[key] = WeatherSeries(hours, horizon)
        return WeatherBatchResult(series)
