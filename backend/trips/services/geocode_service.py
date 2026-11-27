"""GET /geocode use case (BIA §5.3)."""
from __future__ import annotations

import logging

from trips.domain.types import Clock, Deadline
from trips.errors import GeocodingUnavailable
from trips.providers.errors import ProviderError

log = logging.getLogger(__name__)
GEOCODE_BUDGET_S = 6.0


class GeocodeService:
    def __init__(self, provider, clock: Clock) -> None:
        self._provider = provider
        self._clock = clock

    def search(self, query: str, limit: int):
        try:
            return self._provider.search(query, limit, Deadline.after(self._clock, GEOCODE_BUDGET_S))
        except ProviderError as exc:
            log.warning("geocoding failed: %s", type(exc).__name__)
            raise GeocodingUnavailable() from None
