"""Technical provider failures (BIA §8.3). Never cross the API boundary (BA-4)."""
from __future__ import annotations


class ProviderError(Exception):
    retryable = False

    def __init__(self, provider: str, detail: str = "") -> None:
        super().__init__(f"{provider}: {detail}" if detail else provider)
        self.provider = provider


class ProviderTimeout(ProviderError):
    retryable = True


class ProviderConnectionError(ProviderError):
    retryable = True


class ProviderUnavailable(ProviderError):
    """5xx after retry."""


class ProviderAuthError(ProviderError):
    """401 / 403."""


class ProviderRateLimited(ProviderError):
    def __init__(self, provider: str, retry_after_s: float | None = None) -> None:
        super().__init__(provider, "rate limited")
        self.retry_after_s = retry_after_s


class ProviderRequestRejected(ProviderError):
    """400 / 404 / 422."""


class ProviderBadResponse(ProviderError):
    """Unparseable body or schema mismatch."""
