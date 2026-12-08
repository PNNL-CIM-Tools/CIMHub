"""cimhub_core.derived.load: delta injections checked against V · conj(I) at balanced voltages, CVR slopes by hand."""

import cmath
import math

import cimprofiles.cim18.cim18v17 as cim
import pytest

from cimhub_core.derived.load import CvrFactors, cvr_factors, delta_to_wye
from cimhub_core.getters.der import DerOutput
from cimhub_core.getters.load import LoadResponse, PhaseLoads
from cimhub_core.getters.phase_power import PhasePower

A, B, C = cim.SinglePhaseKind.A, cim.SinglePhaseKind.B, cim.SinglePhaseKind.C
DELTA = cim.PhaseShuntConnectionKind.D
#: balanced line-to-neutral voltages, 1 pu
VOLTAGE = {A: 1 + 0j, B: cmath.rect(1, -2 * math.pi / 3), C: cmath.rect(1, 2 * math.pi / 3)}


def delta(phases, per_phase, total=None):
    if total is None:
        total = PhasePower(sum(power.p for power in per_phase.values()), sum(power.q for power in per_phase.values()))
    return PhaseLoads(phases, DELTA, False, total, per_phase, split=False)


def drawn(branches: dict) -> dict:
    """Each phase's V · conj(I) for branches (i, j) -> S, with the branch current conj(S / (V_i - V_j))."""
    power = {}
    for (start, end), complex_power in branches.items():
        current = (complex_power / (VOLTAGE[start] - VOLTAGE[end])).conjugate()
        power[start] = power.get(start, 0j) + VOLTAGE[start] * current.conjugate()
        power[end] = power.get(end, 0j) - VOLTAGE[end] * current.conjugate()
    return power


def assert_injections(result: dict, expected: dict):
    assert set(result) == set(expected)
    for phase, value in expected.items():
        assert result[phase].p == pytest.approx(value.real, abs=1e-12)
        assert result[phase].q == pytest.approx(value.imag, abs=1e-12)


def test_three_phase_branches_are_ab_bc_ca():
    per_phase = {A: PhasePower(100, 50), B: PhasePower(200, 20), C: PhasePower(30, 90)}
    expected = drawn({(A, B): 100 + 50j, (B, C): 200 + 20j, (C, A): 30 + 90j})
    assert_injections(delta_to_wye(delta((A, B, C), per_phase)), expected)


def test_balanced_delta_is_a_third_per_phase():
    per_phase = {phase: PhasePower(385, 220) for phase in (A, B, C)}
    result = delta_to_wye(delta((A, B, C), per_phase))
    assert_injections(result, {phase: 385 + 220j for phase in (A, B, C)})


def test_two_conductors_are_one_branch():
    # IEEE13's 646 on 2.3: b gets S / sqrt 3 at -30 degrees, c at +30
    loads = delta((B, C), {B: PhasePower(115, 66), C: PhasePower(115, 66)})
    power = 230 + 132j
    assert_injections(delta_to_wye(loads), {B: power / math.sqrt(3) * cmath.rect(1, -math.pi / 6),
                                            C: power / math.sqrt(3) * cmath.rect(1, math.pi / 6)})


def test_a_backward_pair_is_the_branch_ca():
    loads = delta((A, C), {A: PhasePower(50, 10), C: PhasePower(50, 10)})
    assert_injections(delta_to_wye(loads), drawn({(C, A): 100 + 20j}))


def test_a_der_output_is_rotated_as_a_load():
    # a 2-conductor delta inverter on a-b in the generation sign: the same branch rule, the sign carried through
    output = DerOutput((A, B), DELTA, PhasePower(-60, -20), {A: PhasePower(-30, -10), B: PhasePower(-30, -10)}, True)
    assert_injections(delta_to_wye(output), drawn({(A, B): -60 - 20j}))


def test_injections_sum_to_the_load():
    per_phase = {A: PhasePower(10, -4), B: PhasePower(7, 3), C: PhasePower(1, 2)}
    result = delta_to_wye(delta((A, B, C), per_phase))
    assert sum(power.p for power in result.values()) == pytest.approx(18)
    assert sum(power.q for power in result.values()) == pytest.approx(1)


def test_one_conductor_raises():
    with pytest.raises(ValueError, match="a delta load on 1 phase conductors"):
        delta_to_wye(delta((A,), {A: PhasePower(1, 0)}))


def test_a_wye_load_raises():
    loads = PhaseLoads((A,), cim.PhaseShuntConnectionKind.Y, True, PhasePower(1, 0), {A: PhasePower(1, 0)}, True)
    with pytest.raises(ValueError, match="phaseConnection Y is not delta"):
        delta_to_wye(loads)


def zip_response(p, q):
    return LoadResponse(False, *p, *q, None, None)


@pytest.mark.parametrize(("p", "q", "expected"), [
    ((0, 0, 1), (0, 0, 1), CvrFactors(0, 0)),  # constant power
    ((1, 0, 0), (1, 0, 0), CvrFactors(2, 2)),  # constant impedance
    ((0, 1, 0), (0, 0, 1), CvrFactors(1, 0)),  # constant current p, constant power q
    ((0.3, 0.2, 0.5), (0.5, 0.4, 0.1), CvrFactors(2 * 0.3 + 0.2, 2 * 0.5 + 0.4)),
])
def test_zip_slope_is_twice_z_plus_i(p, q, expected):
    # fractions in LoadResponse order: impedance, current, power
    assert cvr_factors(zip_response(p, q)) == pytest.approx(expected)


def test_exponential_slope_is_its_exponent():
    response = LoadResponse(True, None, None, None, None, None, None, 0.8, 3.0)
    assert cvr_factors(response) == CvrFactors(0.8, 3.0)


def test_zip_slope_matches_the_derivative():
    z, i, power = 0.3, 0.2, 0.5
    step = 1e-6

    def load(v):
        return z * v**2 + i * v + power

    assert cvr_factors(zip_response((z, i, power), (z, i, power))).p == pytest.approx(
        (load(1 + step) - load(1 - step)) / (2 * step))
