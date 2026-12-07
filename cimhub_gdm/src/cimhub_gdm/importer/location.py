"""DistributionBus ``coordinate`` (GDM ``Location``) → equipment Locations (shape ``location``, GDM_MAPPING.md §22).

A ConnectivityNode is not a PowerSystemResource, so a bus cannot hold a Location. Each piece of equipment is drawn
from its Terminals' buses, as the DSS spoke's ``buscoords`` draws it: a line is a ``LINESTRING`` through its
Terminal buses in ``sequenceNumber`` order; any other equipment is one ``POINT`` at their centroid (the bus itself
for one Terminal). cimtables makes the Location (``<mRID>_loc``) and its PositionPoints from the ``wkt`` column, so
this runs after every family is built. Equipment with a Terminal bus that has no coordinate gets no Location.

x and y are copied verbatim, in the order GDM holds them, and ``crs`` is the CoordinateSystem's ``crsUrn`` (unset
when GDM leaves it None). GDM fixes no axis order: SMART-DS data holds longitude in x, other data latitude. A caller
that knows its data's order and CRS sets them on the GDM ``Location`` objects before the import (GDM_MAPPING.md §22).
"""

from __future__ import annotations

import cimtables
from cimhub_core.cimtbl import CIM_PROFILE, Field, cell
from cimtables.document import Column, Document, ObjectStatement, Row, Table, format_document
from gdm.systems.distribution.components import DistributionBus

from cimhub_gdm.importer.shared import Naming, bus_mrid, components

CRS_MRID = "crs_gdm"

FIELDS_Location = {
    "uuid": Field("untranscribed", note="inline: the Location is its equipment's, <mRID>_loc"),
    "name": Field("untranscribed", note="inline: the Location is named by its equipment"),
    "x": Field("derived", note="xPosition, verbatim: a line's LINESTRING vertex at each Terminal bus; other "
                               "equipment's POINT at its Terminal buses' centroid"),
    "y": Field("derived", note="yPosition, as x"),
    "crs": Field("copied", (("CoordinateSystem", "crsUrn", None),),
                 note="verbatim; None leaves crsUrn unset; buses with two different crs raise"),
}


def add_locations(network, system, naming: Naming) -> None:
    """Locate every piece of equipment whose Terminal buses all have a coordinate; nothing when no bus has one."""
    points = bus_points(system, naming)
    if not points:
        return
    rows = []
    for equipment, nodes in terminal_buses(network):
        if all(node in points for node in nodes):
            rows.append(Row([equipment.mRID, wkt_geometry(equipment, [points[node] for node in nodes], network.cim)]))
    crs = coordinate_system(system)
    statements = [
        ObjectStatement("CoordinateSystem", [(Column("mRID"), CRS_MRID), (Column("name"), "GDM bus coordinates"),
                                             (Column("crsUrn"), crs)]),
        Table("PowerSystemResource", [Column("mRID"), Column("wkt")], rows, update=True),
    ]
    document = Document(name="locations", statements=statements, profile=CIM_PROFILE)
    cimtables.load_text(format_document(document), network, source_file="gdm locations")


def bus_points(system, naming: Naming) -> dict[str, tuple[float, float]]:
    """ConnectivityNode mRID → (x, y) of each bus with a coordinate."""
    return {bus_mrid(bus, naming): (bus.coordinate.x, bus.coordinate.y)
            for bus in components(system, DistributionBus) if bus.coordinate is not None}


def coordinate_system(system) -> str | None:
    """The one ``crs`` the bus coordinates share; two raise, since a model has one CoordinateSystem."""
    systems = {bus.coordinate.crs for bus in components(system, DistributionBus) if bus.coordinate is not None}
    if len(systems) > 1:
        raise ValueError(f"bus coordinates in {sorted(map(str, systems))}: one crs per model is mapped")
    return systems.pop()


def terminal_buses(network) -> list[tuple[object, list[str]]]:
    """Each piece of equipment with its Terminals' ConnectivityNode mRIDs in ``sequenceNumber`` order, sorted by
    mRID so that the rows do not depend on build order."""
    by_equipment: dict[str, tuple[object, dict[int, str]]] = {}
    for terminal in network.graph.get(network.cim.Terminal, {}).values():
        if terminal.ConnectivityNode is None:
            continue
        equipment = terminal.ConductingEquipment
        _, nodes = by_equipment.setdefault(equipment.mRID, (equipment, {}))
        nodes[int(terminal.sequenceNumber)] = terminal.ConnectivityNode.mRID
    return [(equipment, [nodes[number] for number in sorted(nodes)])
            for _, (equipment, nodes) in sorted(by_equipment.items())]


def wkt_geometry(equipment, points: list[tuple[float, float]], cim) -> str:
    """A line's LINESTRING through its Terminal buses; anything else one POINT at their centroid."""
    if isinstance(equipment, cim.ACLineSegment):
        return "LINESTRING (" + ", ".join(f"{cell(x)} {cell(y)}" for x, y in points) + ")"
    x = sum(x for x, _ in points) / len(points)
    y = sum(y for _, y in points) / len(points)
    return f"POINT ({cell(x)} {cell(y)})"
