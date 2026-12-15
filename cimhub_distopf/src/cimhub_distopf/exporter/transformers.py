"""branch_data values of a PowerTransformer or AutoTransformer (EXPORT_MAPPING.md D3).

Each unit (a tank, else the transformer) is read by core's ``get_transformer_model`` in pu on the power of the
DistOPF phases it carries (``n * s_base``) and its winding's own voltage, then moved to the bus's base voltage. The
bank is per phase: diagonal r and x, off-diagonals 0. DistOPF has no off-nominal ratio, so a unit whose rated ratio is
not its buses' base-voltage ratio raises.
"""
from __future__ import annotations

import math

import cimprofiles.cim18.cim18v17 as cim

from cimhub_core.derived.per_unit import admittance_on_bus_base, impedance_on_bus_base
from cimhub_core.getters import describe
from cimhub_core.getters.base_voltage import get_base_voltage
from cimhub_core.getters.transformer import Winding, get_transformer_model, get_transformer_units
from cimhub_distopf.exporter.phases import phase_letters, phases_text

#: how far a unit's rated ratio may be from its buses' base-voltage ratio: a sixth of a 0.625 % regulator step
RATIO_TOLERANCE = 1e-3


def transformer_values(transformer, from_node, to_node, s_base: float) -> tuple[str, dict[str, float]]:
    """``(phases, {column: pu value})`` of every unit of ``transformer``, each on its own phases."""
    letters, values = [], {}
    for unit in get_transformer_units(transformer):
        letters_of_unit, values_of_unit = unit_values(unit, from_node, to_node, s_base)
        if set(letters_of_unit) & set(letters):
            raise ValueError(f"{describe(unit)}: shares a phase with another unit of {describe(transformer)}; "
                             f"DistOPF takes one branch per phase")
        letters += letters_of_unit
        values.update(values_of_unit)
    return phases_text(letters), values


def unit_values(unit, from_node, to_node, s_base: float) -> tuple[list[str], dict[str, float]]:
    """One unit's r and x moved to the to-bus's base, and its core moved to the from-bus's."""
    letters = unit_letters(unit)
    count = len(letters)
    model = get_transformer_model(unit, "pu", base_power=count * s_base)
    from_winding = winding_at(model.windings, from_node, unit)
    to_winding = winding_at(model.windings, to_node, unit)
    from_rated, from_bus = winding_and_bus_voltage(from_winding, from_node, count)
    to_rated, to_bus = winding_and_bus_voltage(to_winding, to_node, count)
    if not math.isclose(from_rated / to_rated, from_bus / to_bus, rel_tol=RATIO_TOLERANCE):
        raise ValueError(f"{describe(unit)}: rated ratio {from_rated:g}/{to_rated:g} V is not the base-voltage ratio "
                         f"{from_bus:g}/{to_bus:g} V of {describe(from_node)} and {describe(to_node)}; DistOPF has no "
                         f"off-nominal ratio")
    if (1, 2) not in model.mesh:
        raise ValueError(f"{describe(unit)}: has no mesh impedance between its two windings")
    mesh = model.mesh[(1, 2)]
    resistance = sum(value for value in (from_winding.r, to_winding.r, mesh.r) if value is not None)
    r = impedance_on_bus_base(resistance, to_rated, to_bus)
    x = impedance_on_bus_base(mesh.x, to_rated, to_bus)
    values = core_values(model, unit, letters, from_rated, from_bus)
    for letter in letters:
        values[f"r_{letter}{letter}"] = r
        values[f"x_{letter}{letter}"] = x
    return letters, values


def core_values(model, unit, letters: list[str], from_rated: float, from_bus: float) -> dict[str, float]:
    """``g_sh_<ph>``, ``b_sh_<ph>`` of the unit's core on each of ``letters``, moved to the from-bus's base. CIM's
    shunt is g + j b, DistOPF's g - j b_sh: b_sh = -b, positive when inductive; a capacitive core raises."""
    if model.core.b is not None and model.core.b > 0:
        raise ValueError(f"{describe(unit)}: magnetizing susceptance b is positive, a capacitive core; CIM's "
                         f"inductive b is negative (export-getters rule 5a)")
    values = {}
    for letter in letters:
        if model.core.g is not None:
            values[f"g_sh_{letter}"] = admittance_on_bus_base(model.core.g, from_rated, from_bus)
        if model.core.b is not None:
            values[f"b_sh_{letter}"] = admittance_on_bus_base(-model.core.b, from_rated, from_bus)
    return values


def unit_letters(unit) -> list[str]:
    """The unit's a/b/c phases: two windings, one at each bus, on the same one or three phases."""
    windings = get_transformer_model(unit, "pu").windings
    letters = [phase_letters(winding.phases, unit) for winding in windings]
    if len(windings) != 2:
        raise ValueError(f"{describe(unit)}: has {len(windings)} windings; a DistOPF branch has two ends")
    for end_letters in letters:
        if len(end_letters) == 2:
            raise ValueError(f"{describe(unit)}: has a winding on two phases (a line-to-line coil or a 2-phase "
                             f"unit); DistOPF's per-phase branch has neither")
    if letters[0] != letters[1]:
        raise ValueError(f"{describe(unit)}: joins phases {phases_text(letters[0])} to {phases_text(letters[1])}; "
                         f"DistOPF joins each phase to itself")
    for winding in windings:
        if winding.end.PhaseTapChanger is not None:
            raise ValueError(f"{describe(unit)}: has a PhaseTapChanger; DistOPF has no phase shifter")
    return letters[0]


def winding_at(windings: tuple[Winding, ...], node, unit) -> Winding:
    """The one winding whose end is at ``node``."""
    found = [winding for winding in windings if winding.end.Terminal.ConnectivityNode.mRID == node.mRID]
    if len(found) != 1:
        raise ValueError(f"{describe(unit)}: has {len(found)} windings at {describe(node)}; a DistOPF branch has "
                         f"one at each end")
    return found[0]


def winding_and_bus_voltage(winding: Winding, node, count: int) -> tuple[float, float]:
    """``(the winding's pu voltage, the bus's base)`` in V: a 1-phase coil's voltage (``base_u``) and the LN base, or
    a 3-phase end's ``rated_u`` and the LL base. An AutoTransformerEnd has no ratedU, so its ``base_u`` (the LL
    voltage on a 3-phase regulator) stands in."""
    if count == 1:
        return winding.base_u, get_base_voltage(node, "V", form="LN")
    rated = winding.rated_u if winding.rated_u is not None else winding.base_u
    return rated, get_base_voltage(node, "V", form="LL")


def end_at(transformer, node) -> cim.TransformerEnd:
    """The transformer's end at ``node``, whose BaseVoltage the row's z_base is on."""
    if isinstance(transformer, cim.PowerTransformer):
        ends = transformer.PowerTransformerEnd
    else:
        ends = transformer.AutoTransformerEnd
    found = [end for end in ends if end.Terminal.ConnectivityNode.mRID == node.mRID]
    if len(found) != 1:
        raise ValueError(f"{describe(transformer)}: has {len(found)} ends at {describe(node)}")
    return found[0]
