"""cim18v17 feeder -> DistOPF case records (spec ``docs/EXPORT_MAPPING.md``, D2 to D9).

``DistopfExporter().to_model(network)`` returns a ``GraphModel`` of the schema's records, the shape
``DistopfWriter`` writes. Buses are numbered 1..N depth first from the one source (``Topology.sort()`` on core's
``get_feeder_network``), so every closed branch runs from a lower to a higher id. Closed branches between one pair
of buses are one row (D3-4). Equipment no slice maps raises, so no case is written with part of the feeder
missing. ``time_points`` (the TimePoint tables of the network's schedules) adds schedules.csv (D7).
"""
from __future__ import annotations

from typing import NamedTuple

import cimprofiles.cim18.cim18v17 as cim
from cimtopology.core import SortedRow, Topology

from cimhub_core import GraphModel
from cimhub_core.base import FormatExporter
from cimhub_core.getters import describe
from cimhub_core.getters.der import get_inverter_unit
from cimhub_core.getters.feeder_network import get_feeder_network
from cimhub_core.getters.in_service import get_in_service
from cimhub_core.names import resolve_name_source
from cimhub_distopf.distopf_writer import DistopfWriter
from cimhub_distopf.exporter import (batteries, branches, buses, capacitors, generators, regulators, schedules,
                                    split_phase)

__all__ = ["DistopfExporter", "ExportContext", "cim_to_distopf"]

#: DER classes, each a gen_data or a bat_data row (DO-5)
DER_CLASSES = (cim.PowerElectronicsConnection, cim.SynchronousMachine)
#: conducting equipment D2 to D9 export
MAPPED = (cim.EnergySource, cim.EnergyConsumer, cim.LinearShuntCompensator, *DER_CLASSES, *branches.BRANCH_CLASSES)


class ExportContext(NamedTuple):
    s_base: float  # VA per phase
    v_min: float  # pu
    v_max: float  # pu
    name_source: str
    switch_state: str  # 'actual' or 'normal': switch states, in-service status and tap positions
    source: cim.EnergySource
    nodes: dict  # ConnectivityNode mRID -> ConnectivityNode
    bus_ids: dict  # ConnectivityNode mRID -> DistOPF bus id
    groups: list  # per branch_data row, its SortedRows (the tree row first), in sort order (open switches last)
    equipment: dict  # branch mRID -> its CIM object
    consumers: list  # the in-service EnergyConsumers, by mRID
    generators: list  # the in-service PV inverters and SynchronousMachines, by mRID
    batteries: list  # the in-service battery inverters, by mRID
    capacitors: list  # the in-service LinearShuntCompensators, by mRID
    group_points: dict | None  # schedule uri -> its RegularTimePoint rows; None without time_points (D7)
    device_schedules: dict  # generator mRID -> its DeviceSchedule with points (W, VAr, generation sign)


class DistopfExporter(FormatExporter):
    """Export a cim18v17 FeederModel as DistOPF case records. ``time_points``: the TimePoint tables of the network's
    schedules (``cimhub_core.time_points.read_time_points``, or the dict an importer fills); without them no
    schedules.csv is written (D7)."""

    def __init__(self, time_points: dict | None = None):
        self.time_points = time_points

    def to_model(self, network, *, s_base: float = 1e6, v_min: float = 0.95, v_max: float = 1.05,
                 switch_state: str = "actual", name_source: str | None = None) -> GraphModel:
        """The case's records. ``s_base`` is VA per phase; ``switch_state`` ('actual' or 'normal') picks the
        switch state, in-service status and tap position; ``name_source`` is core's (``name``, ``mrid``, ``uri``)."""
        context = export_context(network, s_base=s_base, v_min=v_min, v_max=v_max, switch_state=switch_state,
                                 name_source=resolve_name_source(name_source), time_points=self.time_points)
        branch_records = branches.export(context)
        primary_phases = split_phase.set_primary_phases(branch_records)
        phases = buses.bus_phases(context, branch_records)
        generator_records, generator_curves = generators.export(context, phases, primary_phases)
        capacitor_records = capacitors.export(context, phases)
        bus_records = buses.export(context, phases, primary_phases, {record.id for record in generator_records},
                                   {record.id for record in capacitor_records})
        return GraphModel.from_objects([*bus_records, *branch_records, *regulators.export(context, branch_records),
                                        *generator_records, *batteries.export(context, phases), *capacitor_records,
                                        *schedules.export(context, [*schedules.load_curves(context),
                                                                    *generator_curves])])


def cim_to_distopf(network, destination, *, time_points: dict | None = None, **options) -> None:
    """Export ``network`` and write the case CSVs into the directory ``destination``; ``time_points`` as
    ``DistopfExporter``."""
    DistopfWriter().write(DistopfExporter(time_points).to_model(network, **options), destination)


def export_context(network, *, s_base: float, v_min: float, v_max: float, switch_state: str, name_source: str,
                   time_points: dict | None) -> ExportContext:
    """Check the equipment is all D2's to D9's, then number the buses from the one source."""
    check_coverage(network)
    sources = in_service(network, cim.EnergySource, switch_state)
    if len(sources) != 1:
        raise ValueError(f"a DistOPF case has one swing bus; the network has {len(sources)} in-service "
                         f"EnergySources {sorted(source.mRID for source in sources)}")
    feeder = get_feeder_network(network, which=switch_state)
    topology = Topology(feeder)
    isolated = topology.gaps().isolated_nodes
    if isolated:
        raise ValueError(f"ConnectivityNodes no equipment reaches: {sorted(isolated)}")
    equipment = {obj.mRID: obj for cim_class, objects in network.graph.items()
                 if issubclass(cim_class, branches.BRANCH_CLASSES) for obj in objects.values()}
    ders = in_service(network, DER_CLASSES, switch_state)
    generators = [der for der in ders if der_table(der) == "gen_data"]
    rows = topology.sort()
    return ExportContext(
        s_base=s_base, v_min=v_min, v_max=v_max, name_source=name_source, switch_state=switch_state,
        source=sources[0], nodes={node.mRID: node for node in network.graph.get(cim.ConnectivityNode, {}).values()},
        bus_ids=bus_ids(rows, feeder.sources[0].bus, equipment), groups=branch_groups(rows), equipment=equipment,
        consumers=in_service(network, cim.EnergyConsumer, switch_state),
        generators=generators, batteries=[der for der in ders if der_table(der) == "bat_data"],
        capacitors=in_service(network, cim.LinearShuntCompensator, switch_state),
        group_points=None if time_points is None else points(time_points, "RegularTimePoint"),
        device_schedules=schedules.device_schedules(generators, points(time_points, "EnergyConnectionTimePoint")),
    )


def points(time_points: dict | None, class_name: str) -> dict:
    """Each schedule's rows of the ``class_name`` table by uri, or {} with no time_points (or no such table)."""
    table = (time_points or {}).get(class_name)
    if table is None:
        return {}
    from cimhub_core.time_points import rows_by_schedule  # needs pyarrow, which a caller with tables has

    return rows_by_schedule(table)


def in_service(network, cim_classes, switch_state: str) -> list:
    """The in-service objects of ``cim_classes`` (and their subclasses), by mRID."""
    found = [obj for cim_class, objects in network.graph.items() if issubclass(cim_class, cim_classes)
             for obj in objects.values() if get_in_service(obj, which=switch_state) is not False]
    return sorted(found, key=lambda obj: obj.mRID)


def der_table(equipment) -> str:
    """The table a DER goes to (DO-5): a SynchronousMachine or a PV inverter is gen_data, a battery inverter bat_data.
    An inverter with no unit, several units or another kind of unit raises."""
    if isinstance(equipment, cim.SynchronousMachine):
        return "gen_data"
    unit = get_inverter_unit(equipment)
    if isinstance(unit, cim.PhotoVoltaicUnit):
        return "gen_data"
    if isinstance(unit, cim.BatteryUnit):
        return "bat_data"
    raise ValueError(f"{describe(equipment)}: its unit is a {type(unit).__name__}; DistOPF has PV, machine and "
                     f"battery tables only")


def check_coverage(network) -> None:
    """Raise on conducting equipment D2 to D9 don't export."""
    for cim_class, objects in network.graph.items():
        if not objects or not issubclass(cim_class, cim.ConductingEquipment) or issubclass(cim_class, MAPPED):
            continue
        raise ValueError(f"{cim_class.__name__} {sorted(obj.mRID for obj in objects.values())}: not mapped")


def bus_ids(rows: list[SortedRow], source_bus: str, equipment: dict) -> dict[str, int]:
    """ConnectivityNode mRID -> id, 1 at the source, then in the order the closed tree reaches each bus. A loop, an
    island and an open switch off the tree raise. A second branch between one pair of buses is not a loop:
    ``branch_groups`` makes the pair one row, or ``branches.branch_record`` raises."""
    tree = [row for row in rows if row.role == "tree"]
    # the loop-closing ("link") row of a parallel pair may come before its twin, so collect the tree first
    tree_pairs = {frozenset((row.upstream, *row.downstream)) for row in tree}
    for row in rows:
        if not row.energized:
            raise ValueError(f"{describe(equipment[row.name])}: is in an island no source reaches "
                             f"(rooted at {row.root!r})")
        if row.role != "link":
            continue
        if frozenset((row.upstream, *row.downstream)) in tree_pairs:
            continue
        raise ValueError(f"{describe(equipment[row.name])}: closes a loop; DistOPF's network is radial")
    ids = {source_bus: 1}
    for row in tree:
        for bus in row.downstream:
            ids[bus] = len(ids) + 1
    for row in rows:
        if row.role == "open" and not {row.upstream, *row.downstream} <= ids.keys():
            raise ValueError(f"{describe(equipment[row.name])}: an open switch to a bus the closed tree "
                             f"doesn't reach")
    return ids


def branch_groups(rows: list[SortedRow]) -> list[list[SortedRow]]:
    """One group per branch_data row, at its first row's place: the closed rows between one pair of buses (the tree
    row first), and each open row alone."""
    groups, by_pair = [], {}
    for row in rows:
        if row.role == "open":
            groups.append([row])
            continue
        pair = frozenset((row.upstream, *row.downstream))
        if pair not in by_pair:
            by_pair[pair] = []
            groups.append(by_pair[pair])
        by_pair[pair].append(row)
    return [sorted(group, key=lambda row: row.role != "tree") for group in groups]
