"""gen_data rows (EXPORT_MAPPING.md D5): one per bus, its PV inverters and synchronous machines summed per phase.

``p_<ph>``/``q_<ph>`` are CIM's snapshot output in the generation sign (``get_der_output``, D5-1), per phase as
``devices.phase_power`` gives it. A generator's ratedS and q limits are split evenly over its phase conductors.
``control_variable`` is blank: fixed P and Q.

A row with a scheduled generator (D7) has ``gen_shape`` ``<bus name>_gen``: ``p_<ph>`` is the row's peak over the
steps and the column is the row's p at each step over that peak (D7-1), one multiplier for every phase. A scheduled
generator's p is split evenly over its phases, and its q, held by DistOPF, must be constant (D7-2).

On a split-phase secondary a generator is on its legs (``s1``, ``s2``; a 240 V one half on each, D9-2), and the row
names its bus's ``primary_phase`` (D9).
"""
from __future__ import annotations

import math
from typing import NamedTuple

import cimprofiles.cim18.cim18v17 as cim

from cimhub_core.getters import describe
from cimhub_core.getters.device_schedule import DeviceSchedule
from cimhub_core.getters.der import get_der_output, get_inverter_rating, get_machine_rating
from cimhub_core.getters.phase_power import PhasePower
from cimhub_core.names import export_name
from cimhub_distopf.exporter.devices import device_node, phase_power, sum_or_none
from cimhub_distopf.exporter.per_unit import power_pu
from cimhub_distopf.exporter.phases import TOKENS, phases_text
from cimhub_distopf.exporter.schedules import Curve, check_timing, device_timing
from cimhub_distopf.schema import distopf_schema as schema

SIGN = "generation"  # DistOPF's p and q are injections (DO-6)


class Generator(NamedTuple):
    node: cim.ConnectivityNode
    injections: dict[str, PhasePower]  # phase token -> W, VAr injected on that phase
    rated_s: float  # VA, over its phases
    min_q: float | None  # VAr, generation sign, over its phases
    max_q: float | None
    schedule: DeviceSchedule | None  # its points (W, VAr, generation sign), or None when it has none


def export(context, bus_phases: dict[int, str],
           primary_phases: dict[int, str]) -> tuple[list[schema.GeneratorRecord], list[Curve]]:
    """One GeneratorRecord per bus with an in-service generator, in bus id order, and the rows' multiplier curves."""
    by_bus = {}
    for equipment in context.generators:
        found = generator(equipment, context, bus_phases)
        by_bus.setdefault(context.bus_ids[found.node.mRID], []).append(found)
    records, curves = [], []
    for bus_id in sorted(by_bus):
        record, curve = generator_record(bus_id, by_bus[bus_id], context, primary_phases.get(bus_id))
        records.append(record)
        curves += [curve] if curve is not None else []
    return records, curves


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
    schedule = context.device_schedules.get(equipment.mRID)
    if schedule is not None:
        check_scheduled(equipment, output, schedule)
    return Generator(node, injections, rating.rated_s, rating.min_q, rating.max_q, schedule)


def check_scheduled(equipment, output, schedule: DeviceSchedule) -> None:
    """A scheduled generator's points must give a p per phase and a q DistOPF holds (D7-2)."""
    if output.connection is cim.PhaseShuntConnectionKind.D and len(output.phases) < 3:
        raise ValueError(f"{describe(schedule.schedule)}: on a delta DER on {len(output.phases)} phase conductors, "
                         f"whose wye injections mix p and q at each step")
    if schedule.p is None:
        raise ValueError(f"{describe(schedule.schedule)}: its points carry no p; gen_shape multiplies p")
    if min(schedule.p) < 0:
        raise ValueError(f"{describe(schedule.schedule)}: absorbs active power at a step (W {min(schedule.p)}); "
                         f"DistOPF's generators can't")
    if schedule.q is not None and not all(math.isclose(q, schedule.q[0], abs_tol=1e-6) for q in schedule.q):
        raise ValueError(f"{describe(schedule.schedule)}: q varies over its points ({min(schedule.q)} to "
                         f"{max(schedule.q)} VAr); DistOPF holds a generator's q")


def generator_record(bus_id: int, generators: list[Generator], context,
                     primary_phase: str | None) -> tuple[schema.GeneratorRecord, Curve | None]:
    """The bus's generators summed per phase, in pu, and its multiplier curve (None with no schedule); a q limit is
    blank when a generator on the phase has none."""
    s_base = context.s_base
    name = export_name(generators[0].node, context.name_source)
    power, shape, curve = row_output(generators, name)
    fields = {}
    for letter in TOKENS:
        on_phase = [found for found in generators if letter in found.injections]
        if not on_phase:
            continue
        fields[f"p_{letter}"] = power_pu(power[letter][0], s_base)
        fields[f"q_{letter}"] = power_pu(power[letter][1], s_base)
        fields[f"s_{letter}_max"] = power_pu(sum(share(found, found.rated_s) for found in on_phase), s_base)
        fields[f"q_{letter}_min"] = power_pu(sum_or_none([share(found, found.min_q) for found in on_phase]), s_base)
        fields[f"q_{letter}_max"] = power_pu(sum_or_none([share(found, found.max_q) for found in on_phase]), s_base)
    letters = [letter for found in generators for letter in found.injections]
    record = schema.GeneratorRecord(id=bus_id, name=name, phases=phases_text(letters), gen_shape=shape,
                                    primary_phase=primary_phase, **fields)
    return record, curve


def row_output(generators: list[Generator], name: str) -> tuple[dict[str, tuple[float, float]], str | None,
                                                                 Curve | None]:
    """Phase letter -> the row's (p, q) in W and VAr, its gen_shape and its curve. With no schedule, p and q are the
    snapshot. With one, p is the peak over the steps of the row's p (a scheduled generator's points split evenly over
    its phases, the others' snapshot held), and the curve is p at each step over that peak (D7-1)."""
    scheduled = [found for found in generators if found.schedule is not None]
    letters = sorted({letter for found in generators for letter in found.injections})
    q = {letter: sum(held_q(found, letter) for found in generators if letter in found.injections)
         for letter in letters}
    if not scheduled:
        return {letter: (sum(found.injections[letter].p for found in generators if letter in found.injections),
                         q[letter]) for letter in letters}, None, None
    check_timing([Curve(describe(found.schedule.schedule), device_timing(found.schedule), {}) for found in scheduled])
    steps = len(scheduled[0].schedule.p)
    series = {letter: [sum(step_p(found, letter, step) for found in generators if letter in found.injections)
                       for step in range(steps)] for letter in letters}
    peak = {letter: max(values) for letter, values in series.items()}
    multipliers = {letter: [value / peak[letter] for value in series[letter]] for letter in letters if peak[letter]}
    if not multipliers:
        return {letter: (0.0, q[letter]) for letter in letters}, None, None
    first = next(iter(multipliers.values()))
    for letter, values in multipliers.items():
        if not all(math.isclose(value, base, rel_tol=1e-9, abs_tol=1e-12) for value, base in zip(values, first)):
            raise ValueError(f"gen_data {name!r}: its phases {sorted(multipliers)} follow different multipliers at "
                             f"some step; gen_shape scales every phase of a row by one")
    shape = f"{name}_gen"
    curve = Curve(f"gen_data {name!r}", device_timing(scheduled[0].schedule), {shape: first})
    return {letter: (peak[letter], q[letter]) for letter in letters}, shape, curve


def step_p(found: Generator, letter: str, step: int) -> float:
    """A generator's p on one phase at one step: its points split evenly, or its snapshot held."""
    if found.schedule is None:
        return found.injections[letter].p
    return found.schedule.p[step] / len(found.injections)


def held_q(found: Generator, letter: str) -> float:
    """A generator's q on one phase: its constant points split evenly (D7-2), or its snapshot."""
    if found.schedule is None or found.schedule.q is None:
        return found.injections[letter].q
    return found.schedule.q[0] / len(found.injections)


def share(found: Generator, value: float | None) -> float | None:
    """A generator's rating or limit on one of its phase conductors."""
    return None if value is None else value / len(found.injections)
