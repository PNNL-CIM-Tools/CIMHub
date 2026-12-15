"""schedules.csv columns (EXPORT_MAPPING.md D7): the load groups' curves and each gen_data row's multiplier.

A ConformLoadGroup's one time series is the column its loads' ``load_shape`` names (D4-4): value1, or ``.p`` and
``.q`` when value2 differs. A gen_data row's column is made in ``generators.py`` (D7-1). Every column covers the
same steps (``check_timing``), and DistOPF reads some names with another meaning (``RESERVED``). Schedules with no
points, and batteries' schedules (D7-3), are not exported: one WARNING names them.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import NamedTuple

import cimprofiles.cim18.cim18v17 as cim
from cimtables.graph_write import get_qty

from cimhub_core.getters import describe
from cimhub_core.getters.device_schedule import DeviceSchedule, get_device_schedule
from cimhub_core.getters.load_schedule import get_group_schedule, get_schedule_points
from cimhub_core.names import export_name
from cimhub_distopf.schema import distopf_schema as schema

_log = logging.getLogger(__name__)

#: column names DistOPF reads with another meaning: the step, the shape of a blank load_shape, of a blank gen_shape,
#: the price and the swing voltages
RESERVED = ("time", "default", "PV", "price", "v_a", "v_b", "v_c")
#: the units a conform schedule's values may carry: multipliers
MULTIPLIER_UNITS = (None, cim.UnitSymbol.none)


class Timing(NamedTuple):
    start: datetime
    step: float  # seconds
    points: int


class Curve(NamedTuple):
    owner: str  # describe() of its schedule
    timing: Timing
    columns: dict[str, list[float]]  # column name -> one value per step


def device_schedules(equipment_list: list, rows_by_schedule: dict) -> dict[str, DeviceSchedule]:
    """mRID -> the equipment's schedule with points (W and VAr, the generation sign); uneven points raise."""
    found = {}
    for equipment in equipment_list:
        schedule = get_device_schedule(equipment, rows_by_schedule, "W", "VAr", sign="generation")
        if schedule is None:
            continue
        if schedule.step is None or schedule.step <= 0:
            raise ValueError(f"{describe(schedule.schedule)}: {len(schedule.times)} points not evenly spaced; "
                             f"schedules.csv has one step")
        found[equipment.mRID] = schedule
    return found


def device_timing(schedule: DeviceSchedule) -> Timing:
    return Timing(schedule.times[0], schedule.step, len(schedule.times))


def conform_groups(context) -> list[cim.ConformLoadGroup]:
    """The groups of the in-service ConformLoads, by mRID."""
    groups = {consumer.LoadGroup.mRID: consumer.LoadGroup for consumer in context.consumers
              if isinstance(consumer, cim.ConformLoad) and consumer.LoadGroup is not None}
    return [groups[mrid] for mrid in sorted(groups)]


def load_curves(context) -> list[Curve]:
    """The curve of each group the in-service ConformLoads name, by group export name; none without time points."""
    if context.group_points is None:
        return []
    curves = []
    for group in conform_groups(context):
        found = get_group_schedule(group)
        if found.days:
            raise ValueError(f"{describe(group)}: its schedules are days by Season or DayType; schedules.csv holds "
                             f"one time series")
        if found.schedule is None:
            continue
        points = get_schedule_points(found.schedule, context.group_points)
        if points is not None:
            curves.append(group_curve(found.schedule, points, export_name(group, context.name_source)))
    return sorted(curves, key=lambda curve: next(iter(curve.columns)))


def group_curve(schedule: cim.ConformLoadSchedule, points, name: str) -> Curve:
    """One column of value1 (p and q follow it), or ``.p`` and ``.q`` when value2 differs."""
    for unit in (schedule.value1Unit, schedule.value2Unit if points.value2 is not None else None):
        if unit not in MULTIPLIER_UNITS:
            raise ValueError(f"{describe(schedule)}: values in {unit.value}; load_shape names a multiplier")
    step = get_qty(schedule, "timeStep", "s")
    if step is None or step <= 0:
        raise ValueError(f"{describe(schedule)}: timeStep {step} s; schedules.csv needs a positive step")
    timing = Timing(datetime.fromisoformat(schedule.startTime), step, len(points.value1))
    if points.value2 is None or points.value2 == points.value1:
        return Curve(describe(schedule), timing, {name: points.value1})
    return Curve(describe(schedule), timing, {f"{name}.p": points.value1, f"{name}.q": points.value2})


def check_timing(curves: list[Curve]) -> None:
    """Every curve starts at one time, with one step and one number of points: schedules.csv has one time column."""
    if len({curve.timing for curve in curves}) > 1:
        found = {curve.owner: f"{curve.timing.start.isoformat()}, {curve.timing.step} s, {curve.timing.points}"
                 for curve in curves}
        raise ValueError(f"schedules cover different steps (start, step, points): {found}; schedules.csv has one "
                         f"time column, and the exporter doesn't resample")


def export(context, curves: list[Curve]) -> list[schema.ScheduleColumn]:
    """The columns of ``curves``, checked for one timing and for names DistOPF reads otherwise; logs the WARNING."""
    check_timing(curves)
    columns = [(name, values) for curve in curves for name, values in curve.columns.items()]
    names = [name for name, _ in columns]
    clashes = sorted({name for name in names if name in RESERVED or names.count(name) > 1})
    if clashes:
        raise ValueError(f"schedule columns {clashes}: DistOPF reads {list(RESERVED)} with another meaning, and a "
                         f"name is one column")
    warn_dropped(context)
    return [schema.ScheduleColumn(name=name, values=values) for name, values in columns]


def warn_dropped(context) -> None:
    """One WARNING naming the group and device schedules not exported: no points, or a battery's (D7-3)."""
    dropped = []
    for group in conform_groups(context):
        found = get_group_schedule(group)
        if context.group_points is None:
            if found.schedule is not None or found.days:
                dropped.append(describe(group))
        elif found.schedule is not None and get_schedule_points(found.schedule, context.group_points) is None:
            dropped.append(describe(group))
    for equipment in [*context.generators, *context.batteries]:
        if equipment.EnergyConnectionSchedule and (equipment in context.batteries
                                                   or equipment.mRID not in context.device_schedules):
            dropped.append(describe(equipment))
    if dropped:
        _log.warning("DistOPF: the schedules of %d load groups and devices are not exported (no points, or a "
                     "battery's): %s", len(dropped), sorted(dropped))
