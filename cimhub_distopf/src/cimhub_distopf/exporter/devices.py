"""A shunt device's bus and its power per phase letter (EXPORT_MAPPING.md D4, D5), shared by loads and DER.

A device reaches its bus through its terminal's ConnectivityNode, and must sit on phases the bus has (DistOPF drops
the rest, ``check_connection``). Its power per phase is ``per_phase`` for a wye device or a machine (CIM gives a
machine no connection), and core ``delta_to_wye``'s injections for a delta one (D4-1, D5-3).
"""
from __future__ import annotations

import cimprofiles.cim18.cim18v17 as cim

from cimhub_core.derived.load import delta_to_wye
from cimhub_core.getters import describe
from cimhub_core.getters.der import DerOutput
from cimhub_core.getters.load import PhaseLoads
from cimhub_core.getters.phase_power import PhasePower
from cimhub_core.getters.terminals import get_terminal_nodes
from cimhub_distopf.exporter.phases import PHASE_LETTER, phase_letters

WYE = (cim.PhaseShuntConnectionKind.Y, cim.PhaseShuntConnectionKind.Yn)


def device_node(equipment, phases, context, bus_phases: dict[int, str]) -> cim.ConnectivityNode:
    """The ConnectivityNode (a bus of the case) ``equipment`` connects to on ``phases``; a node with no bus id, s1/s2
    (D9) and a phase the bus doesn't have raise."""
    [node] = get_terminal_nodes(equipment)
    if node.mRID not in context.bus_ids:
        raise ValueError(f"{describe(equipment)}: its node {node.mRID!r} is not a bus of the case")
    bus = bus_phases[context.bus_ids[node.mRID]]
    missing = [letter for letter in phase_letters(phases, equipment) if letter not in bus]
    if missing:
        raise ValueError(f"{describe(equipment)}: on phase {''.join(missing)}, which its bus (phases {bus!r}) "
                         f"doesn't have")
    return node


def phase_power(equipment, power: PhaseLoads | DerOutput) -> dict[str, PhasePower]:
    """Phase letter -> the device's power on it, in ``power``'s units and sign."""
    connection = power.connection
    if connection in WYE or (connection is None and isinstance(equipment, cim.RotatingMachine)):
        per_phase = power.per_phase
    elif connection is cim.PhaseShuntConnectionKind.D:
        if len(power.phases) < 2:
            raise ValueError(f"{describe(equipment)}: a delta connection on one phase conductor")
        per_phase = delta_to_wye(power)
    else:
        name = getattr(connection, "value", connection)
        raise ValueError(f"{describe(equipment)}: phaseConnection {name}; DistOPF has wye and delta devices only")
    return {PHASE_LETTER[phase]: value for phase, value in per_phase.items()}


def sum_or_none(values: list[float | None]) -> float | None:
    """The sum, or None when any value is None: one device with no limit leaves the bus's row with none."""
    if any(value is None for value in values):
        return None
    return sum(values)
