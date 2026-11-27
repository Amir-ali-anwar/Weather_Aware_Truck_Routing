"""Request validation → domain request objects (BIA §5.2). Strict: unknown fields → 400 (C-11)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from trips.domain import polyline6
from trips.domain.types import LatLon
from trips.domain.us_regions import in_supported_extent, is_rejected_transit, region_of
from trips.domain.vehicle import build_risk_context, build_vehicle_profile, build_weights
from trips.services.heatmap_service import HeatmapRequest
from trips.services.trip_planner import PlanRequest

UNKNOWN_FIELD = "Unknown field."


class StrictSerializer(serializers.Serializer):
    """Rejects keys that are not declared fields, at every nesting level (C-11)."""

    def to_internal_value(self, data):
        if not isinstance(data, dict):
            return super().to_internal_value(data)
        unknown = {k: [UNKNOWN_FIELD] for k in data if k not in self.fields}
        try:
            value = super().to_internal_value(data)
        except ValidationError as exc:
            detail = exc.detail if isinstance(exc.detail, dict) else {"non_field_errors": exc.detail}
            raise ValidationError({**unknown, **detail}) from None
        if unknown:
            raise ValidationError(unknown)
        return value


class StrictFloatField(serializers.FloatField):
    """JSON numbers only (no strings, no booleans)."""

    def to_internal_value(self, data):
        if isinstance(data, bool) or not isinstance(data, (int, float)):
            raise ValidationError("A number is required.")
        return super().to_internal_value(data)


class LocationSerializer(StrictSerializer):
    lat = StrictFloatField(min_value=-90, max_value=90)
    lon = StrictFloatField(min_value=-180, max_value=180)
    label = serializers.CharField(max_length=200, required=False, allow_blank=True, allow_null=True)


class HeatmapRequestSerializer(StrictSerializer):
    """BIA §7.9 pipeline: size → strict decode → point counts → extent → US endpoints."""

    routes = serializers.JSONField()
    departure_time = serializers.JSONField()
    cargo_weight_lb = serializers.JSONField()

    def validate_routes(self, value):
        hm = self.context["config"].heatmap
        if not isinstance(value, list) or not 1 <= len(value) <= 3 or not all(isinstance(s, str) for s in value):
            raise ValidationError("Provide 1 to 3 encoded route polylines.")
        decoded, errors = [], {}
        for i, text in enumerate(value):
            if len(text) > hm.max_polyline_chars:
                errors[str(i)] = [f"Polyline longer than {hm.max_polyline_chars} characters."]
                continue
            try:
                pts = polyline6.decode(text)
            except polyline6.PolylineError as exc:
                errors[str(i)] = [f"Invalid polyline encoding ({exc.reason} at {exc.position})."]
                continue
            if len(pts) < 2:
                errors[str(i)] = ["A route needs at least 2 points."]
                continue
            outside = next((k for k, p in enumerate(pts) if not in_supported_extent(p)), None)
            if outside is not None:
                errors[str(i)] = [f"Point {outside} is outside the supported US regions."]
                continue
            if region_of(pts[0]) is None or region_of(pts[-1]) is None:
                errors[str(i)] = ["Routes must start and end in the US."]
                continue
            decoded.append(tuple(pts))
        if errors:
            raise ValidationError(errors)
        if sum(len(r) for r in decoded) > hm.max_polyline_points:
            raise ValidationError(f"Too many points in total (max {hm.max_polyline_points}).")
        return tuple(decoded)

    def validate_departure_time(self, value):
        return validate_departure(value, self.context)

    def validate_cargo_weight_lb(self, value):
        return validate_cargo(value, self.context)

    def to_heatmap_request(self) -> HeatmapRequest:
        d = self.validated_data
        v = self.context["config"].vehicle
        weights = build_weights(d["cargo_weight_lb"], v.empty_truck_lb, v.max_gross_lb)
        return HeatmapRequest(d["routes"], d["departure_time"], build_risk_context(weights))


class GeocodeQuerySerializer(StrictSerializer):
    q = serializers.CharField(min_length=3, max_length=100, trim_whitespace=True)
    limit = serializers.IntegerField(min_value=1, max_value=10, required=False, default=5)


def parse_aware_datetime(value) -> datetime:
    if not isinstance(value, str):
        raise ValidationError("An ISO-8601 time with a UTC offset is required.")
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValidationError("An ISO-8601 time with a UTC offset is required.") from None
    if t.tzinfo is None:
        raise ValidationError("A time zone offset is required (e.g. -06:00 or Z).")
    return t.astimezone(timezone.utc)


def validate_departure(value, context) -> datetime:
    t = parse_aware_datetime(value)
    cfg = context["config"].planning
    now = context["clock"].now_utc()
    if t < now - timedelta(minutes=cfg.departure_grace_min):
        raise ValidationError("Departure time is in the past.")
    if t > now + timedelta(days=cfg.departure_max_days):
        raise ValidationError(f"Departure must be within {cfg.departure_max_days} days.")
    return t


def validate_cargo(value, context) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError("A number is required.")
    vehicle = context["config"].vehicle
    if not 0 <= value <= vehicle.max_cargo_lb:
        raise ValidationError(f"Cargo weight must be between 0 and {vehicle.max_cargo_lb:,} lb.")
    return float(value)


class PlanRequestSerializer(StrictSerializer):
    origin = LocationSerializer()
    destination = LocationSerializer()
    departure_time = serializers.JSONField()
    cargo_weight_lb = serializers.JSONField()
    checkpoint_spacing_mi = serializers.JSONField()

    def validate_departure_time(self, value):
        return validate_departure(value, self.context)

    def validate_cargo_weight_lb(self, value):
        return validate_cargo(value, self.context)

    def validate_checkpoint_spacing_mi(self, value):
        if isinstance(value, bool) or value not in (10, 25, 50):
            raise ValidationError("Checkpoint spacing must be 10, 25 or 50 miles.")
        return int(value)

    def validate(self, attrs):
        errors = {}
        regions = {}
        for name in ("origin", "destination"):
            p = LatLon(attrs[name]["lat"], attrs[name]["lon"])
            regions[name] = region_of(p)
            if regions[name] is None:
                errors[name] = ["Location is outside the supported US regions."]
        if errors:
            raise ValidationError(errors)
        if is_rejected_transit(regions["origin"], regions["destination"]):
            raise ValidationError(["Trips between the contiguous US and Alaska are not supported."])
        return attrs

    def to_plan_request(self) -> PlanRequest:
        d = self.validated_data
        v = self.context["config"].vehicle
        weights = build_weights(d["cargo_weight_lb"], v.empty_truck_lb, v.max_gross_lb)
        return PlanRequest(
            origin=LatLon(d["origin"]["lat"], d["origin"]["lon"]),
            destination=LatLon(d["destination"]["lat"], d["destination"]["lon"]),
            origin_label=d["origin"].get("label") or None,
            destination_label=d["destination"].get("label") or None,
            departure_utc=d["departure_time"],
            spacing_mi=d["checkpoint_spacing_mi"],
            weights=weights,
            vehicle=build_vehicle_profile(weights, v.height_in, v.width_in, v.length_in),
            risk_context=build_risk_context(weights),
        )
