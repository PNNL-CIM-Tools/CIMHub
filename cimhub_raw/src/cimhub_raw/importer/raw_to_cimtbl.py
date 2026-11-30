"""PSS/E RAW v34 -> ``.cimtbl`` documents -> cim18v17 (``BusBranchModel``; a SUBSTATION block's buses also get
``ConnectivityNode``s, R6).

Usage::

    from cimhub_raw.raw34_reader import Raw34Reader
    from cimhub_raw.importer.raw_to_cimtbl import raw_to_cim

    network = raw_to_cim(Raw34Reader("IEEE_14_bus.raw").read_all(), name="IEEE14", artifact_dir="out/IEEE14")

Mapping spec: ``cimhub_raw/docs/CIMTBL_MAPPING.md``; plan: ``.development/RAW_REWRITE_PLAN.md``.
"""

from __future__ import annotations

import textwrap

from cimgraph.models import BusBranchModel
from cimtables.document import Column, Document, DocumentSet, Import, ObjectStatement, Row, Table

import cimhub_raw.schema.raw_v34.raw34_schema as schema
from cimhub_core.base import CimtblImporter
from cimhub_core.cimtbl import CIM_PROFILE, cell, mrid
from cimhub_raw.importer.cimtbl import (
    area_interchange,
    branch,
    bus,
    case_identification,
    equipment_terminal,
    facts_device,
    fixed_shunt,
    generator,
    interarea_transfer,
    gne_device,
    impedance_correction,
    induction_machine,
    load,
    multi_section_line,
    multi_terminal_dc,
    owner,
    substation,
    switch,
    switched_shunt,
    transformer,
    two_terminal_dc,
    vsc_dc,
    zone,
)
from cimhub_raw.importer.cimtbl.ratings import rating_type_table
from cimhub_raw.importer.node_breaker import NodeBreaker
from cimhub_raw.importer.topology import substation_groups, untraced_area_buses

#: The master's ``Authority`` unless the caller names another (plan D7).
AUTHORITY = "https://github.com/PNNL-CIM-Tools/CIMHub"


class Site:
    """What the orchestrator computes once and hands to the mappers: case values, region, bus zones, areas, types and
    base voltages, the SUBSTATION blocks, and substations."""

    def __init__(self, native, name: str):
        self.values = case_identification.case_values(native)
        self.region = mrid("rgn_", name, lowercase=True)
        self.zones = zone.bus_zones(native)
        buses = [record for record, _ in bus.filled_buses(native)]
        self.base_kv = {record.bus_number: record.base_voltage for record in buses}
        check_bus_references(native, set(self.base_kv))
        self.areas = {record.bus_number: bus.bus_area(record) for record in buses}
        self.bus_types = {record.bus_number: record.bus_type for record in buses}
        self.node_breaker = NodeBreaker(native, self.base_kv)
        self.substations = substation_groups(native, self.zones, self.values.zero_impedance_threshold,
                                             self.node_breaker.block_of_bus)
        self.substation_of = bus.substation_of(self.substations)
        node_bus = {key: node.bus_number for key, node in self.node_breaker.nodes.items()}
        self.untraced = untraced_area_buses(native, self.areas, node_bus)


#: The slots naming a record's own terminal buses (0 or blank: none), for the tables whose mappers and the topology
#: look a bus up without checking it. The DC tables and the SUBSTATION nodes check their own; a regulated bus (IREG,
#: SWREG, FCREG, ...) is checked where its control is mapped, since some modes leave it unused.
BUS_SLOTS = {
    schema.BranchRecord: ("from_bus_number", "to_bus_number"),
    schema.SwitchRecord: ("from_bus_number", "to_bus_number"),
    schema.TransformerRecord: ("i", "j", "k"),
    schema.MultiSectionLineRecord: ("i", "j", *(f"dum{n}" for n in range(1, 10))),
    schema.LoadRecord: ("bus_number",),
    schema.FixedShuntRecord: ("bus_number",),
    schema.SwitchedShuntRecord: ("bus_number",),
    schema.GeneratorRecord: ("bus_number",),
    schema.FactsDeviceRecord: ("ibus", "jbus"),
}


def check_bus_references(native, buses: set[int]) -> None:
    """Raise on the first record that names a bus the case does not have (I8), before any mapper looks it up."""
    for native_class, slots in BUS_SLOTS.items():
        for record in native.list_by_class(native_class):
            for slot in slots:
                number = getattr(record, slot)
                if number and number not in buses:
                    raise ValueError(f"{native_class.__name__} {record.ID}: {slot}={number} is no bus of the case")


def _regulated_nodes(native) -> list[tuple[int, int, str]]:
    """Every control that regulates a substation node (NREG, NODk): its busbar is in ``substation.cimtbl``."""
    return generator.regulated_nodes(native) + switched_shunt.regulated_nodes(native) + \
        transformer.regulated_nodes(native) + vsc_dc.regulated_nodes(native) + facts_device.regulated_nodes(native)


#: ``(native class, mapper(native, site))`` in ``Import`` order. The phase-2 stubs return an empty document, or
#: raise when their table has records (plan 4.2). ``equipment_terminal.cimtbl`` follows them all (R6).
MAPPING_ORDER = (
    (zone.NATIVE_CLASS, lambda native, site: zone.map_zone(native, site.region)),
    (area_interchange.NATIVE_CLASS, lambda native, site: area_interchange.map_area_interchange(native)),
    (bus.NATIVE_CLASS, lambda native, site: bus.map_bus(native, site.substations,
                                                        site.values.zero_impedance_threshold, site.untraced)),
    (substation.NATIVE_CLASS, lambda native, site: substation.map_substation(
        native, site.node_breaker, site.base_kv, site.areas, site.values.branch_ratings_in_current,
        _regulated_nodes(native))),
    (branch.NATIVE_CLASS, lambda native, site: branch.map_branch(native, site.substation_of, site.base_kv, site.areas,
                                                                 site.values.branch_ratings_in_current)),
    (switch.NATIVE_CLASS, lambda native, site: switch.map_switch(native, site.substation_of, site.base_kv, site.areas,
                                                                 site.values.branch_ratings_in_current)),
    (multi_section_line.NATIVE_CLASS, lambda native, site: multi_section_line.map_multi_section_line(
        native, site.zones, site.substation_of)),
    (load.NATIVE_CLASS, lambda native, site: load.map_load(native, site.substation_of, site.base_kv, site.areas,
                                                           site.zones)),
    (fixed_shunt.NATIVE_CLASS, lambda native, site: fixed_shunt.map_fixed_shunt(native, site.substation_of,
                                                                                site.base_kv, site.values.base_mva)),
    (generator.NATIVE_CLASS, lambda native, site: generator.map_generator(
        native, site.substation_of, site.base_kv, site.areas, site.bus_types, site.node_breaker, site.values.base_mva)),
    (impedance_correction.NATIVE_CLASS, lambda native, site: impedance_correction.map_impedance_correction(
        native, transformer.table_users(native, site.base_kv, site.values.base_mva))),
    (transformer.NATIVE_CLASS, lambda native, site: transformer.map_transformer(
        native, site.substation_of, site.base_kv, site.areas, site.node_breaker, site.values.base_mva,
        site.values.transformer_ratings_in_current)),
    (two_terminal_dc.NATIVE_CLASS, lambda native, site: two_terminal_dc.map_two_terminal_dc(
        native, site.substation_of, site.base_kv, site.areas)),
    (vsc_dc.NATIVE_CLASS, lambda native, site: vsc_dc.map_vsc_dc(native, site.substation_of, site.base_kv,
                                                                 site.areas, site.node_breaker)),
    (multi_terminal_dc.NATIVE_CLASS, lambda native, site: multi_terminal_dc.map_multi_terminal_dc(native)),
    (facts_device.NATIVE_CLASS, lambda native, site: facts_device.map_facts_device(
        native, site.substation_of, site.base_kv, site.node_breaker)),
    # after generator and facts_device: a MODSW 3 / 6 control's Terminal is theirs (R2b)
    (switched_shunt.NATIVE_CLASS, lambda native, site: switched_shunt.map_switched_shunt(
        native, site.substation_of, site.base_kv, site.node_breaker, site.values.base_mva)),
    (gne_device.NATIVE_CLASS, lambda native, site: gne_device.map_gne_device(native)),
    (induction_machine.NATIVE_CLASS, lambda native, site: induction_machine.map_induction_machine(native)),
)

#: Classes the master reads, that have no artifact by design (Owner: CIM 18 gap; inter-area transfers, listed on
#: the ControlArea table: CIM 18 gap), or that share another's artifact (the SUBSTATION section's records).
_HANDLED = {case_identification.NATIVE_CLASS, owner.NATIVE_CLASS, interarea_transfer.NATIVE_CLASS,
            substation.NODE_CLASS, substation.DEVICE_CLASS, equipment_terminal.NATIVE_CLASS} | \
    {cls for cls, _ in MAPPING_ORDER}

#: The voltage-limit types of the busbars' limit sets: direction high/low x durationKind normal/emergency (RAW-19).
_VOLTAGE_LIMIT_TYPES = (
    ("olt_normal_high", "normal high", "normal", "true", "high"),
    ("olt_normal_low", "normal low", "normal", "true", "low"),
    ("olt_emergency_high", "emergency high", "emergency", "false", "high"),
    ("olt_emergency_low", "emergency low", "emergency", "false", "low"),
)


def _master_comment(native, site: Site, name: str) -> str:
    case = case_identification.case_record(native)
    lines = [f"PSS/E RAW case {name}: {(case.titles or [''])[0].strip()}",
             "Mapping: cimhub_raw/docs/CIMTBL_MAPPING.md#master"]
    options = [keyword.upper() for keyword in ("gauss", "newton", "adjust", "tysl", "solver")
               if getattr(case, keyword)]
    if options:
        lines.append(f"untranscribed: {', '.join(options)} (solution options)")
    if site.values.branch_ratings_units_defaulted:
        lines.append("defaulted: NXFRAT=0 (branch and switch ratings in MVA; the spec's 'present option setting')")
    if site.values.transformer_ratings_units_defaulted:
        lines.append("defaulted: XFRRAT=0 (transformer ratings in MVA; the spec's 'present option setting')")
    owners = native.count(owner.NATIVE_CLASS)
    if owners:
        lines.append(f"untranscribed: Owner {owners} (ownership is a CIM 18 gap)")
    unmapped = sorted((cls.__name__, native.count(cls)) for cls in native.graph
                      if cls not in _HANDLED and native.count(cls))
    if unmapped:
        lines.append(textwrap.fill("not mapped: " + ", ".join(f"{cls_name} {count}" for cls_name, count in unmapped),
                                   width=116, break_long_words=False))
    return "\n".join(lines)


def map_master(native, parts: list[Document], site: Site, *, name: str, authority: str = AUTHORITY) -> Document:
    """The master: BasePower first (every later ``(pu system)`` converts on it), BaseFrequency, the case's
    GeographicalRegion, the BaseVoltages, the voltage-limit and rating-set types, then one ``Import`` per non-empty
    part."""
    values = site.values
    voltages = bus.base_voltages(native, two_terminal_dc.valve_kv(native))
    statements = [
        ObjectStatement("BasePower", [(Column("mRID"), "sbase"), (Column("basePower", "MVA"), cell(values.base_mva))],
                        comment="defaulted: SBASE=100" if values.base_mva_defaulted else None),
        ObjectStatement("BaseFrequency", [(Column("mRID"), f"bf_{values.base_frequency:g}hz"),
                                          (Column("frequency", "Hz"), cell(values.base_frequency))],
                        comment=f"defaulted: BASFRQ={values.base_frequency:g}" if values.base_frequency_defaulted
                        else None),
        ObjectStatement("GeographicalRegion", [(Column("mRID"), site.region), (Column("name"), name)]),
        Table("BaseVoltage", [Column("mRID"), Column("nominalVoltage", "kV")],
              [Row([key, cell(kv)]) for key, kv in voltages.items()], comment="one per distinct BASKV"),
        Table("OperationalLimitType", [Column("mRID"), Column("name"), Column("durationKind"),
                                       Column("isInfiniteDuration"), Column("direction")],
              [Row(list(row)) for row in _VOLTAGE_LIMIT_TYPES], comment="bus voltage limits (RAW-19)"),
        rating_type_table(case_identification.case_record(native)),
        *(Import(part.name) for part in parts),
    ]
    return Document(name=name, statements=statements, profile=CIM_PROFILE, authority=authority, model=name,
                    comment=_master_comment(native, site, name))


class RawImporter(CimtblImporter):
    """A RAW v34 model to ``.cimtbl`` documents: the master and one document per mapped RAW table.

    ``name`` is the master's ``Model`` and file stem, and the name of the case's GeographicalRegion.
    """

    model_cls = BusBranchModel

    def __init__(self, name: str, *, authority: str = AUTHORITY):
        self.name = name
        self.authority = authority

    def to_cimtbl(self, model) -> DocumentSet:
        site = Site(model, self.name)
        parts = [part for part in (mapper(model, site) for _, mapper in MAPPING_ORDER) if part.statements]
        terminals = equipment_terminal.map_equipment_terminal(model, site.node_breaker, parts)
        if terminals.statements:
            parts.append(terminals)
        return DocumentSet(master=map_master(model, parts, site, name=self.name, authority=self.authority),
                           parts=parts)


def raw_to_cim(model, *, name: str, authority: str = AUTHORITY, network=None, artifact_dir=None):
    """A RAW model (``Raw34Reader(path).read_all()``) as a cim18v17 network, built from its written artifacts."""
    return RawImporter(name, authority=authority).to_cim(model, network=network, artifact_dir=artifact_dir)


__all__ = ["MAPPING_ORDER", "RawImporter", "map_master", "raw_to_cim"]
