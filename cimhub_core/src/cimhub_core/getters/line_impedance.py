"""A line's impedance: whole-line or per-length sequence values, and the per-length phase matrix (skill
`export-getters`).

Bus-branch formats (RAW, MATPOWER) take only sequence values, so the sequence getters may reduce what CIM holds:

1. ``LUMPED``: ``ACLineSegment.r/x/bch/gch`` (and ``r0/x0/b0ch/g0ch``).
2. ``PER_LENGTH_SEQ``: ``PerLengthSequenceImpedance`` (times ``length`` for whole-line values).
3. ``MATRIX_REDUCED``: ``PerLengthPhaseImpedance`` reduced to sequence values, assuming a transposed line and,
   where the matrix has neutral conductors, a neutral grounded at both ends (Kron reduction).
4. ``GEOMETRY``: a WireConfiguration's WireSpacing and wires through line constants (not built yet).

A line's per-length code is its own ``ACLineSegment.PerLengthImpedance``, else its WireConfiguration's
(``get_line_code``): a template LineCode, or the matrix equivalent of a configuration that also has a spacing. A line
is geometry when its WireConfiguration names a WireSpacing (``get_line_geometry``), not merely when it has one.

``derive=`` caps the step. When the lumped values and a per-length source are both within the cap, they must agree
and the lumped values win. Geometry-capable formats (GLM, DSS) export native geometry and never call the sequence
getters on a line with geometry (skill ``conductor-geometry``); they take the phase matrix only where CIM has no
geometry.

Unbalanced branch formats (DistOPF) take the whole line's phase matrix on its phase conductors
(``get_line_phase_impedance``): the PerLengthPhaseImpedance Kron-reduced, else a PerLengthSequenceImpedance or the
lumped sequence values expanded, assuming a transposed line.

Every input is read with ``get_qty`` directly in the caller's unit. The reductions (means, differences, Kron) scale
linearly, so no value is converted after it is read.
"""

from __future__ import annotations

import math
from enum import Enum, IntEnum
from typing import NamedTuple

import cimprofiles.cim18.cim18v17 as cim
from cimtables.graph_write import get_qty
from cimtables.impedance import z_base

from cimhub_core.derived.kron import kron_reduce
from cimhub_core.derived.sequence import balanced_matrix, phase_matrix
from cimhub_core.getters import describe
from cimhub_core.getters.terminals import get_conductor_phases


class ImpedanceSource(IntEnum):
    """Where a SequenceImpedance came from; as ``derive=``, the furthest step the getter may take."""

    LUMPED = 1
    PER_LENGTH_SEQ = 2
    MATRIX_REDUCED = 3
    GEOMETRY = 4


class SequenceImpedance(NamedTuple):
    """Series impedance and shunt admittance, whole-line or per length by getter. ``None`` is unset in CIM (zero
    sequence, often b and g)."""

    r: float
    x: float
    b: float | None
    g: float | None
    r0: float | None
    x0: float | None
    b0: float | None
    g0: float | None
    source: ImpedanceSource


class MatrixSource(Enum):
    """Where a PhaseMatrix came from."""

    PHASE_CODE = "PerLengthPhaseImpedance"
    SEQUENCE_EXPANDED = "PerLengthSequenceImpedance expanded, assuming a transposed line"
    LUMPED_EXPANDED = "ACLineSegment lumped sequence values expanded, assuming a transposed line"


class PhaseMatrix(NamedTuple):
    """Phase matrices as lower triangles ``{(row, column): value}``, 1-based in conductor order (``phases``, from
    ``getters.terminals.get_conductor_phases``): per length or whole-line by getter. ``b``/``g`` are ``None`` when
    unset."""

    phases: tuple[cim.SinglePhaseKind, ...]
    r: dict[tuple[int, int], float]
    x: dict[tuple[int, int], float]
    b: dict[tuple[int, int], float] | None
    g: dict[tuple[int, int], float] | None
    source: MatrixSource


class CodeMatrix(NamedTuple):
    """A PerLengthPhaseImpedance read on its own (a catalog): per-length lower triangles ``{(row, column): value}``,
    1-based by the code's own rows. ``b``/``g`` are ``None`` when unset."""

    conductor_count: int
    r: dict[tuple[int, int], float]
    x: dict[tuple[int, int], float]
    b: dict[tuple[int, int], float] | None
    g: dict[tuple[int, int], float] | None


# the default admittance unit that goes with each whole-line impedance unit a caller may ask for
ADMITTANCE_UNIT = {"ohm": "S", "pu": "pu"}
IMPEDANCE_FIELDS = ("r", "x", "r0", "x0")
PHASE_CONDUCTORS = (cim.SinglePhaseKind.A, cim.SinglePhaseKind.B, cim.SinglePhaseKind.C)
#: the two legs of a split-phase (triplex) secondary
SPLIT_CONDUCTORS = (cim.SinglePhaseKind.s1, cim.SinglePhaseKind.s2)
# lumped and per-length values computed from the same source differ only by rounding (open: skill reference §3)
DISAGREEMENT_REL_TOL = 1e-6


def get_line_sequence_impedance(
    line: cim.ACLineSegment,
    unit: str = "ohm",
    admittance_unit: str | None = None,
    *,
    base_power=None,
    derive: ImpedanceSource = ImpedanceSource.LUMPED,
) -> SequenceImpedance:
    """The whole line's sequence values in ``unit``: 'ohm', with b and g in ``admittance_unit`` (a siemens unit,
    'S' by default), or 'pu' with pu admittance. 'pu' is on the line's BaseVoltage and ``base_power``
    (``network.base_power``), through ``cimtables.impedance.z_base``. Raises ValueError when nothing within
    ``derive`` gives r and x, or when two sources disagree."""
    admittance_unit = _whole_line_admittance_unit(unit, admittance_unit)
    lumped = _lumped(line, unit, admittance_unit, base_power)
    if lumped is not None:
        # the per-length source only checks the lumped values here, so one that cannot be read whole (no length to
        # multiply by; geometry, whose step 4 is not built) leaves them standing instead of raising
        derive = min(derive, ImpedanceSource.MATRIX_REDUCED)
        if get_qty(line, "length", "m") is None:
            derive = ImpedanceSource.LUMPED
    per_length = None
    if derive > ImpedanceSource.LUMPED:
        per_metre = _per_length_sequence(line, "ohm/m", _per_metre_admittance_unit(unit, admittance_unit), derive)
        if per_metre is not None:
            per_length = _whole_line(line, per_metre, unit, base_power)

    if lumped is not None and per_length is not None:
        _check_agreement(line, lumped, per_length)
        return lumped
    if lumped is not None:
        return lumped
    if per_length is not None:
        return per_length
    raise _no_source(line, derive)


def get_line_sequence_impedance_per_length(
    line: cim.ACLineSegment,
    impedance_unit: str = "ohm/m",
    admittance_unit: str = "S/m",
    *,
    derive: ImpedanceSource = ImpedanceSource.PER_LENGTH_SEQ,
) -> SequenceImpedance:
    """The line's per-length sequence values, from its PerLengthImpedance (steps 2-3; lumped values are whole-line
    and never read). Raises ValueError when nothing within ``derive`` gives r and x."""
    if derive < ImpedanceSource.PER_LENGTH_SEQ:
        raise ValueError(f"per-length values start at derive=PER_LENGTH_SEQ, not {derive.name}")
    per_length = _per_length_sequence(line, impedance_unit, admittance_unit, derive)
    if per_length is None:
        raise _no_source(line, derive)
    return per_length


def get_line_phase_impedance_matrix(
    line: cim.ACLineSegment,
    impedance_unit: str = "ohm/m",
    admittance_unit: str = "S/m",
    *,
    expand_sequence: bool = False,
) -> PhaseMatrix:
    """The line's per-length phase matrix in conductor order, neutrals and s1/s2 included as stored. A
    PerLengthSequenceImpedance is expanded only with ``expand_sequence=True`` (``derived.sequence``: one phase is
    Z1 alone, more are self (2 Z1 + Z0) / 3 and mutual (Z0 - Z1) / 3). A line with geometry and no
    PerLengthImpedance raises: export the geometry instead (skill ``conductor-geometry``)."""
    code = get_line_code(line)
    phases = get_conductor_phases(line)
    if isinstance(code, cim.PerLengthPhaseImpedance):
        entries = _matrix_entries(code, len(phases), f"the {len(phases)} conductors of {describe(line)}")
        r, x, b, g = _matrix_values(code, entries, impedance_unit, admittance_unit)
        return PhaseMatrix(phases=phases, r=r, x=x, b=b, g=g, source=MatrixSource.PHASE_CODE)
    if isinstance(code, cim.PerLengthSequenceImpedance):
        if not expand_sequence:
            raise ValueError(f"{describe(line)}: its PerLengthSequenceImpedance becomes a phase matrix only by "
                             f"assuming a transposed line: pass expand_sequence=True")
        return _expand_sequence_code(line, code, phases, impedance_unit, admittance_unit)
    if get_line_geometry(line) is not None:
        raise ValueError(f"{describe(line)}: has geometry and no PerLengthImpedance; export its geometry through "
                         f"the spacing getters, never a computed matrix")
    raise ValueError(f"{describe(line)}: has no PerLengthImpedance (its own or its WireConfiguration's)")


def get_line_phase_impedance(
    line: cim.ACLineSegment,
    unit: str = "ohm",
    admittance_unit: str | None = None,
    *,
    base_power=None,
) -> PhaseMatrix:
    """The whole line's phase matrices on its phase conductors (A, B, C in conductor order; neutrals folded out),
    in ``unit`` as ``get_line_sequence_impedance``: 'ohm' with b and g in ``admittance_unit`` ('S' by default), or
    'pu' on the line's BaseVoltage and ``base_power`` through ``cimtables.impedance.z_base`` (a per-phase base
    V_LL² / S_phase is ``base_power`` = 3 S_phase). The first source the line has, in this order:

    1. its PerLengthPhaseImpedance, neutral (N) conductors grounded at both ends (series Kron-reduced, shunt phase
       block), times ``length``;
    2. its PerLengthSequenceImpedance expanded onto the phase conductors (``derived.sequence``), times ``length``;
    3. its lumped r/x, r0/x0, bch/b0ch, gch/g0ch, expanded the same way.

    Sequence values already hold the neutral's effect, so 2 and 3 expand onto the phase conductors only. More than
    one phase conductor needs the zero sequence. Lumped values beside a per-length code must agree with it
    (``get_line_sequence_impedance``'s check). A line with geometry and no PerLengthImpedance or lumped values raises.

    A split-phase (triplex) line, on s1 and/or s2 and N, reads step 1 only: sequence and lumped values mean nothing on
    s1/s2 (DistOPF G21). Its 'pu' base is its BaseVoltage (s1 to s2) and ``base_power`` as above, so a per-leg base
    (V_LL / 2)² / S is ``base_power`` = 4 S."""
    admittance_unit = _whole_line_admittance_unit(unit, admittance_unit)
    phases = get_conductor_phases(line)
    split = any(phase in SPLIT_CONDUCTORS for phase in phases)
    if not split:
        _require_phase_conductors(line, phases)
    kept = tuple(phase for phase in phases if phase is not cim.SinglePhaseKind.N)
    if not kept:
        raise ValueError(f"{describe(line)}: no phase conductor, only neutrals")

    code = get_line_code(line)
    if split and not isinstance(code, cim.PerLengthPhaseImpedance):
        raise ValueError(f"{describe(line)}: a split-phase line needs a PerLengthPhaseImpedance; sequence and lumped "
                         f"values mean nothing on s1/s2")
    if code is not None and line.r is not None:
        # raises when the lumped values disagree with the code
        get_line_sequence_impedance(line, unit, admittance_unit, base_power=base_power,
                                    derive=ImpedanceSource.MATRIX_REDUCED)
    per_metre_admittance = _per_metre_admittance_unit(unit, admittance_unit)
    if isinstance(code, cim.PerLengthPhaseImpedance):
        per_metre = _reduced_phase_matrices(line, code, phases, "ohm/m", per_metre_admittance)
        return _whole_line_matrix(line, kept, per_metre, unit, base_power, MatrixSource.PHASE_CODE)
    if isinstance(code, cim.PerLengthSequenceImpedance):
        per_metre = _expand(_sequence_code_values(code, "ohm/m", per_metre_admittance), len(kept), code)
        return _whole_line_matrix(line, kept, per_metre, unit, base_power, MatrixSource.SEQUENCE_EXPANDED)
    lumped = _lumped(line, unit, admittance_unit, base_power)
    if lumped is not None:
        return PhaseMatrix(phases=kept, **_expand(lumped._asdict(), len(kept), line),
                           source=MatrixSource.LUMPED_EXPANDED)
    if get_line_geometry(line) is not None:
        raise ValueError(f"{describe(line)}: has geometry and no PerLengthImpedance or lumped values; the "
                         f"geometry -> impedance engine is not built")
    raise ValueError(f"{describe(line)}: has no PerLengthImpedance (its own or its WireConfiguration's) and no "
                     f"lumped r and x")


def get_phase_impedance_code(code: cim.PerLengthPhaseImpedance, impedance_unit: str = "ohm/m",
                             admittance_unit: str = "S/m") -> CodeMatrix:
    """The code's per-length matrices, whether or not a line uses it. ``conductorCount`` is required and the entries
    must be its lower triangle."""
    if not isinstance(code, cim.PerLengthPhaseImpedance):
        raise ValueError(f"{describe(code)}: is not a PerLengthPhaseImpedance")
    count = code.conductorCount
    if count is None:
        raise ValueError(f"{describe(code)}: conductorCount is unset")
    entries = _matrix_entries(code, count, f"its conductorCount {count}")
    return CodeMatrix(count, *_matrix_values(code, entries, impedance_unit, admittance_unit))


def get_sequence_impedance_code(code: cim.PerLengthSequenceImpedance, impedance_unit: str = "ohm/m",
                                admittance_unit: str = "S/m") -> SequenceImpedance:
    """The code's per-length sequence values, whether or not a line uses it; r and x are required."""
    if not isinstance(code, cim.PerLengthSequenceImpedance):
        raise ValueError(f"{describe(code)}: is not a PerLengthSequenceImpedance")
    return SequenceImpedance(**_sequence_code_values(code, impedance_unit, admittance_unit),
                             source=ImpedanceSource.PER_LENGTH_SEQ)


def _whole_line_admittance_unit(unit: str, admittance_unit: str | None) -> str:
    """The admittance unit that goes with a whole-line ``unit``; raises on an unknown pair."""
    if unit not in ADMITTANCE_UNIT:
        raise ValueError(f"unit must be one of {sorted(ADMITTANCE_UNIT)}, not {unit!r}")
    if admittance_unit is None:
        return ADMITTANCE_UNIT[unit]
    if unit == "pu" and admittance_unit != "pu":
        raise ValueError(f"unit 'pu' takes admittance_unit 'pu', not {admittance_unit!r}")
    return admittance_unit


def _per_metre_admittance_unit(unit: str, admittance_unit: str) -> str:
    """Per-length values are read per metre, so times the length in m they are whole-line; pu divides the SI values
    by z_base."""
    return "S/m" if unit == "pu" else f"{admittance_unit}/m"


def _whole_line_matrix(line: cim.ACLineSegment, phases: tuple, per_metre: dict[str, dict | None], unit: str,
                       base_power, source: MatrixSource) -> PhaseMatrix:
    """Per-metre matrices times the line's length, then in pu on z_base when asked."""
    length = get_qty(line, "length", "m")
    if length is None:
        raise ValueError(f"{describe(line)}: a per-length impedance needs the line's length")
    base = z_base(line, base_power) if unit == "pu" else 1.0
    factors = {"r": length / base, "x": length / base, "b": length * base, "g": length * base}
    totals = {}
    for name, factor in factors.items():
        matrix = per_metre[name]
        totals[name] = None if matrix is None else {key: value * factor for key, value in matrix.items()}
    return PhaseMatrix(phases=phases, **totals, source=source)


def _lumped(line: cim.ACLineSegment, unit: str, admittance_unit: str, base_power) -> SequenceImpedance | None:
    """Step 1, or None when the line has neither r nor x."""
    r = get_qty(line, "r", unit, system_base=base_power)
    x = get_qty(line, "x", unit, system_base=base_power)
    if r is None and x is None:
        return None
    if r is None or x is None:
        raise ValueError(f"{describe(line)}: lumped r and x must be set together (r={r}, x={x})")
    return SequenceImpedance(
        r=r,
        x=x,
        b=get_qty(line, "bch", admittance_unit, system_base=base_power),
        g=get_qty(line, "gch", admittance_unit, system_base=base_power),
        r0=get_qty(line, "r0", unit, system_base=base_power),
        x0=get_qty(line, "x0", unit, system_base=base_power),
        b0=get_qty(line, "b0ch", admittance_unit, system_base=base_power),
        g0=get_qty(line, "g0ch", admittance_unit, system_base=base_power),
        source=ImpedanceSource.LUMPED,
    )


def _per_length_sequence(line: cim.ACLineSegment, impedance_unit: str, admittance_unit: str,
                         derive: ImpedanceSource) -> SequenceImpedance | None:
    """Steps 2-4 per length, or None when the line's per-length source is absent or beyond ``derive``."""
    code = get_line_code(line)
    if isinstance(code, cim.PerLengthSequenceImpedance):
        source = ImpedanceSource.PER_LENGTH_SEQ
    elif isinstance(code, cim.PerLengthPhaseImpedance):
        source = ImpedanceSource.MATRIX_REDUCED
    elif code is None and get_line_geometry(line) is not None:
        source = ImpedanceSource.GEOMETRY
    else:
        return None
    if source > derive:
        return None

    if source == ImpedanceSource.PER_LENGTH_SEQ:
        values = _sequence_code_values(code, impedance_unit, admittance_unit)
    elif source == ImpedanceSource.MATRIX_REDUCED:
        values = _phase_code_sequence_values(line, code, impedance_unit, admittance_unit)
    else:
        raise NotImplementedError(f"{describe(line)}: the geometry -> impedance engine (step 4) is not built")
    return SequenceImpedance(**values, source=source)


def _whole_line(line: cim.ACLineSegment, per_metre: SequenceImpedance, unit: str, base_power) -> SequenceImpedance:
    """Per-metre values times the line's length, then in pu on z_base when asked."""
    length = get_qty(line, "length", "m")
    if length is None:
        raise ValueError(f"{describe(line)}: a per-length impedance needs the line's length")
    base = z_base(line, base_power) if unit == "pu" else 1.0
    totals = {}
    for name, value in per_metre._asdict().items():
        if name == "source" or value is None:
            totals[name] = value
        elif name in IMPEDANCE_FIELDS:
            totals[name] = value * length / base
        else:
            totals[name] = value * length * base
    return SequenceImpedance(**totals)


def _sequence_code_values(code: cim.PerLengthSequenceImpedance, impedance_unit: str,
                          admittance_unit: str) -> dict[str, float | None]:
    """Step 2: the code's own values."""
    values = {
        "r": get_qty(code, "r", impedance_unit),
        "x": get_qty(code, "x", impedance_unit),
        "b": get_qty(code, "bch", admittance_unit),
        "g": get_qty(code, "gch", admittance_unit),
        "r0": get_qty(code, "r0", impedance_unit),
        "x0": get_qty(code, "x0", impedance_unit),
        "b0": get_qty(code, "b0ch", admittance_unit),
        "g0": get_qty(code, "g0ch", admittance_unit),
    }
    if values["r"] is None or values["x"] is None:
        raise ValueError(f"{describe(code)}: r and x must be set")
    return values


def _phase_code_sequence_values(line: cim.ACLineSegment, code: cim.PerLengthPhaseImpedance, impedance_unit: str,
                                admittance_unit: str) -> dict[str, float | None]:
    """Step 3: the code's matrices on the phase conductors (``_reduced_phase_matrices``), then the inverse of
    ``cimhub_core.derived.sequence.phase_matrix``: self Zs and mutual Zm are the means of the diagonal and
    off-diagonal entries; positive = Zs - Zm, zero = Zs + 2 Zm. One phase conductor has positive = Z11 and no
    zero sequence."""
    phases = get_conductor_phases(line)
    _require_phase_conductors(line, phases)
    matrices = _reduced_phase_matrices(line, code, phases, impedance_unit, admittance_unit)
    values = {}
    for name, matrix in matrices.items():
        if matrix is None:
            values[name] = values[name + "0"] = None
        else:
            values[name], values[name + "0"] = _sequence_values(matrix)
    return values


def _reduced_phase_matrices(line: cim.ACLineSegment, code: cim.PerLengthPhaseImpedance,
                            phases: tuple[cim.SinglePhaseKind, ...], impedance_unit: str,
                            admittance_unit: str) -> dict[str, dict | None]:
    """The code's r, x, b, g on the line's phase conductors, renumbered 1..k in conductor order. Neutral (N)
    conductors are folded out as grounded at both ends: the series impedance by Kron reduction
    (``cimhub_core.derived.kron``), the shunt admittance by keeping its phase block. The callers check the
    conductor kinds: the sequence path takes A, B, C only, the whole-line path s1/s2 as well."""
    neutrals = [index for index, phase in enumerate(phases, start=1) if phase is cim.SinglePhaseKind.N]
    if len(neutrals) == len(phases):
        raise ValueError(f"{describe(line)}: no phase conductor, only neutrals")

    count = len(phases)
    entries = _matrix_entries(code, count, f"the {count} conductors of {describe(line)}")
    r, x, b, g = _matrix_values(code, entries, impedance_unit, admittance_unit)
    impedance = kron_reduce({key: complex(r[key], x[key]) for key in entries}, neutrals)
    matrices = {"r": {key: value.real for key, value in impedance.items()},
                "x": {key: value.imag for key, value in impedance.items()}}
    for name, admittance in (("b", b), ("g", g)):
        matrices[name] = None if admittance is None else _phase_block(admittance, count, neutrals)
    return matrices


def _expand_sequence_code(line: cim.ACLineSegment, code: cim.PerLengthSequenceImpedance,
                          phases: tuple[cim.SinglePhaseKind, ...], impedance_unit: str,
                          admittance_unit: str) -> PhaseMatrix:
    """A sequence code as a phase matrix on all the line's conductors, by ``derived.sequence``."""
    _require_phase_conductors(line, phases)
    values = _sequence_code_values(code, impedance_unit, admittance_unit)
    return PhaseMatrix(phases=phases, **_expand(values, len(phases), code), source=MatrixSource.SEQUENCE_EXPANDED)


def _expand(values: dict[str, float | None], count: int, owner) -> dict[str, dict | None]:
    """r, x, b, g phase matrices on ``count`` conductors from sequence ``values`` (``r``, ``r0``, ...; any other key
    is ignored): one conductor is the positive sequence alone, more are self (2 Z1 + Z0) / 3 and mutual
    (Z0 - Z1) / 3. ``owner`` names the holder of the values in the error."""
    matrices = {}
    for positive_name in ("r", "x", "b", "g"):
        positive, zero = values[positive_name], values[positive_name + "0"]
        if positive is None and zero is None:
            matrices[positive_name] = None
        elif positive is None:
            raise ValueError(f"{describe(owner)}: {positive_name}0 is set without {positive_name}")
        elif count == 1:
            matrices[positive_name] = phase_matrix(positive, zero, 1)
        elif zero is None:
            raise ValueError(f"{describe(owner)}: {count} conductors need {positive_name}0 to expand {positive_name}")
        else:
            matrices[positive_name] = balanced_matrix(positive, zero, count)
    return matrices


def _require_phase_conductors(line: cim.ACLineSegment, phases: tuple[cim.SinglePhaseKind, ...]) -> None:
    """Sequence values exist only for A, B, C conductors (and neutrals, which the reduction folds out)."""
    unsupported = [phase.value for phase in phases if phase not in (*PHASE_CONDUCTORS, cim.SinglePhaseKind.N)]
    if unsupported:
        raise ValueError(f"{describe(line)}: conductors {unsupported} have no sequence values")


def _matrix_entries(code: cim.PerLengthPhaseImpedance, count: int, whose: str) -> dict:
    """``{(row, column): PhaseImpedanceData}``, lower triangle; it must cover exactly ``count`` conductors
    (``whose`` names them in the error)."""
    entries = {(max(data.row, data.column), min(data.row, data.column)): data for data in code.PhaseImpedanceData}
    expected = {(row, column) for row in range(1, count + 1) for column in range(1, row + 1)}
    if set(entries) != expected:
        raise ValueError(f"{describe(code)}: entries {sorted(entries)} are not the lower triangle of {whose}")
    return entries


def _matrix_values(code: cim.PerLengthPhaseImpedance, entries: dict, impedance_unit: str,
                   admittance_unit: str) -> tuple[dict, dict, dict | None, dict | None]:
    """r, x (required), b, g of the entries."""
    r = _entry_values(code, entries, "r", impedance_unit)
    x = _entry_values(code, entries, "x", impedance_unit)
    if r is None or x is None:
        raise ValueError(f"{describe(code)}: r and x must be set")
    return r, x, _entry_values(code, entries, "b", admittance_unit), _entry_values(code, entries, "g", admittance_unit)


def _entry_values(code: cim.PerLengthPhaseImpedance, entries: dict, attribute: str, unit: str) -> dict | None:
    """``{(row, column): value}`` of one PhaseImpedanceData attribute, or None when no entry sets it."""
    values = {key: get_qty(data, attribute, unit) for key, data in entries.items()}
    if all(value is None for value in values.values()):
        return None
    if any(value is None for value in values.values()):
        raise ValueError(f"{describe(code)}: {attribute} is set on some entries but not all")
    return values


def _phase_block(matrix: dict, count: int, neutrals: list[int]) -> dict:
    """The lower triangle without the neutral rows and columns, renumbered 1..k in conductor order."""
    kept = [index for index in range(1, count + 1) if index not in neutrals]
    return {(new_row, new_column): matrix[row, column]
            for new_row, row in enumerate(kept, start=1)
            for new_column, column in enumerate(kept, start=1) if new_column <= new_row}


def _sequence_values(matrix: dict) -> tuple:
    """(positive, zero) of a lower-triangle phase matrix, from its mean self and mutual entries; one conductor has
    no zero sequence (None)."""
    diagonal = [value for (row, column), value in matrix.items() if row == column]
    self_value = sum(diagonal) / len(diagonal)
    if len(diagonal) == 1:
        return self_value, None
    off_diagonal = [value for (row, column), value in matrix.items() if row != column]
    mutual = sum(off_diagonal) / len(off_diagonal)
    return self_value - mutual, self_value + 2 * mutual


def _check_agreement(line: cim.ACLineSegment, lumped: SequenceImpedance, per_length: SequenceImpedance) -> None:
    """Raise when a value set in both sources differs by more than DISAGREEMENT_REL_TOL."""
    for name in SequenceImpedance._fields[:-1]:
        lumped_value, per_length_value = getattr(lumped, name), getattr(per_length, name)
        if lumped_value is None or per_length_value is None:
            continue
        if not math.isclose(lumped_value, per_length_value, rel_tol=DISAGREEMENT_REL_TOL):
            raise ValueError(f"{describe(line)}: lumped {name}={lumped_value} disagrees with "
                             f"{per_length.source.name} {name}={per_length_value}")


def _no_source(line: cim.ACLineSegment, derive: ImpedanceSource) -> ValueError:
    code = get_line_code(line)
    return ValueError(
        f"{describe(line)}: no sequence impedance within derive={derive.name} (lumped r/x: "
        f"{'set' if line.r is not None else 'unset'}, PerLengthImpedance: "
        f"{type(code).__name__ if code else 'none'}, geometry: {'set' if get_line_geometry(line) else 'none'})"
    )


def get_line_code(line: cim.ACLineSegment) -> cim.PerLengthImpedance | None:
    """The line's PerLengthImpedance: its own, else its WireConfiguration's (a template LineCode, or the matrix
    equivalent of a configuration's geometry); both set and different raise."""
    own = line.PerLengthImpedance
    configuration = line.WireConfiguration
    templated = configuration.PerLengthImpedance if configuration is not None else None
    if own is not None and templated is not None and own is not templated:
        raise ValueError(f"{describe(line)}: its PerLengthImpedance {describe(own)} is not its WireConfiguration's "
                         f"{describe(templated)}")
    return own or templated


def get_line_geometry(line: cim.ACLineSegment) -> cim.WireConfiguration | None:
    """The line's WireConfiguration when it is geometry: it names a WireSpacing. A configuration with only a
    PerLengthImpedance (a template LineCode) is not geometry, and None is returned."""
    configuration = line.WireConfiguration
    if configuration is None or configuration.WireSpacing is None:
        return None
    return configuration
