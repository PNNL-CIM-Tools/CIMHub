"""D2 export (EXPORT_MAPPING.md D2): buses, lines, switches and series reactors, from the CIM of the atoms in
``atoms/`` (see its README) to DistOPF records and CSVs.

Expected values are worked from the DSS decks the atoms were generated from, on z_base = 4160**2 / (3 * 1e6) ohm.
"""
from __future__ import annotations

import math
import warnings
from pathlib import Path

import cimtables
import pytest

from cimhub_core.cimtbl_testing import assert_text_matches_golden, cim_scope
from cimhub_distopf.exporter.branches import charging, reactor_matrix
from cimhub_distopf.exporter.cim_to_distopf import DistopfExporter, cim_to_distopf
from cimhub_distopf.schema import distopf_schema as schema

ATOMS = Path(__file__).parent / "atoms"
CASES = ["line/codes", "switch/tie", "reactor/series"]
Z_BASE = 4160**2 / 3e6  # ohm
MILES_PER_FOOT = 1 / 5280
OMEGA = 2 * math.pi * 60


@pytest.fixture(autouse=True)
def _cim_scope():
    with cim_scope():
        yield


def load_atom(case: str):
    return cimtables.load_model(ATOMS / case / f"{Path(case).name}.cimtbl")


def export(case: str, **options) -> dict:
    """``{(record class, key): record}`` of the atom's export, named by CIM ``name``."""
    model = DistopfExporter().to_model(load_atom(case), name_source="name", **options)
    records = {}
    for record in model.iter_all():
        records[(type(record), record.name)] = record
    return records


def branch(records: dict, name: str) -> schema.BranchRecord:
    return records[(schema.BranchRecord, name)]


def bus(records: dict, name: str) -> schema.BusRecord:
    return records[(schema.BusRecord, name)]


@pytest.mark.parametrize("case", CASES)
def test_export_matches_golden(case, tmp_path):
    cim_to_distopf(load_atom(case), tmp_path, name_source="name")
    table, name = case.split("/")
    assert sorted(path.name for path in tmp_path.iterdir()) == ["branch_data.csv", "bus_data.csv"]
    for written in sorted(tmp_path.iterdir()):
        assert_text_matches_golden(written.read_text(), ATOMS / table / "export" / name / written.name)


def test_phase_code_line_is_the_whole_line_in_pu():
    l1 = branch(export("line/codes"), "l1")  # mtx601, 2000 ft
    length = 2000 * MILES_PER_FOOT
    assert l1.r_aa == pytest.approx(0.3465 * length / Z_BASE)
    assert l1.x_ab == pytest.approx(0.5017 * length / Z_BASE)  # DSS row 2, column 1
    assert l1.r_cc == pytest.approx(0.3414 * length / Z_BASE)
    assert (l1.fb, l1.tb, l1.phases, str(l1.branch_type), str(l1.status)) == (1, 2, "abc", "line", "CLOSED")
    assert l1.z_base == pytest.approx(Z_BASE)
    assert l1.v_ln_base == pytest.approx(4160 / math.sqrt(3))


def test_charging_is_the_balanced_reduction_of_the_nodal_matrix():
    l1 = branch(export("line/codes"), "l1")  # cmatrix (6.2998 | -1.9958 5.9597 | -1.2595 -0.7417 5.6386) nF/mi
    capacitance = (6.2998 + 0.5 * (1.9958 + 1.2595)) * 1e-9 * 2000 * MILES_PER_FOOT
    assert l1.b_a == pytest.approx(OMEGA * capacitance * Z_BASE)
    assert charging(["a", "b"], {(1, 1): 4.0, (2, 1): -1.0, (2, 2): 3.0}) == {"b_a": 4.5, "b_b": 3.5}


def test_lateral_keeps_its_conductor_order_and_phases():
    records = export("line/codes")
    l2 = branch(records, "l2")  # n1.3.2 -> n2.3.2 on mtx603: conductor 1 is phase c
    length = 500 * MILES_PER_FOOT
    assert l2.phases == "bc"
    assert l2.r_cc == pytest.approx(1.3294 * length / Z_BASE)
    assert l2.r_bb == pytest.approx(1.3238 * length / Z_BASE)
    assert l2.r_bc == pytest.approx(0.2066 * length / Z_BASE)
    assert (l2.r_aa, l2.r_ab, l2.b_a) == (0.0, 0.0, None)
    assert bus(records, "n2").phases == "bc"


def test_sequence_code_line_is_expanded():
    l3 = branch(export("line/codes"), "l3")  # r1=0.3 r0=0.6 ohm/km, 0.5 km
    assert l3.r_aa == pytest.approx((2 * 0.3 + 0.6) / 3 * 0.5 / Z_BASE)
    assert l3.r_ab == pytest.approx((0.6 - 0.3) / 3 * 0.5 / Z_BASE)


def test_swing_bus():
    records = export("line/codes")
    source = bus(records, "sourcebus")
    assert (source.id, str(source.bus_type), source.v_a, source.v_c, source.phases) == (1, "SWING", 1.02, 1.02, "abc")
    other = bus(records, "n1")
    assert (str(other.bus_type), other.v_a, other.v_min, other.v_max) == ("PQ", 1.0, 0.95, 1.05)
    assert other.v_ln_base == pytest.approx(4160 / math.sqrt(3))
    assert (other.has_load, other.pl_a, other.latitude) == (False, 0.0, None)


def test_buses_are_numbered_from_the_source_down_the_closed_tree():
    records = export("switch/tie")
    ids = {key: record.id for (cls, key), record in records.items() if cls is schema.BusRecord}
    assert sorted(ids.values()) == list(range(1, 7))
    assert ids["sourcebus"] == 1
    for (cls, _), record in records.items():
        if cls is schema.BranchRecord and str(record.status) == "CLOSED":
            assert record.fb < record.tb


def test_switches_get_a_small_resistance_and_the_tie_is_written_open():
    records = export("switch/tie")
    resistance = 1e-3 / Z_BASE
    for name in ("sw1", "fuse1", "tie"):
        switch = branch(records, name)
        assert str(switch.branch_type) == "switch"
        assert (switch.r_aa, switch.r_bb, switch.r_cc) == pytest.approx((resistance,) * 3)
        assert (switch.x_aa, switch.r_ab, switch.b_a) == (0.0, 0.0, None)
    assert str(branch(records, "tie").status) == "OPEN"
    assert str(branch(records, "sw1").status) == "CLOSED"


def test_series_reactors():
    records = export("reactor/series")
    hsb, r1 = branch(records, "hsb"), branch(records, "r1")
    assert str(hsb.branch_type) == "reactor"
    assert (hsb.x_aa, hsb.x_cc, hsb.x_ab, hsb.r_aa) == pytest.approx((1.4798306633595042 / Z_BASE,) * 2 + (0.0, 0.0))
    assert (r1.phases, r1.r_bb, r1.x_bb, r1.r_aa) == pytest.approx(("b", 0.5 / Z_BASE, 2 / Z_BASE, 0.0))
    assert bus(records, "b3").phases == "b"


def test_reactor_matrix():
    assert reactor_matrix(0.3, None, 1) == {(1, 1): 0.3}
    assert reactor_matrix(0.3, None, 2) == pytest.approx({(1, 1): 0.3, (2, 1): 0.0, (2, 2): 0.3})
    assert reactor_matrix(0.3, 0.6, 2) == pytest.approx({(1, 1): 0.4, (2, 1): 0.1, (2, 2): 0.4})


def test_names_default_to_the_mrid():
    model = DistopfExporter().to_model(load_atom("switch/tie"))
    assert {record.name for record in model.list_by_class(schema.BranchRecord)} == {
        "ln_l1", "ln_l2", "ln_l3", "sw_sw1", "sw_fuse1", "sw_tie"}
    assert {record.name for record in model.list_by_class(schema.BusRecord)} == {
        "sourcebus", "n1", "n2", "n3", "n4", "n5"}


@pytest.mark.parametrize(("case", "message"), [
    ("errors/loop", "closes a loop"),
    ("errors/parallel", "is parallel to"),
    ("errors/island", "island no source reaches"),
    ("errors/two_sources", "one swing bus"),
    ("errors/has_load", r"EnergyConsumer \['ld_ld1'\]: mapped in D4"),
    ("errors/has_capacitor", r"LinearShuntCompensator \['cap_c1'\]: mapped in D6"),
    ("errors/base_mismatch", "different base voltages"),
    ("errors/line_g", "shunt conductance g"),
])
def test_raises(case, message):
    with pytest.raises(ValueError, match=message):
        DistopfExporter().to_model(load_atom(case))


@pytest.mark.parametrize("case", CASES)
def test_distopf_reads_and_solves_the_export(case, tmp_path):
    distopf = pytest.importorskip("distopf", reason="DistOPF is not installed (it is in the root dev group: uv sync)")
    cim_to_distopf(load_atom(case), tmp_path, name_source="name")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        distopf_case = distopf.create_case(data_path=tmp_path)
    voltages = distopf_case.run_fbs().voltages.set_index("name")
    buses = distopf_case.bus_data.set_index("name")
    assert voltages.loc["sourcebus", "a"] == pytest.approx(buses.loc["sourcebus", "v_a"])
    for name, phases in buses.phases.items():  # a phase the bus doesn't carry is NaN
        assert voltages.loc[name, list(phases)].between(0.9, 1.1).all(), name
