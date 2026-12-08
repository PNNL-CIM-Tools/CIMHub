"""bus_data load columns (EXPORT_MAPPING.md D4): each bus's in-service EnergyConsumers summed per phase.

A wye load is ``get_phase_loads``' per phase; a delta load is its branches as wye injections (core
``delta_to_wye``, D4-1). ``cvr_p``/``cvr_q`` are core ``cvr_factors`` of each load's response (D4-2), weighted by
|p| and |q| over the bus's loads (D4-3). ``load_shape`` names the bus's ConformLoads' one LoadGroup (D4-4).
"""
from __future__ import annotations

from typing import NamedTuple

import cimprofiles.cim18.cim18v17 as cim

from cimhub_core.derived.load import CvrFactors, cvr_factors, delta_to_wye
from cimhub_core.getters import describe
from cimhub_core.getters.load import get_load_response, get_phase_loads
from cimhub_core.getters.load_schedule import get_load_schedule
from cimhub_core.getters.phase_power import PhasePower
from cimhub_core.getters.terminals import get_terminal_nodes
from cimhub_core.names import export_name
from cimhub_distopf.exporter.per_unit import power_pu
from cimhub_distopf.exporter.phases import PHASE_LETTER, phase_letters

WYE = (cim.PhaseShuntConnectionKind.Y, cim.PhaseShuntConnectionKind.Yn)


class ConsumerLoad(NamedTuple):
    consumer: cim.EnergyConsumer
    bus_id: int
    injections: dict[str, PhasePower]  # phase letter -> W, VAr drawn on that phase
    total: PhasePower  # W, VAr: the weights of its CVR factors
    cvr: CvrFactors
    shape: str | None  # its LoadGroup's export name


def export(context, bus_phases: dict[int, str]) -> dict[int, dict]:
    """Bus id -> its BusRecord load fields, for each bus with an in-service load."""
    by_bus = {}
    for consumer in context.consumers:
        load = consumer_load(consumer, context, bus_phases)
        by_bus.setdefault(load.bus_id, []).append(load)
    return {bus_id: bus_fields(loads, context.s_base) for bus_id, loads in by_bus.items()}


def consumer_load(consumer: cim.EnergyConsumer, context, bus_phases: dict[int, str]) -> ConsumerLoad:
    [node] = get_terminal_nodes(consumer)
    if node.mRID not in context.bus_ids:
        raise ValueError(f"{describe(consumer)}: its node {node.mRID!r} is not a bus of the case")
    bus_id = context.bus_ids[node.mRID]
    loads = get_phase_loads(consumer, "W", "VAr")
    letters = phase_letters(loads.phases, consumer)  # s1/s2 raise (D9)
    missing = [letter for letter in letters if letter not in bus_phases[bus_id]]
    if missing:
        raise ValueError(f"{describe(consumer)}: on phase {''.join(missing)}, which its bus (phases "
                         f"{bus_phases[bus_id]!r}) doesn't have")

    if loads.connection in WYE:
        per_phase = loads.per_phase
    elif loads.connection is cim.PhaseShuntConnectionKind.D:
        if len(loads.phases) < 2:
            raise ValueError(f"{describe(consumer)}: a delta load on one phase conductor")
        per_phase = delta_to_wye(loads)
    else:
        connection = getattr(loads.connection, "value", loads.connection)
        raise ValueError(f"{describe(consumer)}: phaseConnection {connection}; DistOPF has wye and delta loads only")
    injections = {PHASE_LETTER[phase]: power for phase, power in per_phase.items()}
    return ConsumerLoad(consumer, bus_id, injections, loads.total, cvr_factors(get_load_response(consumer)),
                        load_shape(consumer, context.name_source))


def load_shape(consumer: cim.EnergyConsumer, name_source: str) -> str | None:
    """The export name of a ConformLoad's LoadGroup; a NonConformLoad's group raises."""
    schedule = get_load_schedule(consumer)
    if schedule is None:
        return None
    if not schedule.conform:
        raise ValueError(f"{describe(consumer)}: a NonConformLoad's group schedule is in value units; DistOPF's "
                         f"load_shape is a multiplier")
    return export_name(schedule.group, name_source)


def bus_fields(loads: list[ConsumerLoad], s_base: float) -> dict:
    """The summed pl_*/ql_* in pu, the |p|- and |q|-weighted CVR factors and the one load shape of a bus's loads."""
    shapes = {load.shape for load in loads}
    if len(shapes) > 1:
        named = sorted(f"{load.consumer.mRID}: {load.shape}" for load in loads)
        raise ValueError(f"loads on one bus follow different shapes {named}; a DistOPF bus has one load_shape")
    fields = {"has_load": True, "load_shape": shapes.pop()}
    for letter in "abc":
        power = PhasePower(sum(load.injections[letter].p for load in loads if letter in load.injections),
                           sum(load.injections[letter].q for load in loads if letter in load.injections))
        fields[f"pl_{letter}"], fields[f"ql_{letter}"] = power_pu(power, s_base)
    fields["cvr_p"] = weighted_mean([(load.cvr.p, abs(load.total.p)) for load in loads])
    fields["cvr_q"] = weighted_mean([(load.cvr.q, abs(load.total.q)) for load in loads])
    return fields


def weighted_mean(pairs: list[tuple[float, float]]) -> float:
    """The mean of the values weighted by the weights; 0 when every weight is 0 (no power, so no voltage slope)."""
    weight = sum(weight for _, weight in pairs)
    if weight == 0:
        return 0.0
    return sum(value * weight for value, weight in pairs) / weight
