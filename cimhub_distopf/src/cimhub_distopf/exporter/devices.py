"""A shunt device's bus and its power per phase token (EXPORT_MAPPING.md D4, D5, D9), shared by loads and DER.

A device reaches its bus through its terminal's ConnectivityNode, and must sit on phases the bus has (DistOPF drops
the rest, ``check_connection``). Its power per phase is ``per_phase`` for a wye device or a machine (CIM gives a
machine no connection), and core ``delta_to_wye``'s injections for a delta one (D4-1, D5-3). On a split-phase
secondary a wye device is on its legs (s1, s2), a delta load across them is ``s1s2``, and a delta DER is half on
each leg (D9-2): DistOPF has no s1s2 generator column.
"""
from __future__ import annotations

import cimprofiles.cim18.cim18v17 as cim

from cimhub_core.derived.load import delta_to_wye
from cimhub_core.getters import describe
from cimhub_core.getters.der import DerOutput
from cimhub_core.getters.load import PhaseLoads
from cimhub_core.getters.phase_power import PhasePower
from cimhub_core.getters.terminals import get_terminal_nodes
from cimhub_distopf.exporter.phases import TOKEN, is_split, phase_tokens, tokens_of

WYE = (cim.PhaseShuntConnectionKind.Y, cim.PhaseShuntConnectionKind.Yn)


def device_node(equipment, phases, context, bus_phases: dict[int, str]) -> cim.ConnectivityNode:
    """The ConnectivityNode (a bus of the case) ``equipment`` connects to on ``phases``; a node with no bus id and a
    phase the bus doesn't have raise."""
    [node] = get_terminal_nodes(equipment)
    if node.mRID not in context.bus_ids:
        raise ValueError(f"{describe(equipment)}: its node {node.mRID!r} is not a bus of the case")
    bus = bus_phases[context.bus_ids[node.mRID]]
    missing = [token for token in phase_tokens(phases) if token not in tokens_of(bus)]
    if missing:
        raise ValueError(f"{describe(equipment)}: on phase {''.join(missing)}, which its bus (phases {bus!r}) "
                         f"doesn't have")
    return node


def phase_power(equipment, power: PhaseLoads | DerOutput) -> dict[str, PhasePower]:
    """Phase token -> the device's power on it, in ``power``'s units and sign."""
    connection = power.connection
    if is_split(power.phases):
        return split_power(equipment, power)
    if connection in WYE or (connection is None and isinstance(equipment, cim.RotatingMachine)):
        per_phase = power.per_phase
    elif connection is cim.PhaseShuntConnectionKind.D:
        if len(power.phases) < 2:
            raise ValueError(f"{describe(equipment)}: a delta connection on one phase conductor")
        per_phase = delta_to_wye(power)
    else:
        name = getattr(connection, "value", connection)
        raise ValueError(f"{describe(equipment)}: phaseConnection {name}; DistOPF has wye and delta devices only")
    return {TOKEN[phase]: value for phase, value in per_phase.items()}


def split_power(equipment, power: PhaseLoads | DerOutput) -> dict[str, PhasePower]:
    """A device on a split-phase secondary: wye on its legs; delta across s1-s2 as ``s1s2`` (a load) or half on each
    leg (a DER, D9-2)."""
    if power.connection in WYE:
        return {TOKEN[phase]: value for phase, value in power.per_phase.items()}
    if power.connection is not cim.PhaseShuntConnectionKind.D:
        name = getattr(power.connection, "value", power.connection)
        raise ValueError(f"{describe(equipment)}: phaseConnection {name} on a split-phase secondary; DistOPF has "
                         f"legs to neutral and s1-s2 only")
    if phase_tokens(power.phases) != ["s1", "s2"]:
        raise ValueError(f"{describe(equipment)}: a delta connection on {phase_tokens(power.phases)}; across a "
                         f"secondary is s1-s2")
    if isinstance(equipment, cim.EnergyConsumer):
        return {"s1s2": power.total}
    half = PhasePower(power.total.p / 2, power.total.q / 2)
    return {"s1": half, "s2": half}


def sum_or_none(values: list[float | None]) -> float | None:
    """The sum, or None when any value is None: one device with no limit leaves the bus's row with none."""
    if any(value is None for value in values):
        return None
    return sum(values)
