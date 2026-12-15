"""bus_data rows (EXPORT_MAPPING.md D2, D4 to D6, D9): one per numbered bus, with its loads (``loads.py``), and
``has_gen`` and ``has_cap`` on each bus with a gen_data or cap_data row. A secondary bus (on s1/s2) is on its leg's
base and names its centre tap's ``primary_phase`` (D9)."""
from __future__ import annotations

from cimhub_core.getters.base_voltage import get_base_voltage
from cimhub_core.getters.source import get_source
from cimhub_core.getters.terminals import get_conductor_phases, get_terminal_nodes
from cimhub_core.names import export_name
from cimhub_distopf.exporter import loads
from cimhub_distopf.exporter.phases import phase_letters, phases_text, tokens_of
from cimhub_distopf.schema import distopf_schema as schema

#: a non-swing bus's v_a..v_c: the flat start upstream's converter writes
FLAT_START = 1.0


def export(context, phases: dict[int, str], primary_phases: dict[int, str], generator_bus_ids: set[int],
           capacitor_bus_ids: set[int]) -> list[schema.BusRecord]:
    [source_node] = get_terminal_nodes(context.source)
    # pu of the bus's own base, which is the source's magnitude_pu only when its nominalVoltage is that base
    swing_voltage = (get_source(context.source, angle_unit="deg").magnitude
                     / get_base_voltage(source_node, "V", form="LL"))
    load_fields = loads.export(context, phases)
    records = []
    for mrid, bus_id in context.bus_ids.items():
        node = context.nodes[mrid]
        swing = mrid == source_node.mRID
        voltage = swing_voltage if swing else FLAT_START
        form = "leg" if bus_id in primary_phases else "LN"
        records.append(schema.BusRecord(
            id=bus_id, name=export_name(node, context.name_source), bus_type="SWING" if swing else "PQ",
            v_a=voltage, v_b=voltage, v_c=voltage, v_ln_base=get_base_voltage(node, "V", form=form),
            s_base=context.s_base, v_min=context.v_min, v_max=context.v_max, phases=phases[bus_id],
            primary_phase=primary_phases.get(bus_id), has_gen=bus_id in generator_bus_ids,
            has_cap=bus_id in capacitor_bus_ids, **load_fields.get(bus_id, {}),
        ))
    return records


def bus_phases(context, branch_records: list[schema.BranchRecord]) -> dict[int, str]:
    """Bus id -> the phases of the closed branches at it (and the source's, on bus 1), as upstream's converter
    drops the phases only an open switch carries. A centre tap's row is on its legs at its to-bus and on its
    primary phase at its from-bus."""
    letters = {1: set(phase_letters(get_conductor_phases(context.source), context.source))}
    for record in branch_records:
        if str(record.status) == "OPEN":
            continue
        from_phases = record.primary_phase if str(record.branch_type) == "center_tap_xfmr" else record.phases
        letters.setdefault(record.fb, set()).update(tokens_of(from_phases))
        letters.setdefault(record.tb, set()).update(tokens_of(record.phases))
    return {bus_id: phases_text(sorted(found)) for bus_id, found in letters.items()}
