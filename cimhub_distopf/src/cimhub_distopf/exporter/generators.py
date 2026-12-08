"""gen_data rows (EXPORT_MAPPING.md D5): one per bus, its PV inverters and synchronous machines summed per phase.

``p_<ph>``/``q_<ph>`` are CIM's snapshot output in the generation sign (``get_der_output``, D5-1), per phase as
``devices.phase_power`` gives it. A generator's ratedS and q limits are split evenly over its phase conductors.
``control_variable`` and ``gen_shape`` are left blank: fixed P and Q, no schedule until D7.
"""
from __future__ import annotations

from typing import NamedTuple

import cimprofiles.cim18.cim18v17 as cim

from cimhub_core.getters import describe
from cimhub_core.getters.der import get_der_output, get_inverter_rating, get_machine_rating
from cimhub_core.getters.phase_power import PhasePower
from cimhub_core.names import export_name
from cimhub_distopf.exporter.devices import device_node, phase_power, sum_or_none
from cimhub_distopf.exporter.per_unit import power_pu
from cimhub_distopf.exporter.phases import phases_text
from cimhub_distopf.schema import distopf_schema as schema

SIGN = "generation"  # DistOPF's p and q are injections (DO-6)


class Generator(NamedTuple):
    node: cim.ConnectivityNode
    injections: dict[str, PhasePower]  # phase letter -> W, VAr injected on that phase
    rated_s: float  # VA, over its phases
    min_q: float | None  # VAr, generation sign, over its phases
    max_q: float | None


def export(context, bus_phases: dict[int, str]) -> list[schema.GeneratorRecord]:
    """One GeneratorRecord per bus with an in-service generator, in bus id order."""
    by_bus = {}
    for equipment in context.generators:
        found = generator(equipment, context, bus_phases)
        by_bus.setdefault(context.bus_ids[found.node.mRID], []).append(found)
    return [generator_record(bus_id, by_bus[bus_id], context) for bus_id in sorted(by_bus)]


def generator(equipment: cim.PowerElectronicsConnection | cim.SynchronousMachine, context,
              bus_phases: dict[int, str]) -> Generator:
    output = get_der_output(equipment, "W", "VAr", sign=SIGN)
    node = device_node(equipment, output.phases, context, bus_phases)
    injections = phase_power(equipment, output)
    absorbing = {letter: power.p for letter, power in injections.items() if power.p < 0}
    if absorbing:
        raise ValueError(f"{describe(equipment)}: absorbs active power (W by phase {absorbing}); DistOPF's "
                         f"generators can't")
    if isinstance(equipment, cim.SynchronousMachine):
        rating = get_machine_rating(equipment, "VA", "VAr", sign=SIGN)
    else:
        rating = get_inverter_rating(equipment, "VA", "VAr", sign=SIGN)
    return Generator(node, injections, rating.rated_s, rating.min_q, rating.max_q)


def generator_record(bus_id: int, generators: list[Generator], context) -> schema.GeneratorRecord:
    """The bus's generators summed per phase, in pu; a q limit is blank when a generator on the phase has none."""
    s_base = context.s_base
    fields = {}
    for letter in "abc":
        on_phase = [found for found in generators if letter in found.injections]
        if not on_phase:
            continue
        fields[f"p_{letter}"] = power_pu(sum(found.injections[letter].p for found in on_phase), s_base)
        fields[f"q_{letter}"] = power_pu(sum(found.injections[letter].q for found in on_phase), s_base)
        fields[f"s_{letter}_max"] = power_pu(sum(share(found, found.rated_s) for found in on_phase), s_base)
        fields[f"q_{letter}_min"] = power_pu(sum_or_none([share(found, found.min_q) for found in on_phase]), s_base)
        fields[f"q_{letter}_max"] = power_pu(sum_or_none([share(found, found.max_q) for found in on_phase]), s_base)
    letters = [letter for found in generators for letter in found.injections]
    return schema.GeneratorRecord(id=bus_id, name=export_name(generators[0].node, context.name_source),
                                  phases=phases_text(letters), **fields)


def share(found: Generator, value: float | None) -> float | None:
    """A generator's rating or limit on one of its phase conductors."""
    return None if value is None else value / len(found.injections)
