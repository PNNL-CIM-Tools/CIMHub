"""Power and energy in pu of the case's ``s_base`` (DO-3).

This is the one place the exporter turns watts, VAr, VA and Wh into pu, a documented exception to "all base
conversion through ``get_qty``": CIM defines pu only for impedance and admittance, so ``get_qty`` has no power base.
Values come from the getters in W, VAr, VA and Wh; ``s_base`` is VA per phase.
"""
from __future__ import annotations


def power_pu(power: float | None, s_base: float) -> float | None:
    """``power`` (W, VAr or VA) in pu of ``s_base`` (VA); None stays None (blank)."""
    return None if power is None else power / s_base


def energy_pu(energy: float, s_base: float) -> float:
    """``energy`` (Wh) in pu·h: Wh / (s_base · 1 h)."""
    return energy / s_base
