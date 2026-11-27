"""Request IDs, log context and access logging (BA-10, BIA-11; S-5 plain-text logs)."""
from __future__ import annotations

import contextvars
import logging
import re
import time
import uuid

_request_id: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
_SAFE_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")

access_log = logging.getLogger("trips.access")


def current_request_id() -> str:
    return _request_id.get()


class RequestContextFilter(logging.Filter):
    """Adds `request_id` to every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = _request_id.get()
        return True


_SECRET_PARAM = re.compile(r"(?i)\b(apiKey|access_token|token|key)=([^&\s\"']+)")


def redact(text: str) -> str:
    return _SECRET_PARAM.sub(lambda m: f"{m.group(1)}=***", text)


class RedactionFilter(logging.Filter):
    """Masks credential query parameters in any log message (defence in depth, BIA §13)."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # pragma: no cover - malformed log call
            return True
        cleaned = redact(message)
        if cleaned != message:
            record.msg, record.args = cleaned, ()
        return True


class RequestIdMiddleware:
    """Accepts a safe inbound X-Request-ID or generates a UUID4; echoes it on every response."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        inbound = request.headers.get("X-Request-ID", "")
        request_id = inbound if _SAFE_ID.match(inbound) else str(uuid.uuid4())
        token = _request_id.set(request_id)
        started = time.monotonic()
        try:
            response = self.get_response(request)
            response["X-Request-ID"] = request_id
            access_log.info(
                "%s %s %s %dms",
                request.method,
                request.path,  # path only: never the query string
                response.status_code,
                int((time.monotonic() - started) * 1000),
            )
            return response
        finally:
            _request_id.reset(token)
