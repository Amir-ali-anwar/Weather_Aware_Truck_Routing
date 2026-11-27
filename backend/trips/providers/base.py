"""Provider interfaces (BIA §6.1). Only domain types cross them."""
from __future__ import annotations

from datetime import datetime
from typing import Protocol

from typing import Sequence

from trips.domain.types import Deadline, GridKey, LatLon, RoutingResult, VehicleProfile, WeatherBatchResult


class RoutingProvider(Protocol):
    def get_routes(
        self,
        origin: LatLon,
        destination: LatLon,
        departure_utc: datetime,
        vehicle: VehicleProfile,
        max_alternatives: int,
        deadline: Deadline,
    ) -> RoutingResult: ...


class WeatherProvider(Protocol):
    def get_hourly(
        self, points: Sequence[GridKey], start_utc: datetime, end_utc: datetime, deadline: Deadline
    ) -> WeatherBatchResult:
        """Never raises for partial failure; failed keys carry fetch_failed."""
        ...
