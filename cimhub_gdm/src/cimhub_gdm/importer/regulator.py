"""DistributionRegulator → VoltageRegulator per unit, with its tap changer and control (GDM_MAPPING.md §19).

A regulator with a controller per phase is one single-phase step-voltage regulator per phase, as CIMTBL-Models
``regulator_example.cimtbl`` writes it (OPEN_DECISIONS 7, DSS-13): a VoltageRegulator ``vr_<name>[_<phase>]``, named
``<name>[_<phase>]``. One controller serving A, B and C (GDM lists the same RegulatorController once per phase) is a
gang-operated bank: one VoltageRegulator ``vr_<name>`` on ABCN, as the DSS (DSS-13) and GridLAB-D (GLM-7) imports
write a gang. Each unit has two AutoTransformerEnds (end 1 the S side on bus 1, end 2 the L side on bus 2), lugs S,
L, SL and one series winding S→SL tapped at L. The RatioTapChanger ``<vr>_tap`` sits on the AutoTransformerEnd of
the controller's ``tapped_winding``; its TapChangerControl ``<vr>_ctrl`` monitors the Terminal on the controlled bus,
the unit's own or, remote sensing, one on another bus. A unit's ends are ``<phases>N``, each ``grounded`` as its
winding ``is_grounded`` (B27). The regulator's catalog data is a TapChangerInfo ``tci_<equipment>`` (B17), each tap
changer's AssetDatasheet. cim18v17 has no AutoTransformer configuration, so the catalog impedance goes on each unit
as a TransformerMeshImpedance ``<vr>_mesh_12`` between its ends: r the two windings' resistances in series, x the
coupling reactance, in percent on end 1's baseU and ratedS (user, 2026-12-07).
"""

from __future__ import annotations

import math
from typing import NamedTuple

from cimbuilder.object_builder import (
    RatioTapChangerBuilder,
    TapChangerControlBuilder,
    TapChangerInfoBuilder,
    VoltageRegulatorBuilder,
)
from cimhub_core.cimtbl import Field
from cimhub_core.getters.terminals import get_terminal_phases
from cimtables.units import Qty
from gdm.systems.distribution.controllers import RegulatorController
from gdm.systems.distribution.enums import ConnectionType, Phase

from cimhub_gdm.importer.shared import (
    PHASE,
    UUID_FIELD,
    Naming,
    bus_base_voltage,
    bus_mrid,
    container_mrid,
    name_field,
    object_mrid,
    phases_text,
    qty,
    require_in_service,
)
from cimhub_gdm.importer.transformer import coil_voltage, instance_taps, tap_step

PREFIX = "vr_"
INFO_PREFIX = "tci_"

#: ANSI C57.15 lugs: (designation, sequenceNumber, the end it lands on or None).
LUGS = (("S", 1, 1), ("L", 2, 2), ("SL", 3, None))

FIELDS_DistributionRegulator = {
    "uuid": UUID_FIELD,
    "name": name_field(PREFIX),
    "substation": Field("structural", note="EquipmentContainer when there is no feeder"),
    "feeder": Field("structural", note="EquipmentContainer"),
    "in_service": Field("structural", note="False raises: no CIM home"),
    "buses": Field("structural", note="end 1 (S) on bus 1, end 2 (L) on bus 2"),
    "winding_phases": Field("structural", note="one VoltageRegulator per phase, ends <phase>N, or one gang unit "
                                               "on ABCN; the same on both windings"),
    "tap_positions": Field("structural", note="RatioTapChanger step on the tapped winding (tap_step); the catalog "
                                              "winding's when nominal"),
    "equipment": Field("structural", note=f"TapChangerInfo {INFO_PREFIX}<equipment>; two wye windings of one "
                                             "rating; its r and x the unit's TransformerMeshImpedance"),
    "controllers": Field("structural", note="a TapChangerControl per unit: one per phase, matched by "
                                            "controlled_phase, or one shared controller for a gang unit"),
}
FIELDS_RegulatorController = {
    "uuid": Field("untranscribed", note="inline: no CIM object of its own"),
    "name": Field("untranscribed", note="inline; the control is named after its regulator"),
    "tapped_winding": Field("structural", note="1-based; the end the RatioTapChanger sits on (default 2, the L side)"),
    "delay": Field("copied", (("add_regulating_control", "initialDelay", None),)),
    "v_setpoint": Field("derived", note="targetValue = v_setpoint × pt_ratio, in V"),
    "min_v_limit": Field("derived", note="minLimitVoltage = min_v_limit × pt_ratio; above max raises"),
    "max_v_limit": Field("derived", note="maxLimitVoltage = max_v_limit × pt_ratio"),
    "pt_ratio": Field("copied", (("add_regulating_control", "ptRatio", None),), note="also scales the voltages"),
    "use_ldc": Field("copied", (("add_regulating_control", "lineDropCompensation", None),)),
    "is_reversible": Field("copied", (("add_regulating_control", "reversible", None),)),
    "ldc_R": Field("derived", note="lineDropR = ldc_R × pt_ratio / ct_primary, in ohm"),
    "ldc_X": Field("derived", note="lineDropX = ldc_X × pt_ratio / ct_primary, in ohm"),
    "ct_primary": Field("copied", (("add_regulating_control", "ctRating", "A"),),
                        note="a plain float in A (I2 exception); also the LDC ohm base"),
    "max_step": Field("untranscribed", note="no CIM home"),
    "bandwidth": Field("derived", note="targetDeadband = bandwidth × pt_ratio, in V"),
    "controlled_bus": Field("structural", note="the Terminal of the unit's end on it; on another bus (remote "
                                               "sensing), its first Terminal by mRID on the controlled phase; none "
                                               "there raises"),
    "controlled_phase": Field("copied", (("add_regulating_control", "monitoredPhase", None),),
                              note="also picks the unit a per-phase controller controls"),
}


class Unit(NamedTuple):
    """One VoltageRegulator a DistributionRegulator is written as: its mRID, name, phase conductors and controller."""

    mrid: str
    name: str
    phases: list[Phase]
    controller: RegulatorController


def add_regulator(network, component, naming: Naming) -> None:
    """A VoltageRegulator per unit (one per phase, or one gang unit), each with its tap changer and control."""
    require_in_service(component)
    label = f"DistributionRegulator {component.name!r}"
    check_regulator(component, label)
    info = tap_changer_info(network, component.equipment, naming)
    for unit in regulator_units(component, naming, label):
        terminals = add_unit(network, component, unit, naming)
        control = add_control(network, component, unit, terminals, naming, label)
        add_tap_changer(network, component, unit, control, info, label)


def regulator_units(component, naming: Naming, label: str) -> list[Unit]:
    """A unit per regulated phase, each with the controller on its phase; or, when one controller serves several
    phases (GDM lists the same RegulatorController once per phase), one gang-operated unit on ABC, as the DSS
    (DSS-13) and GridLAB-D (GLM-7) imports write a gang."""
    phases = regulated_phases(component)
    base = object_mrid(PREFIX, component, "VoltageRegulator", naming)
    controllers = list({controller.uuid: controller for controller in component.controllers}.values())
    if len(controllers) == 1 and len(phases) > 1:
        if set(phases) != {Phase.A, Phase.B, Phase.C}:
            raise ValueError(f"{label}: one controller on {[p.value for p in phases]}; a gang unit is mapped on "
                             "A, B and C")
        return [Unit(base, component.name, phases, controllers[0])]
    by_phase = {Phase(c.controlled_phase): c for c in controllers}
    if set(by_phase) != set(phases):
        raise ValueError(f"{label}: controllers on {sorted(p.value for p in by_phase)} for regulated phases "
                         f"{sorted(p.value for p in phases)}; one per phase, or one for a gang")
    if len(phases) == 1:
        return [Unit(base, component.name, phases, by_phase[phases[0]])]
    return [Unit(f"{base}_{PHASE[phase].lower()}", f"{component.name}_{PHASE[phase].lower()}", [phase],
                 by_phase[phase]) for phase in phases]


def add_unit(network, component, unit: Unit, naming: Naming) -> list:
    """One regulator unit: two AutoTransformerEnds, three lugs, the series winding. Returns its Terminals."""
    equipment = component.equipment
    winding = equipment.windings[0]
    builder = VoltageRegulatorBuilder(network, network.container)
    regulator = builder.create(mRID=unit.mrid, name=unit.name)
    builder.add_connectivity(regulator, EquipmentContainer=container_mrid(component, naming))
    terminals, ends = [], []
    for number, bus in enumerate(component.buses, start=1):
        _, terminal, end = builder.add_auto_transformer_end(regulator, node=bus_mrid(bus, naming), endNumber=number,
                                                            phase=phases_text(unit.phases) + "N",
                                                            BaseVoltage=bus_base_voltage(bus),
                                                            grounded=equipment.windings[number - 1].is_grounded)
        builder.add_electrical(end, baseU=qty(unit_voltage(winding, unit)), ratedS=qty(unit_rating(winding, unit)))
        terminals.append(terminal)
        ends.append(end)
    for designation, sequence, end_number in LUGS:
        builder.add_transformer_lug(regulator, designation=designation, sequenceNumber=sequence,
                                    TransformerEnd=None if end_number is None else ends[end_number - 1].mRID)
    builder.add_transformer_winding(regulator, FromTransformerEnd=ends[0].mRID, ToTransformerEnd=ends[1].mRID,
                                    FromTransformerLug=f"{unit.mrid}_lug_s", ToTransformerLug=f"{unit.mrid}_lug_sl",
                                    AutoTransformerLug=f"{unit.mrid}_lug_l", baseU=qty(unit_voltage(winding, unit)),
                                    ratedS=qty(unit_rating(winding, unit) * (winding.max_tap_pu - 1)))
    resistance, reactance = regulator_impedance(equipment)
    builder.add_mesh_impedance(regulator, FromTransformerEnd=ends[0].mRID, ToTransformerEnd=ends[1].mRID,
                               r=Qty(resistance, "percent"), x=Qty(reactance, "percent"))
    return terminals


def regulator_impedance(equipment) -> tuple[float, float]:
    """(r, x) in percent between the two ends, on end 1's baseU and ratedS: the windings' resistances in series and
    the one coupling reactance. ``check_regulator`` has made the two windings' ratings equal, so their percents share
    that base."""
    return equipment.windings[0].resistance + equipment.windings[1].resistance, equipment.winding_reactances[0]


def add_control(network, component, unit: Unit, terminals: list, naming: Naming, label: str) -> str:
    """A TapChangerControl ``<unit>_ctrl`` from the unit's RegulatorController (GDM_MAPPING.md §5)."""
    controller = unit.controller
    if controller.min_v_limit > controller.max_v_limit:
        raise ValueError(f"{label}: min_v_limit {controller.min_v_limit} is above max_v_limit "
                         f"{controller.max_v_limit}")
    phase = Phase(controller.controlled_phase)
    if phase not in unit.phases:
        raise ValueError(f"{label}: controlled_phase {phase.value} is not a regulated phase")
    target, deadband, low, high = regulator_targets(controller)
    builder = TapChangerControlBuilder(network, network.container)
    control = builder.create(mRID=f"{unit.mrid}_ctrl", name=unit.name)
    terminal = controlled_terminal(network, controller.controlled_bus, phase, component, terminals, naming, label)
    builder.add_regulating_control(
        control, Terminal=terminal, mode="voltage", targetValue=target, targetDeadband=deadband,
        monitoredPhase=PHASE[phase], discrete=True, enabled=True,
        lineDropCompensation=controller.use_ldc, reversible=controller.is_reversible,
        lineDropR=line_drop_ohm(controller.ldc_R, controller), lineDropX=line_drop_ohm(controller.ldc_X, controller),
        minLimitVoltage=Qty(low, "V"), maxLimitVoltage=Qty(high, "V"),
    )
    return control.mRID


def controlled_terminal(network, controlled_bus, phase: Phase, component, terminals: list, naming: Naming,
                        label: str) -> str:
    """The Terminal the control monitors: the unit's own on a regulator bus; on any other bus (remote sensing), the
    first Terminal there by mRID that carries the monitored ``phase``, since every such Terminal on a node sees its
    voltage. Only the equipment built before regulators (lines, switches, transformers) can have put a Terminal on a
    remote bus by then."""
    bus_names = [bus.name for bus in component.buses]
    if controlled_bus.name in bus_names:
        return terminals[bus_names.index(controlled_bus.name)].mRID
    node = network.find_by_mRID(bus_mrid(controlled_bus, naming))
    monitored = network.cim.SinglePhaseKind(PHASE[phase])
    remote = sorted(terminal.mRID for terminal in (node.Terminals if node is not None else [])
                    if monitored in get_terminal_phases(terminal))
    if not remote:
        raise ValueError(f"{label}: controlled_bus {controlled_bus.name!r} has no line, switch or transformer "
                         f"Terminal on phase {phase.value} to monitor")
    return remote[0]


def add_tap_changer(network, component, unit: Unit, control: str, info: str, label: str) -> None:
    """A RatioTapChanger ``<unit>_tap`` on the tapped winding's AutoTransformerEnd, on the unit's tap."""
    tapped = unit.controller.tapped_winding or 2
    if tapped not in (1, 2):
        raise ValueError(f"{label}: tapped_winding {tapped}; a regulator has windings 1 and 2")
    winding = component.equipment.windings[tapped - 1]
    tap = unit_tap(component, tapped - 1, unit, label)
    high, low, increment, step = tap_step(tap, winding.total_taps, winding.min_tap_pu, winding.max_tap_pu, label)
    controller = unit.controller
    builder = RatioTapChangerBuilder(network, network.container)
    tap_changer = builder.create(mRID=f"{unit.mrid}_tap", name=unit.name)
    builder.add_connectivity(tap_changer, TransformerEnd=f"{unit.mrid}_end{tapped}")
    builder.add_electrical(tap_changer, highStep=high, lowStep=low, normalStep=0, stepVoltageIncrement=increment)
    builder.add_regulating_control(
        tap_changer, neutralStep=0, neutralU=qty(unit_voltage(winding, unit)), TapChangerControl=control,
        ltcFlag=True, controlEnabled=True, ptRatio=controller.pt_ratio,
        ctRating=None if controller.ct_primary is None else float(controller.ct_primary.to("ampere").magnitude),
        initialDelay=None if controller.delay is None else qty(controller.delay),
    )
    builder.add_ssh(tap_changer, step=step)
    builder.add_asset_datasheet(tap_changer, AssetDatasheet=info)


def unit_tap(component, winding: int, unit: Unit, label: str) -> float:
    """The unit's tap on ``winding``; a gang unit holds one tap, so its phases' taps must agree."""
    phases = regulated_phases(component)
    taps = {regulator_tap(component, winding, phases.index(phase)) for phase in unit.phases}
    if len(taps) > 1:
        raise ValueError(f"{label}: gang taps {sorted(taps)} on winding {winding + 1} differ; a gang holds one tap")
    return taps.pop()


def unit_voltage(winding, unit: Unit):
    """The unit ends' baseU: the coil (line to ground) on a single-phase unit, line to line on a gang unit, as the
    DSS and GridLAB-D imports write a polyphase AutoTransformerEnd."""
    if len(unit.phases) == 1:
        return coil_voltage(winding)
    return coil_voltage(winding) * math.sqrt(3)


def unit_rating(winding, unit: Unit):
    """The unit's through rating: the catalog's per phase × the unit's phases."""
    return winding.rated_power / winding.num_phases * len(unit.phases)


def regulated_phases(component) -> list[Phase]:
    """The regulator's phase conductors, one unit each."""
    return [Phase(p) for p in component.winding_phases[0] if Phase(p) is not Phase.N]


def regulator_tap(component, winding: int, phase_index: int) -> float:
    """The phase's tap on ``winding``: the instance's when off nominal, else the catalog winding's (as G4)."""
    instance = instance_taps(component, winding)
    if instance and any(tap != 1.0 for tap in instance):
        return float(instance[phase_index])
    return float(component.equipment.windings[winding].tap_positions[phase_index])


def tap_changer_info(network, equipment, naming: Naming) -> str:
    """The regulator catalog's TapChangerInfo ``tci_<equipment>``, built the first time a regulator names it (B17)."""
    info_mrid = object_mrid(INFO_PREFIX, equipment, "TapChangerInfo", naming)
    if network.find_by_mRID(info_mrid) is not None:
        return info_mrid
    winding = equipment.windings[0]
    label = f"{type(equipment).__name__} {equipment.name!r}"
    high, low, increment, _ = tap_step(1.0, winding.total_taps, winding.min_tap_pu, winding.max_tap_pu, label)
    builder = TapChangerInfoBuilder(network, network.container)
    info = builder.create(mRID=info_mrid, name=equipment.name)
    builder.add_asset_info(info, ratedApparentPower=qty(winding.rated_power / winding.num_phases),
                           neutralU=qty(coil_voltage(winding)), highStep=high, lowStep=low, neutralStep=0,
                           stepVoltageIncrement=increment)
    return info_mrid


def check_regulator(component, label: str) -> None:
    """Two single-phase-per-unit wye windings with the same phases on both sides: the only regulator the
    VoltageRegulator template holds (a phase-to-phase regulator is not mapped yet)."""
    windings = component.equipment.windings
    if len(windings) != 2 or any(ConnectionType(w.connection_type) is not ConnectionType.STAR for w in windings):
        raise ValueError(f"{label}: a regulator needs two wye windings, got "
                         f"{[str(w.connection_type) for w in windings]}")
    ratings = [(w.rated_voltage.to("V").magnitude, w.rated_power.to("VA").magnitude) for w in windings]
    if ratings[0] != ratings[1]:
        raise ValueError(f"{label}: winding ratings (V, VA) {ratings} differ; a regulator's percent impedance is on "
                         "one base")
    sides = [[Phase(p) for p in phases if Phase(p) is not Phase.N] for phases in component.winding_phases]
    if sides[0] != sides[1]:
        raise ValueError(f"{label}: winding phases {sides} differ by side")


def regulator_targets(controller) -> tuple[float, float, float, float]:
    """(targetValue, targetDeadband, minLimitVoltage, maxLimitVoltage) in V on the primary side: the PT-secondary
    settings × pt_ratio. CIM's targets have no unit, so this converts to V (the I2 exception, as
    capacitor_targets)."""
    ratio = controller.pt_ratio
    return tuple(float(getattr(controller, slot).to("V").magnitude) * ratio
                 for slot in ("v_setpoint", "bandwidth", "min_v_limit", "max_v_limit"))


def line_drop_ohm(setting, controller) -> Qty | None:
    """A line drop compensator setting in volts as ohms: R or X = setting × pt_ratio / ct_primary."""
    if setting is None or not controller.use_ldc:
        return None
    return Qty(float((setting * controller.pt_ratio / controller.ct_primary).to("ohm").magnitude), "ohm")
