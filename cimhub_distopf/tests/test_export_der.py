"""D5 export (EXPORT_MAPPING.md D5): DER, from the CIM of the atoms in ``atoms/der/`` (see its README) to gen_data and
bat_data.

Expected values are worked from the DSS decks the atoms were generated from, in pu of s_base = 1 MVA per phase.
"""
from __future__ import annotations

from pathlib import Path

import cimtables
import pytest
from fbs_check import assert_fbs_matches_opendss

from cimhub_core.cimtbl_testing import assert_text_matches_golden, cim_scope
from cimhub_distopf.exporter.cim_to_distopf import DistopfExporter, cim_to_distopf
from cimhub_distopf.schema import distopf_schema as schema

ATOMS = Path(__file__).parent / "atoms"
CASES = ["der/pv", "der/machine", "der/battery"]
S_BASE = 1e6  # VA per phase
#: the gen_data columns of each phase a row has
GEN_PHASE_COLUMNS = ["p_{}", "q_{}", "s_{}_max", "q_{}_min", "q_{}_max"]
#: the bat_data columns upstream's converter also writes from the Storage element
BAT_COLUMNS = ["s_max", "energy_capacity", "min_soc", "start_soc", "charge_efficiency", "discharge_efficiency", "p",
               "q"]


@pytest.fixture(autouse=True)
def _cim_scope():
    with cim_scope():
        yield


def load_atom(case: str):
    return cimtables.load_model(ATOMS / case / f"{Path(case).name}.cimtbl")


def export(case: str) -> dict:
    """Record class -> its records by name."""
    model = DistopfExporter().to_model(load_atom(case), name_source="name")
    return {cls: {record.name: record for record in model.list_by_class(cls)}
            for cls in (schema.BusRecord, schema.GeneratorRecord, schema.BatteryRecord)}


def kva(record: schema.GeneratorRecord, letter: str) -> complex:
    """A gen_data phase's p + j q in kW + j kVAr."""
    return complex(getattr(record, f"p_{letter}"), getattr(record, f"q_{letter}")) * S_BASE / 1e3


@pytest.mark.parametrize("case", CASES)
def test_export_matches_golden(case, tmp_path):
    cim_to_distopf(load_atom(case), tmp_path, name_source="name")
    table, name = case.split("/")
    for written in sorted(tmp_path.iterdir()):
        assert_text_matches_golden(written.read_text(), ATOMS / table / "export" / name / written.name)


def test_three_phase_pv_is_split_over_its_phases():
    n1 = export("der/pv")[schema.GeneratorRecord]["n1"]  # Pmpp 500 kW at irradiance 1, kvar 100, kVA 600
    assert [kva(n1, letter) for letter in "abc"] == pytest.approx([(500 + 100j) / 3] * 3)
    assert (n1.s_a_max, n1.q_a_min, n1.q_a_max) == pytest.approx((0.2, -0.2, 0.2))  # kvarMax, kvarMaxAbs = kVA
    assert (n1.phases, n1.control_variable, n1.gen_shape) == ("abc", None, None)


def test_single_phase_pvs_on_one_bus_are_one_row():
    records = export("der/pv")
    n2 = records[schema.GeneratorRecord]["n2"]  # pva 50 kW 10 kvar on a, pvb 30 kW -5 kvar on b
    assert [kva(n2, letter) for letter in "abc"] == pytest.approx([50 + 10j, 30 - 5j, 0])
    assert (n2.phases, n2.s_a_max, n2.s_b_max, n2.s_c_max) == ("ab", pytest.approx(0.06), pytest.approx(0.04), None)
    assert [records[schema.BusRecord][name].has_gen for name in ("sourcebus", "n1", "n2")] == [False, True, True]


def test_machine_has_no_q_limits():
    g1 = export("der/machine")[schema.GeneratorRecord]["n1"]  # Generator model 1: 1000 kW, 300 kvar, kVA 1500
    assert [kva(g1, letter) for letter in "abc"] == pytest.approx([(1000 + 300j) / 3] * 3)
    assert g1.s_a_max == pytest.approx(0.5)
    assert (g1.q_a_min, g1.q_a_max) == (None, None)  # CIM has none: blank, no limit


def test_batteries_are_totals_with_their_state_of_charge():
    records = export("der/battery")
    b1, b2 = records[schema.BatteryRecord]["n1"], records[schema.BatteryRecord]["n2"]
    # b1: kWrated 250 (kVA), kWhrated 1000, %stored 60, %reserve 20, efficiencies 95 / 90, discharging 200 kW
    assert (b1.s_max, b1.energy_capacity, b1.start_soc, b1.min_soc) == pytest.approx((0.25, 1.0, 0.6, 0.2))
    assert (b1.charge_efficiency, b1.discharge_efficiency, b1.p, b1.q) == pytest.approx((0.95, 0.9, 0.2, 0))
    assert (b1.q_min, b1.q_max, b1.max_soc, b1.annual_cycle_limit, b1.control_variable) == (
        pytest.approx(-0.25), pytest.approx(0.25), None, None, None)
    assert (b2.energy_capacity, b2.p) == pytest.approx((0.4, -0.08))  # charging 80 kW
    assert not any(bus.has_gen for bus in records[schema.BusRecord].values())


@pytest.mark.parametrize(("case", "message"), [
    ("errors/gen_absorbing", r"SynchronousMachine 'gen_g1': absorbs active power \(W by phase \{'a': -33333"),
    ("errors/battery_efficiencies", r"batteries on one bus with different charging_efficiency \['storage_b1: 0.95', "
                                    r"'storage_b2: 0.9'\]"),
    ("errors/der_missing_phase", r"PowerElectronicsConnection 'pv_stray': on phase a, which its bus \(phases 'c'\) "
                                 r"doesn't have"),
])
def test_raises(case, message):
    with pytest.raises(ValueError, match=message):
        DistopfExporter().to_model(load_atom(case), name_source="name")


@pytest.mark.parametrize("case", CASES)
def test_matches_upstreams_converter(case):
    """Upstream's converter on the same deck gives the same values by bus, where CIM gives one. Upstream also writes
    ±s for a q limit CIM leaves unset (the machine), and names a row after its first device, not its bus."""
    dss_importer = pytest.importorskip("distopf.dss_importer", reason="DistOPF is not installed (root dev group)")
    upstream = dss_importer.DSSToCSVConverter(str(ATOMS / f"{case}.dss"), s_base=S_BASE)
    bus_names = dict(zip(upstream.bus_data["id"], upstream.bus_data["name"]))
    records = export(case)
    for table, cls in ((upstream.gen_data, schema.GeneratorRecord), (upstream.bat_data, schema.BatteryRecord)):
        assert sorted(bus_names[bus_id] for bus_id in table["id"]) == sorted(records[cls])
        for row in table.to_dict("records"):
            record = records[cls][bus_names[row["id"]]]
            if cls is schema.GeneratorRecord:
                columns = [column.format(letter) for letter in record.phases for column in GEN_PHASE_COLUMNS]
            else:
                columns = BAT_COLUMNS
            ours = {column: getattr(record, column) for column in columns if getattr(record, column) is not None}
            assert ours == pytest.approx({column: row[column] for column in ours}, abs=1e-12), record.name


@pytest.mark.parametrize("case", CASES)
def test_fbs_matches_opendss(case, tmp_path):
    """FBS on the export solves to OpenDSS's voltages on the same deck (about 1e-6 apart): every DER here is constant
    P and Q."""
    cim_to_distopf(load_atom(case), tmp_path, name_source="name")
    assert_fbs_matches_opendss(tmp_path, ATOMS / f"{case}.dss", tolerance=1e-5)
