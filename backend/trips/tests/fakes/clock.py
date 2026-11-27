from datetime import datetime, timedelta, timezone


class FixedClock:
    """Deterministic clock for tests: sleep() advances time instead of waiting."""

    def __init__(self, now: datetime | None = None) -> None:
        self._now = now or datetime(2026, 11, 27, 14, 0, tzinfo=timezone.utc)
        self._mono = 1000.0
        self.slept: list[float] = []

    def now_utc(self) -> datetime:
        return self._now

    def monotonic(self) -> float:
        return self._mono

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self._mono += seconds
        self._now += timedelta(seconds=seconds)
