"""cim18v17 feeder -> DistOPF case records (spec ``docs/EXPORT_MAPPING.md``, D2).

``DistopfExporter().to_model(network)`` returns a ``GraphModel`` of the schema's records, the shape
``DistopfWriter`` writes. Buses are numbered 1..N depth first from the one source (``Topology.sort()`` on core's
``get_feeder_network``), so every closed branch runs from a lower to a higher id. Equipment a later slice maps
raises, naming that slice, so no case is written with part of the feeder missing.
"""
from __future__ import annotations

from typing import NamedTuple

import cimprofiles.cim18.cim18v17 as cim
from cimtopology.core import SortedRow, Topology

from cimhub_core import GraphModel
from cimhub_core.base import FormatExporter
from cimhub_core.getters import describe
from cimhub_core.getters.feeder_network import get_feeder_network
from cimhub_core.getters.in_service import get_in_service
from cimhub_core.names import resolve_name_source
from cimhub_distopf.distopf_writer import DistopfWriter
from cimhub_distopf.exporter import branches, buses

__all__ = ["DistopfExporter", "ExportContext", "cim_to_distopf"]

#: conducting equipment D2 exports
MAPPED = (cim.EnergySource, *branches.BRANCH_CLASSES)
#: conducting equipment a later slice exports
LATER = {
    cim.PowerTransformer: "D3", cim.AutoTransformer: "D3", cim.EnergyConsumer: "D4",
    cim.PowerElectronicsConnection: "D5", cim.SynchronousMachine: "D5", cim.ShuntCompensator: "D6",
}


class ExportContext(NamedTuple):
    s_base: float  # VA per phase
    v_min: float  # pu
    v_max: float  # pu
    name_source: str
    source: cim.EnergySource
    nodes: dict  # ConnectivityNode mRID -> ConnectivityNode
    bus_ids: dict  # ConnectivityNode mRID -> DistOPF bus id
    rows: list  # SortedRow per exported branch, in sort order (open switches last)
    equipment: dict  # branch mRID -> its CIM object


class DistopfExporter(FormatExporter):
    """Export a cim18v17 FeederModel as DistOPF case records."""

    def to_model(self, network, *, s_base: float = 1e6, v_min: float = 0.95, v_max: float = 1.05,
                 switch_state: str = "actual", name_source: str | None = None) -> GraphModel:
        """The case's records. ``s_base`` is VA per phase; ``switch_state`` ('actual' or 'normal') picks the
        switch state and in-service status; ``name_source`` is core's (``name``, ``mrid``, ``uri``)."""
        context = export_context(network, s_base=s_base, v_min=v_min, v_max=v_max, switch_state=switch_state,
                                 name_source=resolve_name_source(name_source))
        branch_records = branches.export(context)
        return GraphModel.from_objects([*buses.export(context, branch_records), *branch_records])


def cim_to_distopf(network, destination, **options) -> None:
    """Export ``network`` and write the case CSVs into the directory ``destination``."""
    DistopfWriter().write(DistopfExporter().to_model(network, **options), destination)


def export_context(network, *, s_base: float, v_min: float, v_max: float, switch_state: str,
                   name_source: str) -> ExportContext:
    """Check the equipment is all D2's, then number the buses from the one source."""
    check_coverage(network)
    sources = [obj for cim_class, objects in network.graph.items() if issubclass(cim_class, cim.EnergySource)
               for obj in objects.values() if get_in_service(obj, which=switch_state) is not False]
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
    rows = topology.sort()
    return ExportContext(
        s_base=s_base, v_min=v_min, v_max=v_max, name_source=name_source, source=sources[0],
        nodes={node.mRID: node for node in network.graph.get(cim.ConnectivityNode, {}).values()},
        bus_ids=bus_ids(rows, feeder.sources[0].bus, equipment), rows=rows, equipment=equipment,
    )


def check_coverage(network) -> None:
    """Raise on conducting equipment D2 doesn't export."""
    for cim_class, objects in network.graph.items():
        if not objects or not issubclass(cim_class, cim.ConductingEquipment) or issubclass(cim_class, MAPPED):
            continue
        later = [slice_ for kind, slice_ in LATER.items() if issubclass(cim_class, kind)]
        when = f"mapped in {later[0]}, not yet" if later else "not mapped"
        raise ValueError(f"{cim_class.__name__} {sorted(obj.mRID for obj in objects.values())}: {when}")


def bus_ids(rows: list[SortedRow], source_bus: str, equipment: dict) -> dict[str, int]:
    """ConnectivityNode mRID -> id, 1 at the source, then in the order the closed tree reaches each bus. A loop,
    two branches between one pair of buses, an island and an open switch off the tree raise."""
    tree = [row for row in rows if row.role == "tree"]
    # the loop-closing ("link") row of a parallel pair may come before its twin, so collect the tree first
    tree_pairs = {frozenset((row.upstream, *row.downstream)): row.name for row in tree}
    for row in rows:
        if not row.energized:
            raise ValueError(f"{describe(equipment[row.name])}: is in an island no source reaches "
                             f"(rooted at {row.root!r})")
        if row.role != "link":
            continue
        twin = tree_pairs.get(frozenset((row.upstream, *row.downstream)))
        if twin is not None:
            raise ValueError(f"{describe(equipment[row.name])}: is parallel to {describe(equipment[twin])}; "
                             f"DistOPF takes one branch per bus pair")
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
