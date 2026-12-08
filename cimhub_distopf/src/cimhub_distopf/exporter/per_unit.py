"""Power in pu of the case's ``s_base`` (DO-3).

This is the one place the exporter turns watts and VAr into pu, a documented exception to "all base conversion
through ``get_qty``": CIM defines pu only for impedance and admittance, so ``get_qty`` has no power base. Values come
from the getters in W and VAr; ``s_base`` is VA per phase.
"""
from __future__ import annotations

from cimhub_core.getters.phase_power import PhasePower


def power_pu(power: PhasePower, s_base: float) -> PhasePower:
    """``power`` (W, VAr) in pu of ``s_base`` (VA)."""
    return PhasePower(power.p / s_base, power.q / s_base)
