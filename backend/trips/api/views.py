"""Thin DRF views: validate → one service call → present (BIA §5.1)."""
from __future__ import annotations

from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from trips.api.presenters import present_geocode, present_heatmap, present_plan
from trips.api.serializers import GeocodeQuerySerializer, HeatmapRequestSerializer, PlanRequestSerializer
from trips.api.throttling import GeocodeThrottle, HeatmapThrottle, PlanThrottle

UNKNOWN_FIELD = "Unknown field."


def reject_unknown_query_params(request: Request, allowed: set[str]) -> None:
    """C-11: unknown query parameters → 400 VALIDATION_ERROR."""
    unknown = sorted(set(request.query_params.keys()) - allowed)
    if unknown:
        raise ValidationError({name: [UNKNOWN_FIELD] for name in unknown})


def _context():
    from trips.wiring import get_container

    c = get_container()
    return c, {"config": c.config, "clock": c.clock}


class PlanTripView(APIView):
    throttle_classes = [PlanThrottle]

    def post(self, request: Request) -> Response:
        from django.conf import settings

        guard_body_size(request, settings.DATA_UPLOAD_MAX_MEMORY_SIZE)
        container, ctx = _context()
        serializer = PlanRequestSerializer(data=request.data, context=ctx)
        serializer.is_valid(raise_exception=True)
        result = container.trip_planner.plan(serializer.to_plan_request())
        return Response(present_plan(result, container.config))


def guard_body_size(request: Request, limit: int) -> None:
    """Explicit Content-Length guard (BIA-10, V-13): DRF's stream parsing may bypass Django's limit."""
    try:
        length = int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        length = 0
    if length > limit:
        raise ValidationError({"_": [f"Request body larger than {limit} bytes."]})


class HeatmapView(APIView):
    throttle_classes = [HeatmapThrottle]

    def post(self, request: Request) -> Response:
        from django.conf import settings

        guard_body_size(request, settings.DATA_UPLOAD_MAX_MEMORY_SIZE)
        container, ctx = _context()
        serializer = HeatmapRequestSerializer(data=request.data, context=ctx)
        serializer.is_valid(raise_exception=True)
        return Response(present_heatmap(container.heatmap_service.build(serializer.to_heatmap_request())))


class GeocodeView(APIView):
    throttle_classes = [GeocodeThrottle]

    def get(self, request: Request) -> Response:
        container, ctx = _context()
        serializer = GeocodeQuerySerializer(data=request.query_params.dict(), context=ctx)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        return Response(present_geocode(container.geocode_service.search(d["q"], d["limit"])))


class HealthView(APIView):
    throttle_classes: list = []

    def get(self, request: Request) -> Response:
        reject_unknown_query_params(request, allowed=set())
        return Response({"status": "ok"})
