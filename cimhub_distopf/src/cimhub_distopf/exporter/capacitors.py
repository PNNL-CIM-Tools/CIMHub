"""cap_data rows (EXPORT_MAPPING.md D6): one per bus, its shunt capacitors summed per phase.

``q_<ph>`` is the Q at 1 pu of the bus's base voltage, which both solvers scale by v²: core
``get_shunt_reactive_power`` with ``voltage='base'``, counting the sections in service by ``switch_state`` (D6-1). A
capacitor with no section in service writes no row. A wye bank, and a 3-phase delta bank (D6-2), is split evenly over
its phases.
"""
from __future__ import annotations

import math
from typing import NamedTuple

import cimprofiles.cim18.cim18v17 as cim

from cimhub_core.getters import describe
from cimhub_core.getters.base_voltage import get_base_voltage
from cimhub_core.getters.shunt import get_shunt_reactive_power
from cimhub_core.getters.terminals import get_conductor_phases
from cimhub_core.names import export_name
from cimhub_distopf.exporter.devices import WYE, device_node
from cimhub_distopf.exporter.per_unit import power_pu
from cimhub_distopf.exporter.phases import PHASE_LETTER, is_split, phases_text
from cimhub_distopf.schema import distopf_schema as schema


class Capacitor(NamedTuple):
    node: cim.ConnectivityNode
    per_phase: dict[str, float]  # phase letter -> VAr at the bus's base voltage


def export(context, bus_phases: dict[int, str]) -> list[schema.CapacitorRecord]:
    """One CapacitorRecord per bus with a capacitor in service, in bus id order."""
    by_bus = {}
    for shunt in context.capacitors:
        found = capacitor(shunt, context, bus_phases)
        if found is not None:
            by_bus.setdefault(context.bus_ids[found.node.mRID], []).append(found)
    return [capacitor_record(bus_id, by_bus[bus_id], context) for bus_id in sorted(by_bus)]


def capacitor(shunt: cim.LinearShuntCompensator, context, bus_phases: dict[int, str]) -> Capacitor | None:
    """The capacitor's Q per phase, or None when no section is in service (D6-1)."""
    if is_split(get_conductor_phases(shunt)):
        raise ValueError(f"{describe(shunt)}: a capacitor on a split-phase secondary; FBS reads cap_data's q_a..q_c "
                         f"only (D9-4)")
    q = get_shunt_reactive_power(shunt, "VAr", sections=context.switch_state, voltage="base")
    if q.sections == 0:
        return None
    node = device_node(shunt, q.phases, context, bus_phases)
    if q.total < 0:
        raise ValueError(f"{describe(shunt)}: Q {q.total} VAr is negative (a shunt reactor); DistOPF's cap_data q is "
                         f">= 0")
    if q.connection is cim.PhaseShuntConnectionKind.D and len(q.phases) < 3:
        raise ValueError(f"{describe(shunt)}: a delta capacitor on {len(q.phases)} phase conductors; its wye "
                         f"equivalent has P on each phase, which cap_data can't hold")
    if q.connection not in (*WYE, cim.PhaseShuntConnectionKind.D):
        name = getattr(q.connection, "value", q.connection)
        raise ValueError(f"{describe(shunt)}: phaseConnection {name}; DistOPF has wye and delta capacitors only")
    shunt_base, bus_base = get_base_voltage(shunt, "V", form="LL"), get_base_voltage(node, "V", form="LL")
    if not math.isclose(shunt_base, bus_base, rel_tol=1e-9):
        raise ValueError(f"{describe(shunt)}: base voltage {shunt_base} V, its bus's {bus_base} V; cap_data's q is on "
                         f"the bus's base")
    return Capacitor(node, {PHASE_LETTER[phase]: value for phase, value in q.per_phase.items()})


def capacitor_record(bus_id: int, capacitors: list[Capacitor], context) -> schema.CapacitorRecord:
    """The bus's capacitors summed per phase, in pu."""
    fields = {}
    for letter in "abc":
        on_phase = [found.per_phase[letter] for found in capacitors if letter in found.per_phase]
        if on_phase:
            fields[f"q_{letter}"] = power_pu(sum(on_phase), context.s_base)
    letters = [letter for found in capacitors for letter in found.per_phase]
    return schema.CapacitorRecord(id=bus_id, name=export_name(capacitors[0].node, context.name_source),
                                  phases=phases_text(letters), **fields)
