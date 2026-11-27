"""Application errors: user-facing outcomes with a fixed code, status and message (BA-4).

Messages are fixed per code and never contain provider URLs, keys or bodies (BA §8).
"""
from __future__ import annotations

from typing import Any

MESSAGES: dict[str, str] = {
    "VALIDATION_ERROR": "Some inputs are invalid.",
    "SAME_LOCATION": "Origin and destination are the same place.",
    "NO_TRUCK_ROUTE": "No truck route was found between these locations.",
    "NO_TRUCK_VALID_ROUTE": "No truck-legal route was found for this vehicle's weight and dimensions.",
    "HEATMAP_AREA_TOO_LARGE": "The route corridor is too large for the weather heatmap.",
    "RATE_LIMITED": "Too many requests. Please wait and try again.",
    "ROUTE_TIMING_UNAVAILABLE": "Route timing could not be verified, so no route can be shown.",
    "ROUTING_PROVIDER_UNAVAILABLE": "The truck routing service is unavailable. Please try again later.",
    "GEOCODING_PROVIDER_UNAVAILABLE": "Address search is unavailable. Please try again later.",
    "WEATHER_PROVIDER_UNAVAILABLE": "Weather data is unavailable for this trip. Please try again later.",
    "INTERNAL_ERROR": "Something went wrong. Please try again.",
}


class AppError(Exception):
    code: str = "INTERNAL_ERROR"
    http_status: int = 500

    def __init__(self, details: dict[str, Any] | None = None) -> None:
        super().__init__(self.code)
        self.details: dict[str, Any] = details or {}

    @property
    def message(self) -> str:
        return MESSAGES[self.code]


class SameLocation(AppError):
    code, http_status = "SAME_LOCATION", 422


class NoTruckRoute(AppError):
    code, http_status = "NO_TRUCK_ROUTE", 422


class NoTruckValidRoute(AppError):
    code, http_status = "NO_TRUCK_VALID_ROUTE", 422


class HeatmapAreaTooLarge(AppError):
    code, http_status = "HEATMAP_AREA_TOO_LARGE", 422


class RouteTimingUnavailable(AppError):
    code, http_status = "ROUTE_TIMING_UNAVAILABLE", 502


class RoutingUnavailable(AppError):
    code, http_status = "ROUTING_PROVIDER_UNAVAILABLE", 503


class GeocodingUnavailable(AppError):
    code, http_status = "GEOCODING_PROVIDER_UNAVAILABLE", 503


class WeatherUnavailable(AppError):
    code, http_status = "WEATHER_PROVIDER_UNAVAILABLE", 503
