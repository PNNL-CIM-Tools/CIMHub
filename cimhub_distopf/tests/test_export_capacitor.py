"""D6 export (EXPORT_MAPPING.md D6): capacitors, from the CIM of the atoms in ``atoms/capacitor/`` (see its README) to
cap_data.

Expected values are worked from the DSS decks the atoms were generated from, in pu of s_base = 1 MVA per phase, at
1 pu of each bus's base voltage (4.16 kV, so 4160 / sqrt(3) V line to neutral).
"""
from __future__ import annotations

import math
from pathlib import Path

import cimtables
import pytest
from fbs_check import assert_fbs_matches_opendss

from cimhub_core.cimtbl_testing import assert_text_matches_golden, cim_scope
from cimhub_distopf.exporter.cim_to_distopf import DistopfExporter, cim_to_distopf
from cimhub_distopf.schema import distopf_schema as schema

ATOMS = Path(__file__).parent / "atoms"
CASES = ["capacitor/wye", "capacitor/switched", "capacitor/sections"]
#: the cases made from a deck, which upstream's converter and OpenDSS can read
DECKS = ["capacitor/wye", "capacitor/switched", "feeder/ieee13"]
S_BASE = 1e6  # VA per phase
#: a 2.4 kV rated phase capacitor's Q at 1 pu of a 4.16 kV bus, over its rating
TO_BASE = (4160 / math.sqrt(3) / 2400) ** 2


@pytest.fixture(autouse=True)
def _cim_scope():
    with cim_scope():
        yield


def load_atom(case: str):
    return cimtables.load_model(ATOMS / case / f"{Path(case).name}.cimtbl")


def export(case: str, **options) -> dict:
    """Record class -> its records by name."""
    model = DistopfExporter().to_model(load_atom(case), name_source="name", **options)
    return {cls: {record.name: record for record in model.list_by_class(cls)}
            for cls in (schema.BusRecord, schema.CapacitorRecord)}


def kvar(record: schema.CapacitorRecord) -> list[float]:
    """The row's q_a, q_b, q_c in kVAr."""
    return [getattr(record, f"q_{letter}") * S_BASE / 1e3 for letter in "abc"]


@pytest.mark.parametrize("case", CASES)
def test_export_matches_golden(case, tmp_path):
    cim_to_distopf(load_atom(case), tmp_path, name_source="name")
    table, name = case.split("/")
    for written in sorted(tmp_path.iterdir()):
        assert_text_matches_golden(written.read_text(), ATOMS / table / "export" / name / written.name)


def test_wye_capacitors_are_split_and_summed_at_the_bus_base():
    records = export("capacitor/wye")
    caps = records[schema.CapacitorRecord]
    assert (caps["n1"].phases, kvar(caps["n1"])) == ("abc", pytest.approx([200, 200, 200]))  # 600 kvar at 4.16 kV
    # capa 50 kvar on a and cap2 100 kvar on c, each rated at 2.4 kV
    assert (caps["n2"].phases, kvar(caps["n2"])) == ("ac", pytest.approx([50 * TO_BASE, 0, 100 * TO_BASE]))
    assert [records[schema.BusRecord][name].has_cap for name in ("sourcebus", "n1", "n2")] == [False, True, True]


def test_a_delta_bank_is_split_and_a_bank_with_no_section_in_has_no_row():
    records = export("capacitor/switched")
    caps = records[schema.CapacitorRecord]
    assert list(caps) == ["n1"]  # off on n2: its one step is open
    assert kvar(caps["n1"]) == pytest.approx([100, 100, 100])  # 300 kvar delta at 4.16 kV
    assert not records[schema.BusRecord]["n2"].has_cap


@pytest.mark.parametrize(("switch_state", "sections"), [("actual", 1), ("normal", 2)])
def test_sections_follow_switch_state(switch_state, sections):
    """bank: two 300 kvar sections, both in normally, one in now (D6-1)."""
    bank = export("capacitor/sections", switch_state=switch_state)[schema.CapacitorRecord]["n1"]
    assert kvar(bank) == pytest.approx([100 * sections] * 3)


def test_ieee13_capacitors():
    caps = export("feeder/ieee13")[schema.CapacitorRecord]
    assert (caps["675"].phases, kvar(caps["675"])) == ("abc", pytest.approx([200, 200, 200]))  # Cap1
    assert (caps["611"].phases, kvar(caps["611"])) == ("c", pytest.approx([0, 0, 100 * TO_BASE]))  # Cap2


@pytest.mark.parametrize(("case", "message"), [
    ("errors/capacitor_delta_two_wire", r"LinearShuntCompensator 'cap_cbc': a delta capacitor on 2 phase conductors"),
    ("errors/shunt_reactor", r"LinearShuntCompensator 'cap_c1': Q -300000.0 VAr is negative \(a shunt reactor\)"),
])  # errors/nonlinear_shunt ("not mapped") is test_export_network's
def test_raises(case, message):
    with pytest.raises(ValueError, match=message):
        DistopfExporter().to_model(load_atom(case), name_source="name")


@pytest.mark.parametrize("case", DECKS)
def test_matches_upstreams_converter(case):
    """Upstream's converter on the same deck gives the same q by bus (it also skips a bank with every step off)."""
    dss_importer = pytest.importorskip("distopf.dss_importer", reason="DistOPF is not installed (root dev group)")
    upstream = dss_importer.DSSToCSVConverter(str(ATOMS / f"{case}.dss"), s_base=S_BASE)
    caps = export(case)[schema.CapacitorRecord]
    assert sorted(upstream.cap_data["name"]) == sorted(caps)
    for row in upstream.cap_data.to_dict("records"):
        record = caps[row["name"]]
        assert set(record.phases) == set(row["phases"])  # upstream joins them in device order ('ca')
        assert kvar(record) == pytest.approx([row[f"q_{letter}"] * S_BASE / 1e3 for letter in "abc"], abs=1e-9)


@pytest.mark.parametrize("case", ["capacitor/wye", "capacitor/switched"])
def test_fbs_matches_opendss(case, tmp_path):
    """FBS on the export solves to OpenDSS's voltages on the same deck: a capacitor is constant impedance in both, and
    every load here is constant power."""
    cim_to_distopf(load_atom(case), tmp_path, name_source="name")
    assert_fbs_matches_opendss(tmp_path, ATOMS / f"{case}.dss", tolerance=1e-5)
