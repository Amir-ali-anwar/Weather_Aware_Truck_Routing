"""Composition root (BA-2, BIA-4): the only module that names concrete adapters.

Built lazily on first use inside a worker process (never at import time), with a pid
guard for forked workers. Exactly one routing adapter; no fallback, no car mode (A-12).
"""
from __future__ import annotations

import atexit
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Iterator

import httpx
from django.conf import settings

from trips.config import AppConfig
from trips.providers.here_routing import HereTruckRoutingProvider
from trips.providers.http import HttpTransport
from trips.providers.mapbox_geocoding import MapboxGeocodingProvider
from trips.services.geocode_service import GeocodeService
from trips.services.heatmap_service import HeatmapService
from trips.providers.open_meteo import OpenMeteoWeatherProvider
from trips.services.clock import SystemClock
from trips.services.trip_planner import TripPlanner


@dataclass
class Container:
    config: AppConfig
    clock: Any
    trip_planner: Any
    heatmap_service: Any = None
    geocode_service: Any = None
    pid: int = field(default_factory=os.getpid)
    _closers: list = field(default_factory=list)

    def close(self) -> None:
        while self._closers:
            try:
                self._closers.pop()()
            except Exception:  # pragma: no cover - best effort on shutdown
                pass


def build_container(config: AppConfig) -> Container:
    clock = SystemClock()
    here_transport = HttpTransport("here", httpx.Client(), config.here.http, clock)
    om_transport = HttpTransport("open_meteo", httpx.Client(), config.open_meteo.http, clock)
    executor = ThreadPoolExecutor(max_workers=config.open_meteo.max_workers, thread_name_prefix="weather")
    routing = HereTruckRoutingProvider(config.here, here_transport)
    weather = OpenMeteoWeatherProvider(config.open_meteo, om_transport, executor)
    mb_transport = HttpTransport("mapbox_geocoding", httpx.Client(), config.mapbox.http, clock)
    container = Container(
        config=config,
        clock=clock,
        trip_planner=TripPlanner(routing, weather, clock, config.planning, config.vehicle),
        heatmap_service=HeatmapService(weather, clock, config.heatmap),
        geocode_service=GeocodeService(MapboxGeocodingProvider(config.mapbox, mb_transport), clock),
    )
    container._closers += [
        here_transport.close,
        om_transport.close,
        mb_transport.close,
        lambda: executor.shutdown(wait=True, cancel_futures=True),
    ]
    container.weather_provider = weather  # reused by later services
    container.om_executor = executor
    return container


_lock = threading.Lock()
_container: Container | None = None


def get_container() -> Container:
    global _container
    c = _container
    if c is not None and c.pid == os.getpid():
        return c
    with _lock:
        if _container is None or _container.pid != os.getpid():
            # An inherited container (fork) is dropped without closing the parent's sockets.
            _container = build_container(settings.APP_CONFIG)
        return _container


def shutdown() -> None:
    global _container
    with _lock:
        if _container is not None and _container.pid == os.getpid():
            _container.close()
        _container = None


@contextmanager
def override_container(container: Container) -> Iterator[Container]:
    global _container
    previous = _container
    _container = container
    try:
        yield container
    finally:
        _container = previous


atexit.register(shutdown)
