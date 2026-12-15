"""A load's or a DER's delta branches as wye injections, and a load's voltage response as CVR slopes (DistOPF G9,
G10).

Delta: a branch from phase i to phase j with power S draws ``S / √3 ∠ −30°`` at i and ``S / √3 ∠ +30°`` at j when j
follows i in a, b, c, a order, at balanced voltages (``I = conj(S / V_ij)``, ``V_ij = √3 V_i ∠ 30°``); the angles swap
when j precedes i. The two injections sum to S, so a balanced 3-phase delta is S/3 per phase, as a wye.

CVR: a format that models a load as ``P = P0 (1 + cvr / 2 · (V² − 1))`` (DistOPF) needs the slope dP/dV at V = 1 pu.
A ZIP response gives ``2 · Z + I`` (exact for constant power and constant impedance), an exponential one its exponent.
"""

from __future__ import annotations

import cmath
import math
from typing import NamedTuple

import cimprofiles.cim18.cim18v17 as cim

from cimhub_core.getters.der import DerOutput
from cimhub_core.getters.load import LoadResponse, PhaseLoads
from cimhub_core.getters.phase_power import PhasePower

#: the phase each delta branch child of a 3-phase consumer runs to: A is AB, B is BC, C is CA (cimtables' binder)
NEXT_PHASE = {cim.SinglePhaseKind.A: cim.SinglePhaseKind.B, cim.SinglePhaseKind.B: cim.SinglePhaseKind.C,
              cim.SinglePhaseKind.C: cim.SinglePhaseKind.A}
#: the wye injection at the branch's end phase, per unit of its power; the start phase gets the conjugate
_FORWARD_SHIFT = cmath.exp(1j * math.pi / 6) / math.sqrt(3)


class CvrFactors(NamedTuple):
    p: float  # dP/dV at 1 pu, in pu of P per pu of V
    q: float


def delta_to_wye(loads: PhaseLoads | DerOutput) -> dict[cim.SinglePhaseKind, PhasePower]:
    """A delta load's (or DER's, in either sign) wye injections per phase conductor. Three conductors are the branches
    AB, BC, CA (``per_phase`` A, B, C); two conductors are one branch carrying the total."""
    if loads.connection is not cim.PhaseShuntConnectionKind.D:
        raise ValueError(f"phaseConnection {getattr(loads.connection, 'value', loads.connection)} is not delta")
    if len(loads.phases) == 3:
        branches = {(phase, NEXT_PHASE[phase]): loads.per_phase[phase] for phase in loads.phases}
    elif len(loads.phases) == 2:
        branches = {tuple(loads.phases): loads.total}
    else:
        raise ValueError(f"a delta load on {len(loads.phases)} phase conductors; a delta branch joins two")

    injections = {phase: 0j for phase in loads.phases}
    for (start, end), power in branches.items():
        shift = _FORWARD_SHIFT if NEXT_PHASE[start] is end else _FORWARD_SHIFT.conjugate()
        complex_power = complex(power.p, power.q)
        injections[start] += complex_power * shift.conjugate()
        injections[end] += complex_power * shift
    return {phase: PhasePower(value.real, value.imag) for phase, value in injections.items()}


def cvr_factors(response: LoadResponse) -> CvrFactors:
    """The slopes of p and q with voltage at 1 pu: the exponents, or ``2 · Z + I`` of the ZIP fractions."""
    if response.exponential:
        return CvrFactors(response.p_exponent, response.q_exponent)
    return CvrFactors(2 * response.p_impedance + response.p_current, 2 * response.q_impedance + response.q_current)
