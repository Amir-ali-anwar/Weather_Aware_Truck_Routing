"""HTTP transport per provider: timeouts, transient-only retry, redaction, logging (BA-7, BIA §10.2)."""
from __future__ import annotations

import logging
import time
from typing import Any, Mapping

import httpx

from trips.config import HttpProviderConfig
from trips.domain.types import Clock, Deadline

from .errors import (
    ProviderAuthError,
    ProviderBadResponse,
    ProviderConnectionError,
    ProviderError,
    ProviderRateLimited,
    ProviderRequestRejected,
    ProviderTimeout,
    ProviderUnavailable,
)

log = logging.getLogger("trips.providers.http")

_TRANSIENT_STATUS = {500, 502, 503, 504}
_DEFAULT_BACKOFF_S = 0.5


def _retry_after(response: httpx.Response) -> float | None:
    raw = response.headers.get("Retry-After")
    try:
        return float(raw) if raw is not None else None
    except ValueError:
        return None


class HttpTransport:
    def __init__(self, provider: str, client: httpx.Client, cfg: HttpProviderConfig, clock: Clock) -> None:
        self.provider = provider
        self._client = client
        self._cfg = cfg
        self._clock = clock

    def close(self) -> None:
        self._client.close()

    def get_json(self, url: str, params: Mapping[str, Any] | list[tuple[str, Any]], deadline: Deadline) -> Any:
        attempt = 0
        while True:
            attempt += 1
            remaining = deadline.remaining(self._clock)
            if remaining <= 0:
                raise ProviderTimeout(self.provider, "request deadline expired")
            timeout = httpx.Timeout(
                connect=min(self._cfg.connect_s, remaining),
                read=min(self._cfg.read_s, remaining),
                write=min(self._cfg.read_s, remaining),
                pool=min(self._cfg.connect_s, remaining),
            )
            started = time.monotonic()
            status: int | None = None
            try:
                response = self._client.get(url, params=params, timeout=timeout)
                status = response.status_code
                return self._handle(response)
            except ProviderError as exc:
                wait = self._retry_wait(exc, attempt, deadline)
                if wait is None:
                    raise
                self._clock.sleep(wait)
            except httpx.TimeoutException:
                exc = ProviderTimeout(self.provider, "timeout")
                wait = self._retry_wait(exc, attempt, deadline)
                if wait is None:
                    raise exc from None
                self._clock.sleep(wait)
            except httpx.TransportError:
                exc2 = ProviderConnectionError(self.provider, "connection error")
                wait = self._retry_wait(exc2, attempt, deadline)
                if wait is None:
                    raise exc2 from None
                self._clock.sleep(wait)
            finally:
                # Redaction: only the URL path is logged — never the query string (it holds keys).
                log.info(
                    "provider=%s path=%s status=%s latency_ms=%d attempt=%d",
                    self.provider,
                    httpx.URL(url).path,
                    status,
                    int((time.monotonic() - started) * 1000),
                    attempt,
                )

    def _handle(self, response: httpx.Response) -> Any:
        status = response.status_code
        if status in (401, 403):
            raise ProviderAuthError(self.provider, f"HTTP {status}")
        if status == 429:
            raise ProviderRateLimited(self.provider, _retry_after(response))
        if status in _TRANSIENT_STATUS:
            err = ProviderUnavailable(self.provider, f"HTTP {status}")
            err.retryable = True  # type: ignore[misc]
            err.retry_after_s = _retry_after(response)  # type: ignore[attr-defined]
            raise err
        if status >= 500:
            raise ProviderUnavailable(self.provider, f"HTTP {status}")
        if status >= 400:
            raise ProviderRequestRejected(self.provider, f"HTTP {status}")
        try:
            return response.json()
        except ValueError:
            raise ProviderBadResponse(self.provider, "invalid JSON") from None

    def _retry_wait(self, exc: ProviderError, attempt: int, deadline: Deadline) -> float | None:
        """Seconds to wait before retrying, or None if this failure must not be retried."""
        if not exc.retryable or attempt > self._cfg.retry_max:
            if isinstance(exc, ProviderUnavailable):
                exc.retryable = False  # type: ignore[misc]
            return None
        retry_after = getattr(exc, "retry_after_s", None)
        if retry_after is not None:
            if retry_after > self._cfg.backoff_cap_s:
                return None  # honour Retry-After only within the cap (BA-7)
            wait = retry_after
        else:
            wait = min(_DEFAULT_BACKOFF_S, self._cfg.backoff_cap_s)
        if wait >= deadline.remaining(self._clock):
            return None
        return wait
