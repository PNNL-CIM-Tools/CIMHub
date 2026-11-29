"""StaticSynchronousCompensator -> FACTS device, shunt only (``EXPORT_MAPPING.md#facts-device-shunt-only``).

The importer's P2-2 inverted: SHMX from ratedI (``rating_from_ka``), VSET and FCREG from the device's voltage
``RegulatingControl``, MODE from inService. J is 0, and the series element's fields stay blank.
"""

from __future__ import annotations

import cimprofiles.cim18.cim18v17 as cim

import cimhub_raw.schema.raw_v34.raw34_schema as schema
from cimhub_core.export_slots import Slot
from cimhub_core.getters import describe, required_qty
from cimhub_core.getters.base_voltage import get_base_voltage
from cimhub_core.getters.control import get_regulating_control
from cimhub_core.getters.in_service import get_in_service
from cimhub_raw.exporter.bus import raw_bus
from cimhub_raw.exporter.identity import terminal_buses
from cimhub_raw.importer.cimtbl.derived import per_unit_from_kv, rating_from_ka

NATIVE_CLASS = schema.FactsDeviceRecord
CIM_CLASSES = (cim.StaticSynchronousCompensator,)
NAME_WIDTH = 12

_SERIES = "the series element's; a shunt-only device has none"
SLOTS = {NATIVE_CLASS: {
    "name": Slot("written", "NAME: the device's name, the record's key (unset or over 12 characters raises)"),
    "ibus": Slot("written", "I: the busNumber of the device's terminal"),
    "jbus": Slot("rule", "J: 0, shunt only (a StaticSynchronousCompensator has no series element)"),
    "mode": Slot("rule", "MODE: 0 when inService is false, else 1"),
    **{slot: Slot("unset", f"{slot.upper()}: {_SERIES}")
       for slot in ("pdes", "qdes", "trmx", "vtmn", "vtmx", "vsmx", "imx", "linx", "set1", "set2", "vsref", "mname")},
    "vset": Slot("written", "VSET: get_regulating_control target in kV over the regulated bus's BASKV"),
    "shmx": Slot("written", "SHMX: rating_from_ka(ratedI, BASKV of I), MVA at unity voltage"),
    "rmpct": Slot("unset", "RMPCT: a shunt's participation share has no CIM home (CIM 18 gap)"),
    "owner": Slot("unset", "OWNER: ownership is an asset concept (CIM 18 gap)"),
    "remot": Slot("written", "FCREG: the busNumber of the control's terminal, its own bus included (E6a-1)"),
    "nreg": Slot("unset", "NREG: a node of a node-breaker block, written by E5"),
}}


def export(context) -> list[schema.FactsDeviceRecord]:
    """One FACTS device per StaticSynchronousCompensator, by NAME."""
    records = [_record(device, context) for device in context.objects(cim.StaticSynchronousCompensator)]
    return sorted(records, key=lambda record: record.name)


def _record(device, context) -> schema.FactsDeviceRecord:
    if not device.name or len(device.name) > NAME_WIDTH:
        raise ValueError(f"{describe(device)}: name {device.name!r} is no RAW NAME (1 to {NAME_WIDTH} characters), "
                         "the FACTS device's key")
    control = device.RegulatingControl
    if control is None or control.mode is not cim.RegulatingControlModeKind.voltage:
        raise ValueError(f"{describe(device)}: a FACTS device's shunt holds VSET; it needs a voltage RegulatingControl")
    if control.enabled is False or device.controlEnabled is False:
        raise ValueError(f"{describe(device)}: its control is disabled; a shunt-only FACTS device has no locked mode")
    (bus,) = terminal_buses(device, context)
    regulated = control.Terminal.TopologicalNode
    return schema.FactsDeviceRecord(
        name=device.name, ibus=bus, jbus=0, mode=0 if get_in_service(device, which="actual") is False else 1,
        vset=per_unit_from_kv(get_regulating_control(control, "kV").target,
                              get_base_voltage(regulated, "kV", form="LL")),
        shmx=rating_from_ka(required_qty(device, "ratedI", "kA"), get_base_voltage(device, "kV", form="LL")),
        remot=context.bus_numbers[raw_bus(regulated, context)])
