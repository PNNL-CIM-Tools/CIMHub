"""center_tap_xfmr and triplex_line rows, and each secondary bus's primary phase (EXPORT_MAPPING.md D9).

A split-phase row is pu on its to-bus's leg base, (V_LL / 2)² / s_base, which is ``z_base`` of the 240 V
BaseVoltage on ``4 * s_base``. A centre tap's row is DistOPF's T-equivalent: z_p, z_1, z_2 are the star of core's
mesh (``derived.mesh``) plus each winding's r, every one on the secondary's rated voltage (a pu is the same on either
side at the rated ratio), then moved to the leg base, as D3 moves a two-winding unit to its to-bus. A secondary bus's
``primary_phase`` is its centre tap's letter, carried down the sorted rows. What DistOPF can't hold on a secondary
raises (D9-4); a triplex line's charging is not written (D9-3).
"""
from __future__ import annotations

import logging
import math

import cimprofiles.cim18.cim18v17 as cim
from cimtables.impedance import z_base

from cimhub_core.derived.mesh import mesh_to_star
from cimhub_core.derived.per_unit import impedance_on_bus_base
from cimhub_core.getters import describe
from cimhub_core.getters.base_voltage import get_base_voltage
from cimhub_core.getters.line_impedance import get_line_phase_impedance
from cimhub_core.getters.terminals import get_conductor_phases, get_terminal_phases
from cimhub_core.getters.transformer import get_transformer_model, get_transformer_units
from cimhub_core.names import export_name
from cimhub_distopf.exporter.phases import is_split, phase_letters, phase_tokens, phases_text
from cimhub_distopf.exporter.transformers import RATIO_TOLERANCE, core_values, end_at
from cimhub_distopf.schema import distopf_schema as schema

_log = logging.getLogger(__name__)

CENTER_TAP, TRIPLEX = "center_tap_xfmr", "triplex_line"
#: a leg's z_base, V_leg² / s_base, is the 240 V BaseVoltage's V_LL² / (4 · s_base)
LEG_BASE_POWER = 4


def on_split_phase(equipment) -> bool:
    """A branch with a conductor (a transformer, an end) on s1 or s2."""
    if isinstance(equipment, cim.PowerTransformer):
        return any(is_split(get_terminal_phases(end.Terminal)) for end in equipment.PowerTransformerEnd)
    return is_split(get_conductor_phases(equipment))


def branch_record(group, context) -> schema.BranchRecord:
    """A centre tap's or a triplex line's row; any other branch on a secondary raises (D9-4)."""
    row = group[0]
    equipment = context.equipment[row.name]
    if len(group) > 1:
        raise ValueError(f"{describe(equipment)}: is parallel to another branch on a secondary; DistOPF takes one "
                         f"branch per bus pair")
    from_node, to_node = context.nodes[row.upstream], context.nodes[row.downstream[0]]
    base_power = LEG_BASE_POWER * context.s_base
    if isinstance(equipment, cim.PowerTransformer):
        kind = CENTER_TAP
        primary, values = center_tap_values(equipment, from_node, to_node, context.s_base)
        base = z_base(end_at(equipment, to_node), base_power, on_system_base=True)
    elif isinstance(equipment, cim.ACLineSegment):
        kind, primary = TRIPLEX, None
        values = triplex_values(equipment, from_node, to_node, base_power)
        base = z_base(equipment, base_power)
    else:
        raise ValueError(f"{describe(equipment)}: a {type(equipment).__name__} on a split-phase secondary; DistOPF "
                         f"has centre taps and triplex lines there only (D9-4)")
    legs = phases_text(phase_tokens(get_terminal_phases(end_at(equipment, to_node).Terminal)
                                    if kind == CENTER_TAP else get_conductor_phases(equipment)))
    return schema.BranchRecord(
        fb=context.bus_ids[row.upstream], tb=context.bus_ids[row.downstream[0]],
        from_name=export_name(from_node, context.name_source), to_name=export_name(to_node, context.name_source),
        branch_type=kind, name=export_name(equipment, context.name_source), status="CLOSED",
        s_base=context.s_base, v_ln_base=get_base_voltage(to_node, "V", form="leg"), z_base=base, phases=legs,
        primary_phase=primary, **values,
    )


def center_tap_values(transformer: cim.PowerTransformer, from_node, to_node, s_base: float) -> tuple[str, dict]:
    """``(primary letter, {column: pu})``: the T-equivalent on the leg base and the core on the primary's column."""
    units = get_transformer_units(transformer)
    if len(units) != 1:
        raise ValueError(f"{describe(transformer)}: {len(units)} units to a secondary; DistOPF's is one centre tap")
    [unit] = units
    model = get_transformer_model(unit, "pu", base_power=s_base)
    windings = {winding.number: winding for winding in model.windings}
    if len(windings) != 3:
        raise ValueError(f"{describe(unit)}: {len(windings)} windings to a split-phase secondary; DistOPF's is a "
                         f"centre tap, a primary and two halves (D9-4)")
    [primary] = [winding for winding in windings.values() if not is_split(winding.phases)]
    letters = phase_letters(primary.phases, unit)
    if len(letters) != 1 or primary.end.Terminal.ConnectivityNode.mRID != from_node.mRID:
        raise ValueError(f"{describe(unit)}: its primary is on {phases_text(letters)}; DistOPF's centre tap takes one "
                         f"phase to neutral at its from-bus (D9-4)")
    for winding in windings.values():
        if winding.end.RatioTapChanger is not None or winding.end.PhaseTapChanger is not None:
            raise ValueError(f"{describe(unit)}: a centre tap with a tap changer; DistOPF's is at unity taps (D9-4)")
    [s1] = [winding for winding in windings.values() if cim.SinglePhaseKind.s1 in winding.phases]
    [s2] = [winding for winding in windings.values() if cim.SinglePhaseKind.s2 in winding.phases]
    if not math.isclose(s1.base_u, s2.base_u, rel_tol=1e-9):
        raise ValueError(f"{describe(unit)}: halves of {s1.base_u:g} and {s2.base_u:g} V; DistOPF's are equal (D9-4)")
    primary_bus = get_base_voltage(from_node, "V", form="LN")
    leg = get_base_voltage(to_node, "V", form="leg")
    if not math.isclose(primary.base_u / s1.base_u, primary_bus / leg, rel_tol=RATIO_TOLERANCE):
        raise ValueError(f"{describe(unit)}: rated ratio {primary.base_u:g}/{s1.base_u:g} V is not the base-voltage "
                         f"ratio {primary_bus:g}/{leg:g} V of {describe(from_node)} and {describe(to_node)}; DistOPF "
                         f"has no off-nominal ratio")
    star = mesh_to_star(mesh(model, primary, s1, unit), mesh(model, primary, s2, unit), mesh(model, s1, s2, unit))
    z_p, z_1, z_2 = (star_value + (winding.r or 0.0) for star_value, winding in zip(star, (primary, s1, s2)))
    matrix = {"s1s1": z_p + z_1, "s1s2": -z_p, "s2s2": z_p + z_2}
    values = core_values(model, unit, letters, primary.base_u, primary_bus)
    for pair, value in matrix.items():
        values[f"r_{pair}"] = impedance_on_bus_base(value.real, s1.base_u, leg)
        values[f"x_{pair}"] = impedance_on_bus_base(value.imag, s1.base_u, leg)
    return letters[0], values


def mesh(model, first, second, unit) -> complex:
    """The mesh impedance between two windings, r (0 unset) + j x."""
    found = model.mesh.get((min(first.number, second.number), max(first.number, second.number)))
    if found is None:
        raise ValueError(f"{describe(unit)}: no mesh impedance between windings {first.number} and {second.number}")
    return complex(found.r or 0.0, found.x)


def triplex_values(line: cim.ACLineSegment, from_node, to_node, base_power: float) -> dict[str, float]:
    """The 2-leg matrix (neutral folded out, core G21) on the leg base; its b is not written (D9-3)."""
    if not math.isclose(get_base_voltage(from_node, "V", form="LL"), get_base_voltage(to_node, "V", form="LL"),
                        rel_tol=1e-9):
        raise ValueError(f"{describe(line)}: joins buses on different base voltages ({describe(from_node)}, "
                         f"{describe(to_node)}); only a PowerTransformer changes the voltage")
    matrix = get_line_phase_impedance(line, "pu", base_power=base_power)
    if matrix.g is not None and any(matrix.g.values()):
        raise ValueError(f"{describe(line)}: has shunt conductance g; DistOPF has no line conductance")
    legs = phase_tokens(matrix.phases)
    values = {}
    for (row, column), value in matrix.r.items():
        pair = "".join(sorted((legs[row - 1], legs[column - 1])))  # s1s1, s1s2, s2s2
        values[f"r_{pair}"] = value
        values[f"x_{pair}"] = matrix.x[(row, column)]
    return values


def charged_lines(context) -> list[str]:
    """The triplex lines with charging, which the export doesn't write (D9-3)."""
    found = []
    for group in context.groups:
        line = context.equipment[group[0].name]
        if isinstance(line, cim.ACLineSegment) and on_split_phase(line):
            b = get_line_phase_impedance(line, "ohm").b
            if b is not None and any(b.values()):
                found.append(describe(line))
    return sorted(found)


def warn_charging(context) -> None:
    """One WARNING naming the triplex lines whose b is dropped (D9-3)."""
    dropped = charged_lines(context)
    if dropped:
        _log.warning("DistOPF: the charging (b) of %d triplex lines is not exported; FBS applies no shunt on a "
                     "secondary: %s", len(dropped), dropped)


def set_primary_phases(records: list[schema.BranchRecord]) -> dict[int, str]:
    """Bus id -> its primary phase, for every secondary bus: a centre tap's to-bus takes the tap's letter, and a
    triplex line's its from-bus's, which it also writes on the line's row. ``records`` are in sort order."""
    found = {}
    for record in records:
        if str(record.branch_type) == CENTER_TAP:
            found[record.tb] = record.primary_phase
        elif str(record.branch_type) == TRIPLEX:
            if record.fb not in found:
                raise ValueError(f"triplex_line {record.name!r}: its from-bus {record.from_name!r} is on no "
                                 f"centre tap's secondary")
            record.primary_phase = found[record.tb] = found[record.fb]
    return found
