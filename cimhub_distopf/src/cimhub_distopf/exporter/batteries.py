"""bat_data rows (EXPORT_MAPPING.md D5): one per bus, its battery inverters summed.

bat_data holds totals; DistOPF splits p, q and the ratings evenly over ``phases``. ``p``/``q`` are CIM's snapshot
output, discharge positive. ratedE and storedE are required (D5-2); minimumE and the efficiencies are blank when
unset. The state of charge is the bus's stored energy over its capacity, and its batteries must share their
efficiencies.
"""
from __future__ import annotations

from typing import NamedTuple

import cimprofiles.cim18.cim18v17 as cim

from cimhub_core.getters import describe
from cimhub_core.getters.der import (BatteryRating, InverterRating, get_battery_unit, get_der_output,
                                     get_inverter_rating, get_inverter_unit)
from cimhub_core.getters.phase_power import PhasePower
from cimhub_core.names import export_name
from cimhub_distopf.exporter.devices import device_node, sum_or_none
from cimhub_distopf.exporter.per_unit import energy_pu, power_pu
from cimhub_distopf.exporter.phases import is_split, phase_letters, phases_text
from cimhub_distopf.schema import distopf_schema as schema

SIGN = "generation"  # DistOPF's p and q are injections, discharge positive (DO-6)
EFFICIENCIES = ("charging_efficiency", "discharging_efficiency")


class Battery(NamedTuple):
    connection: cim.PowerElectronicsConnection
    node: cim.ConnectivityNode
    letters: list[str]
    output: PhasePower  # W, VAr, discharge positive
    inverter: InverterRating  # VA, VAr, generation sign
    unit: BatteryRating  # Wh; efficiencies in pu


def export(context, bus_phases: dict[int, str]) -> list[schema.BatteryRecord]:
    """One BatteryRecord per bus with an in-service battery, in bus id order."""
    by_bus = {}
    for connection in context.batteries:
        found = battery(connection, context, bus_phases)
        by_bus.setdefault(context.bus_ids[found.node.mRID], []).append(found)
    return [battery_record(bus_id, by_bus[bus_id], context) for bus_id in sorted(by_bus)]


def battery(connection: cim.PowerElectronicsConnection, context, bus_phases: dict[int, str]) -> Battery:
    output = get_der_output(connection, "W", "VAr", sign=SIGN)
    if is_split(output.phases):
        raise ValueError(f"{describe(connection)}: a battery on a split-phase secondary; bat_data has no s1/s2 "
                         f"columns (D9-4)")
    node = device_node(connection, output.phases, context, bus_phases)
    unit = get_inverter_unit(connection)
    rating = get_battery_unit(unit, "W", "Wh", sign=SIGN, efficiency_unit="pu")
    for attribute, value in (("ratedE", rating.rated_e), ("storedE", rating.stored_e)):
        if value is None:
            raise ValueError(f"{describe(unit)}: {attribute} is unset; bat_data needs energy_capacity and start_soc")
    return Battery(connection, node, phase_letters(output.phases, connection), output.total,
                   get_inverter_rating(connection, "VA", "VAr", sign=SIGN), rating)


def battery_record(bus_id: int, batteries: list[Battery], context) -> schema.BatteryRecord:
    """The bus's batteries summed, in pu; a limit is blank when a battery has none."""
    s_base = context.s_base
    for name in EFFICIENCIES:
        if len({getattr(found.unit, name) for found in batteries}) > 1:
            named = sorted(f"{found.connection.mRID}: {getattr(found.unit, name)}" for found in batteries)
            raise ValueError(f"batteries on one bus with different {name} {named}; a bat_data row has one")
    rated_e = sum(found.unit.rated_e for found in batteries)
    minimum_e = sum_or_none([found.unit.minimum_e for found in batteries])
    return schema.BatteryRecord(
        id=bus_id, name=export_name(batteries[0].node, context.name_source),
        phases=phases_text([letter for found in batteries for letter in found.letters]),
        s_max=power_pu(sum(found.inverter.rated_s for found in batteries), s_base),
        energy_capacity=energy_pu(rated_e, s_base),
        start_soc=sum(found.unit.stored_e for found in batteries) / rated_e,
        min_soc=None if minimum_e is None else minimum_e / rated_e,
        charge_efficiency=batteries[0].unit.charging_efficiency,
        discharge_efficiency=batteries[0].unit.discharging_efficiency,
        p=power_pu(sum(found.output.p for found in batteries), s_base),
        q=power_pu(sum(found.output.q for found in batteries), s_base),
        q_min=power_pu(sum_or_none([found.inverter.min_q for found in batteries]), s_base),
        q_max=power_pu(sum_or_none([found.inverter.max_q for found in batteries]), s_base),
    )
