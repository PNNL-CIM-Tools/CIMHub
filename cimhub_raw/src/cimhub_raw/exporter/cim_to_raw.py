"""cim18v17 network -> RAW v34 records (``RAW_REWRITE_PLAN.md`` §9, spec ``docs/EXPORT_MAPPING.md``).

Each module of ``EXPORT_ORDER`` exports its CIM classes through the core getters, over the whole network (IDs are
allocated per bus and a bus's AREA is a trace). The result has the shape ``Raw34Reader.read_all()`` returns, so
``Raw34Writer`` writes a case the reader and the importer read back.
"""

from __future__ import annotations

import logging
from typing import NamedTuple

import cimprofiles.cim18.cim18v17 as cim

from cimhub_core import GraphModel
from cimhub_core.base import FormatExporter
from cimhub_raw.exporter import (area_interchange, branch, bus, case_identification, facts_device, fixed_shunt,
                                 generator, impedance_correction, load, multi_section_line, switch, switched_shunt,
                                 transformer, zone)
from cimhub_raw.exporter.area_trace import trace_areas
from cimhub_raw.exporter.identity import bus_numbers, folded_stubs, keyed_numbers
from cimhub_raw.exporter.ratings import check_rating_sets, ratings_in_current
from cimhub_raw.raw34_writer import Raw34Writer
from cimhub_raw.schema.raw_v34 import composite_id

#: Modules in export order. Each has ``NATIVE_CLASS``, ``CIM_CLASSES`` (the conducting equipment it exports, if
#: any), ``SLOTS`` (``{native class: {slot: Slot}}``) and ``export(context) -> list[record]``.
EXPORT_ORDER = (case_identification, zone, area_interchange, bus, branch, switch, multi_section_line, load,
                fixed_shunt, switched_shunt, generator, transformer, impedance_correction, facts_device)

__all__ = ["EXPORT_ORDER", "ExportContext", "RawExporter", "cim_to_raw", "export_context", "export_tables"]

_log = logging.getLogger(__name__)


class ExportContext(NamedTuple):
    network: object
    bus_numbers: dict  # TopologicalNode -> I (internal nodes and folded stubs left out)
    stub_hosts: dict  # a dead bay's TopologicalNode -> the bus it is folded into (E0-1)
    zone_numbers: dict  # SubGeographicalRegion -> zone I
    area_numbers: dict  # ControlArea -> area I
    bus_areas: dict  # TopologicalNode -> ControlArea or None (the R5 trace)
    branch_ratings_in_current: bool  # NXFRAT: the branch and switch ratings are CurrentLimits
    transformer_ratings_in_current: bool  # XFRRAT: the transformer ratings are CurrentLimits
    rating_sets: dict | None  # OperationalLimitType mRID -> RATEn; None: the importer's olt_rate<n>

    def objects(self, *cim_classes: type) -> list:
        """The network's objects of ``cim_classes``, class by class in the order given."""
        return _objects(self.network, *cim_classes)


def export_context(network, rating_sets: dict[str, int] | None = None) -> ExportContext:
    """The numbers, the AREA trace, the units flags and the rating sets every module shares."""
    nodes = list(network.graph.get(cim.TopologicalNode, {}).values())
    hosts = folded_stubs(network)
    numbered = bus_numbers(nodes)
    numbers = {node: number for node, number in numbered.items() if node not in hosts}
    internal = sum(1 for node in nodes if node not in numbered and node not in hosts)
    if internal:
        _log.info("%d TopologicalNode(s) without a busNumber (internal to a device) are not buses", internal)
    if hosts:
        _log.info("%d dead bay(s) folded into the bus each hangs from (E0-1)", len(hosts))
    return ExportContext(network, numbers, hosts,
                         keyed_numbers(network.graph.get(cim.SubGeographicalRegion, {}).values(), "srgn_"),
                         keyed_numbers(network.graph.get(cim.ControlArea, {}).values(), "ca_"),
                         trace_areas(network),
                         ratings_in_current(_objects(network, *branch.CIM_CLASSES, *switch.CIM_CLASSES)),
                         ratings_in_current(_objects(network, *transformer.CIM_CLASSES), per_terminal=True),
                         rating_sets)


def export_tables(network, modules, rating_sets: dict[str, int] | None = None) -> GraphModel:
    """The records of ``modules`` over ``network``, each with the reader's composite ID."""
    context = export_context(network, rating_sets)
    model = GraphModel()
    for module in modules:
        for record in module.export(context):
            composite_id.assign_composite_id(record)
            model.add_to_graph(record)
    return model


class RawExporter(FormatExporter):
    """``to_model(network) -> GraphModel`` of RAW v34 records. Conducting equipment of a class no module exports
    raises.

    ``rating_sets`` maps the OperationalLimitType mRIDs of a model's ratings to RATE1..RATE12, for a model whose
    types are not the importer's ``olt_rate<n>`` (``{"olt_normal": 1, "olt_emergency": 2}``).
    """

    def __init__(self, *, rating_sets: dict[str, int] | None = None):
        check_rating_sets(rating_sets)
        self.rating_sets = rating_sets

    def to_model(self, network) -> GraphModel:
        _check_exported(network)
        return export_tables(network, EXPORT_ORDER, self.rating_sets)


def cim_to_raw(network, destination, *, rating_sets: dict[str, int] | None = None) -> None:
    """Export ``network`` and write the case ``destination`` (a ``.raw`` path). ``rating_sets``: as
    ``RawExporter``'s."""
    Raw34Writer().write(RawExporter(rating_sets=rating_sets).to_model(network), destination)


def _objects(network, *cim_classes: type) -> list:
    return [obj for cim_class in cim_classes for obj in network.graph.get(cim_class, {}).values()]


def _check_exported(network) -> None:
    """Raise on conducting equipment no module exports, so nothing is dropped silently."""
    exported = {cim_class for module in EXPORT_ORDER for cim_class in module.CIM_CLASSES}
    missing = {cls.__name__: len(objects) for cls, objects in network.graph.items()
               if objects and issubclass(cls, cim.ConductingEquipment) and cls not in exported}
    if missing:
        raise ValueError(f"no RAW export yet for {dict(sorted(missing.items()))}")
