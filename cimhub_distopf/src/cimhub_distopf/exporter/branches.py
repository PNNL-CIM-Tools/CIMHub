"""branch_data rows for lines, switches, series compensators (EXPORT_MAPPING.md D2) and transformers (D3); a branch
on a split-phase secondary is ``split_phase.py``'s (D9).

Every impedance is pu on the to-bus's BaseVoltage and ``3 * s_base``: DistOPF's ``s_base`` is per phase, so its
``z_base = v_ln_base**2 / s_base`` is the three-phase ``v_ll_base**2 / (3 * s_base)``.
"""
from __future__ import annotations

import math

import cimprofiles.cim18.cim18v17 as cim
from cimtables.impedance import z_base

from cimhub_core.derived.sequence import balanced_matrix
from cimhub_core.getters import describe
from cimhub_core.getters.base_voltage import get_base_voltage
from cimhub_core.getters.line_impedance import get_line_phase_impedance
from cimhub_core.getters.series_compensator import get_series_compensator
from cimhub_core.getters.terminals import get_conductor_phases, get_switch_sides
from cimhub_core.names import export_name
from cimhub_distopf.exporter import split_phase
from cimhub_distopf.exporter.phases import phase_letters, phases_text
from cimhub_distopf.exporter.transformers import end_at, transformer_values
from cimhub_distopf.schema import distopf_schema as schema

#: CIM class (and its subclasses, VoltageRegulator among them) -> DistOPF branch type
BRANCH_TYPE = {cim.ACLineSegment: "line", cim.Switch: "switch", cim.SeriesCompensator: "reactor",
               cim.PowerTransformer: "transformer", cim.AutoTransformer: "transformer"}
BRANCH_CLASSES = tuple(BRANCH_TYPE)
#: CIM gives a switch no impedance, so it gets a small invented one, resistive, as the DSS exporter's (its rule B3)
SWITCH_RESISTANCE_OHM = 1e-3


def export(context) -> list[schema.BranchRecord]:
    """One row per group of branches between one pair of buses (``context.groups``), open switches included
    (``status=OPEN``); one WARNING names the triplex lines whose charging is dropped (D9-3)."""
    split_phase.warn_charging(context)
    return [branch_record(group, context) for group in context.groups]


def branch_record(group, context) -> schema.BranchRecord:
    """The group's one row. Branches in parallel on disjoint phases merge, each column from the branch carrying
    that phase, named by their names joined with ``+`` in phase order (D3-4)."""
    row = group[0]  # the tree row, whose direction the row takes
    first = context.equipment[row.name]
    if split_phase.on_split_phase(first):
        return split_phase.branch_record(group, context)
    if len(row.downstream) != 1:
        raise ValueError(f"{describe(first)}: has {len(row.downstream) + 1} windings; a DistOPF branch has two ends")
    from_node, to_node = context.nodes[row.upstream], context.nodes[row.downstream[0]]
    kind = branch_type(first)
    parts = []
    for member in group:
        equipment = context.equipment[member.name]
        if branch_type(equipment) != kind:
            raise ValueError(f"{describe(equipment)}: is parallel to {describe(first)}, a {kind}; DistOPF takes one "
                             f"branch per bus pair")
        phases, values = branch_values(equipment, from_node, to_node, context.s_base)
        parts.append((phases, equipment, values))
    parts.sort(key=lambda part: "abc".index(part[0][0]))
    letters, merged, names = set(), {}, []
    for phases, equipment, values in parts:
        if letters & set(phases):
            raise ValueError(f"{describe(equipment)}: is parallel to {describe(first)} on a shared phase; DistOPF "
                             f"takes one branch per bus pair, unless their phases don't overlap")
        letters |= set(phases)
        merged.update(values)
        names.append(export_name(equipment, context.name_source))
    system_base = 3 * context.s_base
    if kind == "transformer":  # the to-end's BaseVoltage on the system power, not the end's own rating
        base = z_base(end_at(first, to_node), system_base, on_system_base=True)
    else:
        base = z_base(first, system_base)
    return schema.BranchRecord(
        fb=context.bus_ids[row.upstream], tb=context.bus_ids[row.downstream[0]],
        from_name=export_name(from_node, context.name_source), to_name=export_name(to_node, context.name_source),
        branch_type=kind, name="+".join(names), status="OPEN" if row.role == "open" else "CLOSED",
        s_base=context.s_base, v_ln_base=get_base_voltage(to_node, "V", form="LN"), z_base=base,
        phases=phases_text(sorted(letters)), **merged,
    )


def branch_type(equipment) -> str:
    return next(kind for cim_class, kind in BRANCH_TYPE.items() if isinstance(equipment, cim_class))


def branch_values(equipment, from_node, to_node, s_base: float) -> tuple[str, dict[str, float]]:
    """``(phases, {column: pu value})`` of one branch. Only a PowerTransformer joins buses on different base
    voltages; an AutoTransformer's two sides share one (D3)."""
    if not isinstance(equipment, cim.PowerTransformer):
        from_base = get_base_voltage(from_node, "V", form="LN")
        if not math.isclose(from_base, get_base_voltage(to_node, "V", form="LN"), rel_tol=1e-9):
            raise ValueError(f"{describe(equipment)}: joins buses on different base voltages ({describe(from_node)}, "
                             f"{describe(to_node)}); only a PowerTransformer changes the voltage")
    if isinstance(equipment, (cim.PowerTransformer, cim.AutoTransformer)):
        return transformer_values(equipment, from_node, to_node, s_base)
    system_base = 3 * s_base
    if isinstance(equipment, cim.ACLineSegment):
        return line_values(equipment, system_base)
    if isinstance(equipment, cim.Switch):
        return switch_values(equipment, system_base)
    return reactor_values(equipment, system_base)


def line_values(line: cim.ACLineSegment, system_base: float) -> tuple[str, dict[str, float]]:
    """The whole line's phase matrix (neutral Kron-reduced) and its charging per phase."""
    matrix = get_line_phase_impedance(line, "pu", base_power=system_base)
    if matrix.g is not None and any(matrix.g.values()):
        raise ValueError(f"{describe(line)}: has shunt conductance g; DistOPF has no line conductance")
    letters = phase_letters(matrix.phases, line)
    values = triangle_columns(letters, matrix.r, matrix.x)
    if matrix.b is not None:
        values.update(charging(letters, matrix.b))
    return phases_text(letters), values


def charging(letters: list[str], b: dict[tuple[int, int], float]) -> dict[str, float]:
    """``b_<phase>``: each phase's total shunt susceptance under balanced voltages, as upstream's converter reduces
    the nodal matrix (negative off-diagonals): ``B_ii - 0.5 * sum_{j != i} B_ij``."""
    def entry(i: int, j: int) -> float:
        return b[(max(i, j), min(i, j))]

    count = len(letters)
    return {f"b_{letters[i - 1]}": entry(i, i) - 0.5 * sum(entry(i, j) for j in range(1, count + 1) if j != i)
            for i in range(1, count + 1)}


def switch_values(switch: cim.Switch, system_base: float) -> tuple[str, dict[str, float]]:
    side1, side2 = get_switch_sides(switch)
    if side1 != side2:
        raise ValueError(f"{describe(switch)}: joins different phases; DistOPF has no cross-phase tie")
    letters = phase_letters(side1, switch)
    resistance = SWITCH_RESISTANCE_OHM / z_base(switch, system_base)
    return phases_text(letters), {f"r_{letter}{letter}": resistance for letter in letters}


def reactor_values(compensator: cim.SeriesCompensator, system_base: float) -> tuple[str, dict[str, float]]:
    """Z1 on each phase. With r0/x0 set, the coupled matrix of a transposed element (self (2 Z1 + Z0) / 3, mutual
    (Z0 - Z1) / 3); unset, Z0 = Z1, which leaves only the diagonal."""
    data = get_series_compensator(compensator, "pu", base_power=system_base)
    letters = phase_letters(get_conductor_phases(compensator), compensator)
    r = reactor_matrix(data.r, data.r0, len(letters))
    x = reactor_matrix(data.x, data.x0, len(letters))
    return phases_text(letters), triangle_columns(letters, r, x)


def reactor_matrix(positive: float, zero: float | None, count: int) -> dict[tuple[int, int], float]:
    """One conductor is Z1 alone, as core expands a lumped line; more are ``balanced_matrix``, with Z0 = Z1 (no
    coupling) when Z0 is unset."""
    if count == 1:
        return {(1, 1): positive}
    return balanced_matrix(positive, positive if zero is None else zero, count)


def triangle_columns(letters: list[str], r: dict, x: dict) -> dict[str, float]:
    """Lower triangles ``{(row, column): value}`` (1-based, in conductor order) as ``r_<ij>``/``x_<ij>``."""
    values = {}
    for (row, column), value in r.items():
        pair = "".join(sorted(letters[row - 1] + letters[column - 1]))
        values[f"r_{pair}"] = value
        values[f"x_{pair}"] = x[(row, column)]
    return values
