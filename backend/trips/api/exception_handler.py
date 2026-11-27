"""One place that turns every error into the standard envelope (BIA §10.3, T2.01 §8).

{"error": {"code", "message", "details", "request_id"}}
"""
from __future__ import annotations

import logging
import math
from typing import Any

from rest_framework import exceptions, status
from rest_framework.response import Response

from trips.errors import MESSAGES, AppError
from trips.observability import current_request_id

log = logging.getLogger(__name__)


def error_response(code: str, http_status: int, details: dict[str, Any] | None = None) -> Response:
    body = {
        "error": {
            "code": code,
            "message": MESSAGES[code],
            "details": details or {},
            "request_id": current_request_id(),
        }
    }
    return Response(body, status=http_status)


def flatten_errors(detail: Any, prefix: str = "") -> dict[str, list[str]]:
    """DRF nested errors → {"origin.lat": [...], "routes.1": [...], "_": [...]} (C-5)."""
    out: dict[str, list[str]] = {}
    if isinstance(detail, dict):
        for key, value in detail.items():
            key = str(key)
            if key in ("non_field_errors", "__all__"):
                path = prefix or "_"
            else:
                path = f"{prefix}.{key}" if prefix else key
            for p, msgs in flatten_errors(value, path).items():
                out.setdefault(p, []).extend(msgs)
    elif isinstance(detail, list):
        if all(not isinstance(item, (dict, list)) for item in detail):
            out.setdefault(prefix or "_", []).extend(str(item) for item in detail)
        else:
            for index, item in enumerate(detail):
                if item in ({}, [], None, ""):
                    continue
                path = f"{prefix}.{index}" if prefix else str(index)
                for p, msgs in flatten_errors(item, path).items():
                    out.setdefault(p, []).extend(msgs)
    else:
        out.setdefault(prefix or "_", []).append(str(detail))
    return out


def handle_exception(exc: Exception, context: dict[str, Any]) -> Response:
    if isinstance(exc, AppError):
        return error_response(exc.code, exc.http_status, exc.details)

    if isinstance(exc, exceptions.ValidationError):
        return error_response("VALIDATION_ERROR", 400, {"fields": flatten_errors(exc.detail)})

    if isinstance(exc, exceptions.ParseError):
        return error_response("VALIDATION_ERROR", 400, {"fields": {"_": ["Malformed JSON body."]}})

    if isinstance(exc, exceptions.UnsupportedMediaType):
        return error_response(
            "VALIDATION_ERROR", 400, {"fields": {"_": ["Content-Type must be application/json."]}}
        )

    if isinstance(exc, exceptions.Throttled):
        wait = max(1, math.ceil(exc.wait or 1))
        response = error_response("RATE_LIMITED", 429, {"retry_after_s": wait})
        response["Retry-After"] = str(wait)
        return response

    if isinstance(exc, exceptions.APIException) and exc.status_code < 500:
        # 404 / 405 etc. are not part of the contract's code list; keep DRF's default body.
        return Response({"detail": str(exc.detail)}, status=exc.status_code)

    log.exception("Unhandled error")
    return error_response("INTERNAL_ERROR", status.HTTP_500_INTERNAL_SERVER_ERROR)
