"""TapChangerControl -> OpenDSS ``RegControl`` (``EXPORT_MAPPING.md#regcontrol``).

The importer's settings inverted: CIM's primary volts and ohms back to the relay's PT-secondary volts
(``cimhub_core.derived.regulator``). ``ctRatio`` is not read: the engine's CT secondary is fixed at 0.2 A, and R/X
go through ``CTprim``. A Terminal other than the tap end's is remote sensing, ``bus=``; ``maxLimitVoltage`` is
``vlimit``. What DSS cannot hold raises: another mode, ``minLimitVoltage`` (``vlimit`` is an upper limit only), and
remote sensing with a line drop, on a delta winding or at another voltage base.
"""

from __future__ import annotations

import math

import cimprofiles.cim18.cim18v17 as cim

from cimhub_core.derived.regulator import line_drop_volts, primary_to_secondary
from cimhub_core.getters import describe
from cimhub_core.getters.base_voltage import get_base_voltage
from cimhub_core.getters.control import TapChangerSettings, get_tap_changer_control
from cimhub_core.getters.terminals import get_terminal_phases
from cimhub_core.getters.transformer import TransformerForm
from cimhub_opendss.exporter import windings
from cimhub_opendss.exporter.buses import bus_ref
from cimhub_opendss.exporter.controls import control_enabled, pt_phase
from cimhub_opendss.exporter.naming import Names
from cimhub_core.export_slots import Slot, with_default
from cimhub_opendss.schema import opendss_schema as schema

CIM_CLASSES = (cim.TapChangerControl,)
NATIVE_CLASS = schema.Regcontrol
NAMESPACE = "RegControl"

_SECONDARY = "/ ptRatio (primary_to_secondary); unset -> not written, the engine's default"
_LINE_DROP = "x CTprim / ptRatio (line_drop_volts); unset -> not written (0)"
SLOTS = {NATIVE_CLASS: with_default(NATIVE_CLASS, {
    "name": Slot("written", "Names, the RegControl namespace"),
    "transformer": Slot("written", "the DSS Transformer of the tap's unit (one unit)"),
    "winding": Slot("written", "the winding whose end holds the RatioTapChanger"),
    "vreg": Slot("written", "targetValue (V) / ptRatio (primary_to_secondary); unset raises"),
    "band": Slot("written", f"targetDeadband (V) {_SECONDARY}"),
    "ptratio": Slot("written", "ptRatio, the tap's and the control's agreed; unset or <= 0 raises"),
    "CTprim": Slot("written", "ctRating (A); unset -> not written, and a line drop then raises"),
    "R": Slot("written", f"lineDropR (ohm) {_LINE_DROP}"), "X": Slot("written", f"lineDropX (ohm) {_LINE_DROP}"),
    "bus": Slot("written", "a monitored Terminal other than the tap end's (remote sensing): its node and the one "
                           "monitoredPhase; with a line drop, on a delta winding or at another voltage base raises"),
    "delay": Slot("written", "initialDelay (s); unset -> not written"),
    "reversible": Slot("written", "TapChangerControl.reversible"),
    "revvreg": Slot("written", f"reverseTargetValue (V) {_SECONDARY}"),
    "revband": Slot("written", f"reverseTargetDeadband (V) {_SECONDARY}"),
    "revR": Slot("written", f"reverseLineDropR (ohm) {_LINE_DROP}"),
    "revX": Slot("written", f"reverseLineDropX (ohm) {_LINE_DROP}"),
    "tapdelay": Slot("written", "subsequentDelay (s); unset -> not written"),
    "tapwinding": Slot("not mapped", "winding is the tapped end, also under remote sensing"),
    "vlimit": Slot("written", f"maxLimitVoltage (V) {_SECONDARY}; minLimitVoltage raises (no lower limit in DSS)"),
    "PTphase": Slot("written", "1-based place of monitoredPhase among the winding's phase conductors; 1 on a "
                               "1-phase winding, whichever of its conductors CIM names; not written with bus= (the "
                               "engine ignores it there)"),
    "revThreshold": Slot("written", "reversingPowerThreshold (kW)"),
    "revDelay": Slot("written", "reversingDelay (s)"),
    "revNeutral": Slot("written", "reverseToNeutral"),
    "enabled": Slot("written", "the control's enabled; the tap's controlEnabled must agree"),
    "like": Slot("not mapped", "the writer never writes like="),
}, Slot("unset", "untranscribed or raising on import; not in CIM"))}


def export(context) -> list[schema.Regcontrol]:
    """One RegControl per TapChangerControl."""
    return [_regcontrol(control, context.names) for control in context.objects(*CIM_CLASSES)]


def _regcontrol(control: cim.TapChangerControl, names: Names) -> schema.Regcontrol:
    if control.mode is not cim.RegulatingControlModeKind.voltage:
        mode = control.mode.value if control.mode is not None else None
        raise ValueError(f"{describe(control)}: mode {mode}; a RegControl regulates voltage")
    tap = _tap(control)
    transformer_name, winding, unit_model = _tap_winding(tap, names)
    settings = get_tap_changer_control(tap, unit="V", time_unit="s", power_unit="kW")
    regulating = settings.control
    if settings.min_limit_u is not None:
        raise ValueError(f"{describe(control)}: minLimitVoltage is not mapped: a RegControl's vlimit is an upper limit "
                         f"only")
    pt_ratio = regulating.pt_ratio
    if pt_ratio is None:
        raise ValueError(f"{describe(control)}: ptRatio is unset; vreg is on the PT secondary")
    if pt_ratio <= 0:
        raise ValueError(f"{describe(control)}: ptRatio {pt_ratio}; vreg is on the PT secondary, through a positive "
                         f"ratio")
    if regulating.target is None:
        raise ValueError(f"{describe(control)}: targetValue is unset; a RegControl needs vreg")
    line_drop = _line_drop(control, settings, pt_ratio)
    remote = regulating.terminal is not winding.end.Terminal
    return NATIVE_CLASS(
        name=names.name(control, NAMESPACE),
        transformer=transformer_name,
        winding=winding.number,
        vreg=primary_to_secondary(regulating.target, pt_ratio),
        band=_secondary(regulating.deadband, pt_ratio),
        ptratio=pt_ratio,
        CTprim=settings.ct_rating,
        **line_drop,
        bus=_sensed_bus(control, regulating, unit_model, winding, line_drop, names) if remote else None,
        delay=settings.initial_delay,
        tapdelay=settings.subsequent_delay,
        reversible=settings.reversible,
        revvreg=_secondary(regulating.reverse_target, pt_ratio),
        revband=_secondary(regulating.reverse_deadband, pt_ratio),
        vlimit=_secondary(settings.max_limit_u, pt_ratio),
        PTphase=None if remote else _pt_phase(control, regulating.monitored_phases, winding, unit_model.polyphase),
        revThreshold=settings.reversing_power_threshold,
        revDelay=settings.reversing_delay,
        revNeutral=settings.reverse_to_neutral,
        enabled=control_enabled(control, regulating.enabled, settings.control_enabled),
    )


def _tap(control: cim.TapChangerControl) -> cim.RatioTapChanger:
    taps = control.TapChanger
    if len(taps) != 1 or not isinstance(taps[0], cim.RatioTapChanger):
        raise ValueError(f"{describe(control)}: controls {len(taps)} tap changers; one RatioTapChanger is mapped")
    return taps[0]


def _pt_phase(control, monitored, winding, polyphase: bool) -> int | None:
    """``PTphase``: the monitored phase's place on a polyphase winding. A 1-phase DSS winding has one phase, 1, even
    across two conductors: IEEE37's coil C -> B comes back B -> C (its PhaseCode BC), monitoring C."""
    place = pt_phase(control, monitored, [phase for phase in winding.phases if phase is not windings.N])
    return place if polyphase or place is None else 1


def _tap_winding(tap: cim.RatioTapChanger, names: Names):
    """``(DSS Transformer name, winding, unit model)`` of the tap's end."""
    end = tap.TransformerEnd
    if isinstance(end, cim.PowerTransformerEnd):
        transformer = end.PowerTransformer
    elif isinstance(end, cim.AutoTransformerEnd):
        transformer = end.AutoTransformer
    else:
        shown = describe(end) if end is not None else None
        raise ValueError(f"{describe(tap)}: its end {shown} is not a PowerTransformerEnd or an AutoTransformerEnd")
    if transformer is None:
        raise ValueError(f"{describe(tap)}: its end {describe(end)} is on no transformer")
    units = windings.units(transformer)
    if len(units) != 1:
        raise ValueError(f"{describe(tap)}: a tap changer on a several-tank transformer is not mapped (T4)")
    [unit] = units
    unit_model = windings.read_unit(unit)
    [winding] = [winding for winding, found in windings.tap_windings(unit_model) if found is tap]
    return windings.unit_name(transformer, unit, names), winding, unit_model


def _sensed_bus(control, regulating, unit_model, winding, line_drop: dict, names: Names) -> str:
    """``bus=``, ``<node>.<phase>``, for a monitored Terminal other than the tap end's. The engine samples that one
    node through ptratio (its RemotePTRatio default) and skips line drop compensation there, so a line drop, another
    voltage base and the phase-to-phase reading of a delta winding raise."""
    terminal = regulating.terminal
    sensed = f"{describe(control)}: senses at {describe(terminal)}"
    if windings.connection(unit_model.unit, winding, unit_model.model.form is TransformerForm.AUTO) == "delta":
        raise ValueError(f"{sensed} from a delta winding; the engine's remote reading is phase to phase")
    set_drops = [name for name, value in line_drop.items() if value not in (None, 0.0)]
    if set_drops:
        raise ValueError(f"{sensed} with a line drop {set_drops}; the engine ignores it on a regulated bus")
    sensed_kv = get_base_voltage(terminal.ConnectivityNode, "kV", form="LL")
    tap_kv = get_base_voltage(winding.end.Terminal.ConnectivityNode, "kV", form="LL")
    if not math.isclose(sensed_kv, tap_kv):
        raise ValueError(f"{sensed} on a {sensed_kv} kV base, its tap's end on {tap_kv} kV; RemotePTRatio is not "
                         f"mapped (CIM holds one ptRatio)")
    if regulating.monitored_phases is None:
        raise ValueError(f"{describe(control)}: monitoredPhase is unset; a RegControl bus= samples one node")
    conductors = [phase for phase in get_terminal_phases(terminal) if phase is not windings.N]
    pt_phase(control, regulating.monitored_phases, conductors)
    return bus_ref(terminal.ConnectivityNode, regulating.monitored_phases, names)


def _secondary(volts: float | None, pt_ratio: float) -> float | None:
    return None if volts is None else primary_to_secondary(volts, pt_ratio)


def _line_drop(control, settings: TapChangerSettings, pt_ratio: float) -> dict:
    """R, X, revR, revX in volts at rated CT current; they need ctRating, and an off compensator has none."""
    ohms = dict(R=settings.line_drop.r, X=settings.line_drop.x, revR=settings.reverse_line_drop.r,
                revX=settings.reverse_line_drop.x)
    set_values = [name for name, value in ohms.items() if value not in (None, 0.0)]
    if not set_values:
        return {}
    if settings.line_drop_compensation is False:
        raise ValueError(f"{describe(control)}: lineDropCompensation is false with {set_values} set")
    if settings.ct_rating is None:
        raise ValueError(f"{describe(control)}: a line drop {set_values} needs the tap's ctRating")
    return {name: None if value is None else line_drop_volts(value, pt_ratio, settings.ct_rating)
            for name, value in ohms.items()}
