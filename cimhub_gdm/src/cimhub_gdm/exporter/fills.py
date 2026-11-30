"""Required GDM fields CIM cannot hold, and the neutral value written for each (EXPORT_PLAN.md decision X4, §3.1).

A fill is written only where GDM requires the field and CIM has no home for it. Never in place of a getter's
``None`` for a value CIM can hold: that raises, or follows the slot's written rule. The one exception is
``UNRATED_AMPACITY`` (user, 2026-11-29). Every use is counted through ``ExportContext.fill``, and ``warn`` logs one
WARNING per export naming each filled field and its count.
"""

from __future__ import annotations

import logging
from collections import Counter

import numpy as np
from gdm.quantities import CapacitancePULength, ReactancePULength, ResistancePULength
from gdm.systems.distribution.common import TimeCurrentCurve
from gdm.systems.distribution.controllers import DistributionRecloserController
from infrasys.quantities import Distance, Time

log = logging.getLogger(__name__)

#: The ampacity (A) of a line, conductor or switch CIM gives no rating: OpenDSS's own normamps default. CIM can hold a
#: rating, but DSS-origin CIM rarely does (decks seldom set normamps) and GDM requires one (user, 2026-11-29). A fuse's
#: rating is the fuse's own, so an unrated fuse still raises.
UNRATED_AMPACITY = 400.0

#: A switch, fuse or recloser has no length in CIM. GDM enforces length > 0; with zero matrices it scales nothing.
SWITCH_LENGTH = Distance(1, "meter")

#: A reactor has no length in CIM: its r and x are lumped, and ditto writes no length for one. GDM requires it.
REACTOR_LENGTH = Distance(1, "meter")

#: A switch controller's operating delay and lock have no CIM home: no delay, not locked.
SWITCH_CONTROLLER_DELAY = Time(0, "second")
SWITCH_CONTROLLER_LOCKED = False

#: A fuse's clearing delay beyond its curve has no CIM home (no FuseCharacteristicCurve in cim18v17).
FUSE_DELAY = Time(0, "second")

#: ZIP fractions (p: Z, I, P; q: Z, I, P) of a load CIM gives as voltage exponents. GDM requires the fractions, and
#: an exponent load ignores them (ditto writes Model=4); constant power is what the importer's own atoms write.
ZIP_UNDER_EXPONENTS = (0.0, 0.0, 1.0, 0.0, 0.0, 1.0)

#: A regulator's impedance in percent on its rating, r both windings' together, when CIM holds none: the importer has
#: no home for it (no AutoTransformer configuration in cim18v17). A zero impedance is singular, so OpenDSS (through
#: ditto) aborts; this is the near-ideal step regulator of the IEEE test feeders (IEEE13: XHL=0.01, %LoadLoss=0.01).
REGULATOR_RESISTANCE = 0.01
REGULATOR_REACTANCE = 0.01

#: A PV panel's impedance (percent on its rating) has no CIM home (no PowerElectronicsConnection impedance).
SOLAR_RESISTANCE = 0.0
SOLAR_REACTANCE = 0.0

#: An inverter's cut-in and cut-out (percent of its rating) and efficiency have no InverterInfo slot: it runs at any
#: output and loses nothing, so the CIM p is the AC output as stored. Ramp limits are required but take None (none).
INVERTER_CUTIN_PERCENT = 0.0
INVERTER_CUTOUT_PERCENT = 0.0
INVERTER_EFFICIENCY = 100.0
INVERTER_RAMP_LIMIT = None

#: A battery's idling efficiency has no CIM home (BatteryUnit idlingP is a power): no idling loss.
BATTERY_IDLING_EFFICIENCY = 100.0

#: The curves of GDM's example recloser controller.
RECLOSER_CURVES = ("ground_delayed", "ground_fast", "phase_delayed", "phase_fast")

#: Fields whose fill is placeholder protection, named in the WARNING (decision X5).
PROTECTION_FIELDS = ("MatrixImpedanceFuseEquipment.tcc_curve", "MatrixImpedanceRecloser.controller")


def switch_matrices(size: int) -> dict:
    """``r_matrix`` and ``x_matrix`` of 1 ohm/km on the diagonal, ``c_matrix`` zero, ``size`` × ``size``.

    A CIM switch is ideal, but a zero matrix is singular: OpenDSS (through ditto) cannot invert it. This is OpenDSS's
    own switch impedance (``Switch=yes``: r1 = x1 = 1 per unit length, no mutual), 1 milliohm across the 1 m fill.
    """
    diagonal = np.eye(size)
    return {"r_matrix": ResistancePULength(diagonal, "ohm / kilometer"),
            "x_matrix": ReactancePULength(diagonal, "ohm / kilometer"),
            "c_matrix": CapacitancePULength(np.zeros((size, size)), "farad / kilometer")}


def fuse_curve(identity: dict) -> TimeCurrentCurve:
    """GDM's own example curve, with ``identity`` (name and uuid): the numbers are GDM's, not scaled to the fuse's
    rating (X5)."""
    return TimeCurrentCurve.example().model_copy(update=identity)


def recloser_controller(names, recloser, *, suffix: str) -> DistributionRecloserController:
    """GDM's own example controller and its equipment, both named ``<recloser><suffix>`` (not the example's vendor
    model), each with its curves a part of the recloser (``Names.part``) (X5)."""
    example = DistributionRecloserController.example()
    curves = {field: getattr(example, field).model_copy(
                  update={"uuid": names.part(recloser, TimeCurrentCurve, suffix=f"{suffix}_{field}")["uuid"]})
              for field in RECLOSER_CURVES}
    equipment = example.equipment.model_copy(update=names.part(recloser, type(example.equipment), suffix=suffix))
    return example.model_copy(update={**names.part(recloser, DistributionRecloserController, suffix=suffix),
                                      "equipment": equipment, **curves})


def warn(filled: Counter) -> None:
    """One WARNING naming every filled field and how often it was filled."""
    if not filled:
        return
    fields = [f"{field} x{count}" for field, count in sorted(filled.items())]
    protection = [field for field in PROTECTION_FIELDS if field in filled]
    note = (f"; {', '.join(protection)} are placeholder protection (GDM's example values, not scaled to the "
            "device's rating)") if protection else ""
    log.warning("GDM export filled %d required fields CIM cannot hold with neutral values (EXPORT_PLAN.md §3.1)%s:"
                "\n  %s", sum(filled.values()), note, "\n  ".join(fields))
