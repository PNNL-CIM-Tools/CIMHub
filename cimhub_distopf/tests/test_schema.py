"""The DistOPF LinkML schema matches the CSV columns DistOPF reads.

The expected columns are copied from GRIDAPPSD/distopf ``develop`` @ 56d0707 (v1.2.0):
``dss_importer/dss_to_csv_converter.py`` (``_BRANCH_COLUMNS``, the bus row of ``get_bus_data``, ``_GEN_COLUMNS``,
``_BAT_COLUMNS``, ``get_cap_data``, ``get_reg_data``). ``SOLVER_ONLY`` lists the columns the solvers read that this
converter doesn't write; they come after the converter's own columns, with the reader that uses each one.
"""
import dataclasses
from pathlib import Path

import cimprofiles.cim18.cim18v17 as cim
import pytest
import yaml

from cimhub_core.serialization import get_schema_annotations
from cimhub_distopf.distopf_writer import columns
from cimhub_distopf.schema import distopf_schema as schema

SCHEMA_DIR = Path(schema.__file__).parent

_IMPEDANCE = [f"{kind}_{pair}" for kind in "rx" for pair in ("aa", "ab", "ac", "bb", "bc", "cc")]
_SPLIT_IMPEDANCE = [f"{kind}_{pair}" for kind in "rx" for pair in ("s1s1", "s1s2", "s2s2")]
_LOADS = [f"{kind}_{leg}" for leg in ("a", "b", "c", "s1", "s2", "s1s2") for kind in ("pl", "ql")]

UPSTREAM_CONVERTER = {
    schema.BranchRecord: [
        "fb", "tb", "from_name", "to_name", *_IMPEDANCE, *_SPLIT_IMPEDANCE, "b_a", "b_b", "b_c",
        "g_sh_a", "g_sh_b", "g_sh_c", "b_sh_a", "b_sh_b", "b_sh_c", "primary_phase", "type", "name", "status",
        "s_base", "v_ln_base", "z_base", "phases",
    ],
    schema.BusRecord: [
        "id", "name", *_LOADS, "cvr_p", "cvr_q", "load_shape", "bus_type", "v_a", "v_b", "v_c", "v_ln_base",
        "s_base", "v_min", "v_max", "phases", "primary_phase", "has_gen", "has_load", "has_cap", "latitude",
        "longitude",
    ],
    schema.GeneratorRecord: [
        "id", "name", "p_a", "p_b", "p_c", "q_a", "q_b", "q_c", "s_a_max", "s_b_max", "s_c_max", "p_s1", "p_s2",
        "q_s1", "q_s2", "s_s1_max", "s_s2_max", "primary_phase", "phases", "q_a_max", "q_b_max", "q_c_max",
        "q_a_min", "q_b_min", "q_c_min", "q_s1_max", "q_s2_max", "q_s1_min", "q_s2_min", "control_variable",
        "gen_shape",
    ],
    schema.BatteryRecord: [
        "id", "name", "s_max", "phases", "energy_capacity", "min_soc", "max_soc", "start_soc", "charge_efficiency",
        "discharge_efficiency", "annual_cycle_limit", "control_variable", "p", "q",
    ],
    schema.CapacitorRecord: ["id", "name", "q_a", "q_b", "q_c", "phases"],
    schema.RegulatorRecord: [
        "fb", "tb", "from_name", "to_name", "tap_a", "tap_b", "tap_c", "phases", "ratio_min", "ratio_max",
        "num_taps",
    ],
}

SOLVER_ONLY = {
    # matrix_models/base.py and the Pyomo/CVXPY branch-limit constraints
    schema.BranchRecord: ["s_a_max", "s_b_max", "s_c_max", "s_s1_max", "s_s2_max"],
    schema.BusRecord: [],
    schema.GeneratorRecord: [],
    # pyomo_models/devices/battery.py and cvxpy_models/devices/battery.py
    schema.BatteryRecord: ["q_min", "q_max"],
    # pyomo_models/devices/capacitor.py (phases a, b, c, s1, s2)
    schema.CapacitorRecord: ["q_s1", "q_s2"],
    schema.RegulatorRecord: [],
}


def native_columns(record_class) -> list[str]:
    """The CSV header the writer writes for a record class."""
    return [native for _, native in columns(record_class)]


def schema_documents() -> list[dict]:
    return [yaml.safe_load(path.read_text()) for path in sorted(SCHEMA_DIR.rglob("*.yaml"))]


@pytest.mark.parametrize("record_class", list(UPSTREAM_CONVERTER), ids=lambda cls: cls.__name__)
def test_columns_match_upstream_order(record_class):
    expected = UPSTREAM_CONVERTER[record_class] + SOLVER_ONLY[record_class]
    assert native_columns(record_class) == expected


def test_schedule_is_column_oriented():
    assert native_columns(schema.ScheduleColumn) == ["name", "values"]


@pytest.mark.parametrize("record_class", [*UPSTREAM_CONVERTER, schema.ScheduleColumn], ids=lambda cls: cls.__name__)
def test_every_slot_is_serialized(record_class):
    annotations = get_schema_annotations(record_class)
    assert set(annotations) == {field.name for field in dataclasses.fields(record_class)}
    orders = sorted(slot["order"] for slot in annotations.values())
    assert orders == list(range(1, len(orders) + 1))
    assert all("value_type" in slot for slot in annotations.values())
    assert sum(1 for slot in annotations.values() if slot.get("identifier")) == 1


_ZERO = "float(0.0)"
_LOADS_DEFAULTED = {f"{kind}_{leg}": _ZERO for leg in ("a", "b", "c", "s1", "s2", "s1s2") for kind in ("pl", "ql")}
NATIVE_DEFAULTS = {
    # read as numbers with no NaN guard (fbs.py _column), so a blank would make the solve NaN
    "BranchRecord": {f"{kind}_{pair}": _ZERO for kind in "rx"
                     for pair in ("aa", "ab", "ac", "bb", "bc", "cc", "s1s1", "s1s2", "s2s2")},
    # loads and CVR as above; handle_bus_input's astype(bool) reads a blank has_* as True
    "BusRecord": {**_LOADS_DEFAULTED, "cvr_p": _ZERO, "cvr_q": _ZERO,
                  "has_gen": False, "has_load": False, "has_cap": False},
    "GeneratorRecord": {f"{kind}_{phase}": _ZERO for kind in "pq" for phase in ("a", "b", "c", "s1", "s2")},
    "CapacitorRecord": {f"q_{phase}": _ZERO for phase in ("a", "b", "c", "s1", "s2")},
}


def test_only_nan_unsafe_columns_have_a_default():
    """A blank limit or control cell means "not given" and a 0 clamps, so only the columns DistOPF reads as plain
    numbers default (to what its own converter writes)."""
    found = {}
    for document in schema_documents():
        for class_name, class_def in (document.get("classes") or {}).items():
            defaults = {name: slot["ifabsent"] for name, slot in (class_def.get("attributes") or {}).items()
                        if "ifabsent" in slot}
            if defaults:
                found[class_name] = defaults
    assert found == NATIVE_DEFAULTS


def test_cim_mappings_name_cim18v17():
    unknown = []
    for document in schema_documents():
        for class_def in (document.get("classes") or {}).values():
            references = list(class_def.get("related_mappings", []))
            for slot in (class_def.get("attributes") or {}).values():
                for key in ("exact_mappings", "close_mappings", "related_mappings"):
                    references += slot.get(key, [])
            for reference in references:
                class_name, _, attribute = reference.removeprefix("cim:").partition(".")
                cim_class = getattr(cim, class_name, None)
                if cim_class is None or (attribute and attribute not in {f.name for f in dataclasses.fields(cim_class)}):
                    unknown.append(reference)
    assert unknown == []
