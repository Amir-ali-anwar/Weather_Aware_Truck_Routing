import pytest
from rest_framework.exceptions import ValidationError

from trips.api.exception_handler import flatten_errors


def test_health_ok_with_request_id(api):
    r = api.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
    assert len(r["X-Request-ID"]) == 36  # uuid4


def test_safe_inbound_request_id_is_echoed(api):
    r = api.get("/api/v1/health", HTTP_X_REQUEST_ID="abc-123")
    assert r["X-Request-ID"] == "abc-123"


def test_unsafe_inbound_request_id_is_replaced(api):
    r = api.get("/api/v1/health", HTTP_X_REQUEST_ID="bad id;drop")
    assert r["X-Request-ID"] != "bad id;drop"


def test_health_unknown_query_param_rejected(api):
    r = api.get("/api/v1/health?verbose=1")
    assert r.status_code == 400
    body = r.json()["error"]
    assert body["code"] == "VALIDATION_ERROR"
    assert body["details"] == {"fields": {"verbose": ["Unknown field."]}}
    assert body["request_id"] == r["X-Request-ID"]


def test_cors_allows_frontend_and_exposes_headers(api):
    r = api.get("/api/v1/health", HTTP_ORIGIN="http://localhost:5173")
    assert r["Access-Control-Allow-Origin"] == "http://localhost:5173"
    exposed = r["Access-Control-Expose-Headers"].lower()
    assert "x-request-id" in exposed and "retry-after" in exposed


def test_cors_rejects_other_origin(api):
    r = api.get("/api/v1/health", HTTP_ORIGIN="https://evil.example")
    assert "Access-Control-Allow-Origin" not in r


def test_flatten_errors_paths():
    detail = ValidationError(
        {
            "origin": {"lat": ["Too big."]},
            "routes": [{}, ["Bad polyline."]],
            "non_field_errors": ["Cross-field problem."],
        }
    ).detail
    assert flatten_errors(detail) == {
        "origin.lat": ["Too big."],
        "routes.1": ["Bad polyline."],
        "_": ["Cross-field problem."],
    }


def test_throttle_returns_rate_limited_envelope():
    from rest_framework.response import Response
    from rest_framework.test import APIRequestFactory
    from rest_framework.views import APIView

    from trips.api.throttling import GeocodeThrottle

    class OnePerMinute(GeocodeThrottle):
        rate = "1/min"

    class Dummy(APIView):
        throttle_classes = [OnePerMinute]

        def get(self, request):
            return Response({"ok": True})

    view = Dummy.as_view()
    factory = APIRequestFactory()
    assert view(factory.get("/x")).status_code == 200
    r = view(factory.get("/x"))
    assert r.status_code == 429
    assert r.data["error"]["code"] == "RATE_LIMITED"
    assert r.data["error"]["details"]["retry_after_s"] >= 1
    assert r["Retry-After"] == str(r.data["error"]["details"]["retry_after_s"])


def test_unhandled_exception_becomes_internal_error():
    from rest_framework.test import APIRequestFactory
    from rest_framework.views import APIView

    class Boom(APIView):
        def get(self, request):
            raise RuntimeError("secret detail must not leak")

    r = Boom.as_view()(APIRequestFactory().get("/x"))
    assert r.status_code == 500
    assert r.data["error"]["code"] == "INTERNAL_ERROR"
    assert "secret" not in str(r.data)


@pytest.mark.parametrize("cls_name,status", [("NoTruckRoute", 422), ("RoutingUnavailable", 503)])
def test_app_error_envelope(cls_name, status):
    from rest_framework.test import APIRequestFactory
    from rest_framework.views import APIView

    import trips.errors as errors

    class V(APIView):
        def get(self, request):
            raise getattr(errors, cls_name)()

    r = V.as_view()(APIRequestFactory().get("/x"))
    assert r.status_code == status
    assert r.data["error"]["details"] == {}
