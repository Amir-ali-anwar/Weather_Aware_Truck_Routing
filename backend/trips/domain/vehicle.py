"""The single place where gross = empty + cargo (D-011, BIA-2)."""
from __future__ import annotations

from .types import RiskContext, VehicleProfile, WeightBreakdown


def build_weights(cargo_lb: float, empty_lb: float, max_gross_lb: float) -> WeightBreakdown:
    max_cargo = max_gross_lb - empty_lb
    if not 0 <= cargo_lb <= max_cargo:
        raise ValueError(f"cargo must be within 0..{max_cargo} lb")
    return WeightBreakdown(cargo_lb=cargo_lb, empty_truck_lb=empty_lb, gross_lb=empty_lb + cargo_lb)


def build_vehicle_profile(weights: WeightBreakdown, height_in: int, width_in: int, length_in: int) -> VehicleProfile:
    return VehicleProfile(
        gross_weight_lb=weights.gross_lb, height_in=height_in, width_in=width_in, length_in=length_in
    )


def build_risk_context(weights: WeightBreakdown) -> RiskContext:
    return RiskContext(cargo_weight_lb=weights.cargo_lb)
