"""ConnectivityNode BaseVoltage -> each bus's ``SetkVBase`` (``EXPORT_MAPPING.md#bus-voltage-bases``).

``CalcVoltageBases`` gives each bus the ``voltagebases`` value it finds nearest the bus's no-load voltage. That is a
guess, and a four-wire delta secondary, 120 V legs beside a 208 V high leg, defeats it: a utility feeder's went on
0.48 kV, its legs at 0.44 pu, and a 0.24 kV guess still reads them at 0.86 pu. So every bus is set from the
model's BaseVoltage after it: to neutral ``LL / sqrt(3)``, or ``LL / 2`` on a split-phase (s1/s2) bus, whose 120 V
legs are half its 240 V. A bus has one base in DSS, so a high leg still reads against its bus's lighting legs
(208 V on 120 V, about 1.73 pu): not corrected for.

A bus is a ConnectivityNode with a terminal of exported equipment; a BusbarSection writes no record (H3), so a node
of only BusbarSections is not a DSS bus, and ``SetkVBase`` on it would fail. A node with no BaseVoltage (nor a
VoltageLevel's, ``get_base_voltage``'s rule) has no nominal in the model, so it keeps CalcVoltageBases' base, as do
the buses a deck adds (a coupled group's ``<group>_1``, H1), which have no node.
"""

from __future__ import annotations

import math

import cimprofiles.cim18.cim18v17 as cim

from cimhub_core.export_slots import Slot
from cimhub_core.getters.base_voltage import SPLIT_PHASE, get_base_voltage
from cimhub_core.getters.terminals import get_terminal_phases
from cimhub_opendss.exporter.buses import BUS_CLASSES
from cimhub_opendss.schema import opendss_schema as schema

CIM_CLASSES = (cim.ConnectivityNode,)
NATIVE_CLASS = schema.Kvbase

SLOTS = {NATIVE_CLASS: {
    "name": Slot("written", "the ConnectivityNode's bus (Names.bus), for a node with a terminal of exported equipment "
                            "and a BaseVoltage; others keep CalcVoltageBases' base"),
    "kVLN": Slot("written", "get_base_voltage(node, kV, LL) / sqrt(3); a split-phase (s1/s2) bus's / 2"),
}}


def export(context) -> list[schema.Kvbase]:
    """One record per bus, in the network's ConnectivityNode order."""
    return [NATIVE_CLASS(name=context.names.bus(node), kVLN=_line_to_neutral(node))
            for node in context.objects(*CIM_CLASSES)
            if _has_base_voltage(node)
            and any(not isinstance(terminal.ConductingEquipment, BUS_CLASSES) for terminal in node.Terminals)]


def _has_base_voltage(node: cim.ConnectivityNode) -> bool:
    """Whether ``get_base_voltage`` finds one: a node in a VoltageLevel takes the level's, else its own."""
    container = node.ConnectivityNodeContainer
    holder = container if isinstance(container, cim.VoltageLevel) else node
    return holder.BaseVoltage is not None


def _line_to_neutral(node: cim.ConnectivityNode) -> float:
    line_to_line = get_base_voltage(node, "kV", form="LL")
    split_phase = any(phase in SPLIT_PHASE for terminal in node.Terminals for phase in get_terminal_phases(terminal))
    return line_to_line / 2 if split_phase else line_to_line / math.sqrt(3)
