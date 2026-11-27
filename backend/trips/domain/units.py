"""Unit conversions. Vehicle values sent to a router are rounded UP (never understate the truck)."""
import math

KG_PER_LB = 0.45359237
CM_PER_IN = 2.54
M_PER_MI = 1609.344


def lb_to_kg_ceil(lb: float) -> int:
    return math.ceil(round(lb * KG_PER_LB, 6))


def in_to_cm_ceil(inches: float) -> int:
    return math.ceil(round(inches * CM_PER_IN, 6))


def m_to_mi(m: float) -> float:
    return m / M_PER_MI


def mi_to_m(mi: float) -> float:
    return mi * M_PER_MI
