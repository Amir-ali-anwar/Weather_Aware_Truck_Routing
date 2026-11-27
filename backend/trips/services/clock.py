"""Real clock (implements domain.types.Clock). Tests use a FixedClock instead."""
from __future__ import annotations

import time
from datetime import datetime, timezone


class SystemClock:
    def now_utc(self) -> datetime:
        return datetime.now(timezone.utc)

    def monotonic(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)
