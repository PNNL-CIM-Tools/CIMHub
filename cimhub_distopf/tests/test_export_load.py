"""D4 export (EXPORT_MAPPING.md D4): loads, from the CIM of the atoms in ``atoms/load/`` (see its README) to bus_data
load columns.

Expected values are worked from the DSS decks the atoms were generated from, in pu of s_base = 1 MVA per phase.
"""
from __future__ import annotations

import cmath
import math
import warnings
from pathlib import Path

import cimtables
import pytest

from cimhub_core.cimtbl_testing import assert_text_matches_golden, cim_scope
from cimhub_distopf.exporter.cim_to_distopf import DistopfExporter, cim_to_distopf
from cimhub_distopf.schema import distopf_schema as schema

ATOMS = Path(__file__).parent / "atoms"
CASES = ["load/wye", "load/delta", "load/mixed", "load/shape"]
#: the decks upstream's converter reads too (it refuses shape's 1 h LoadShape against its 1 ms solution step)
PARITY_CASES = ["load/wye", "load/delta", "load/mixed"]
S_BASE = 1e6  # VA per phase
LOAD_COLUMNS = ["pl_a", "ql_a", "pl_b", "ql_b", "pl_c", "ql_c", "cvr_p", "cvr_q"]


@pytest.fixture(autouse=True)
def _cim_scope():
    with cim_scope():
        yield


def load_atom(case: str):
    return cimtables.load_model(ATOMS / case / f"{Path(case).name}.cimtbl")


def buses(case: str) -> dict[str, schema.BusRecord]:
    model = DistopfExporter().to_model(load_atom(case), name_source="name")
    return {record.name: record for record in model.list_by_class(schema.BusRecord)}


def powers(bus: schema.BusRecord) -> list[complex]:
    """The bus's a, b, c loads as kW + j kVAr."""
    return [complex(getattr(bus, f"pl_{letter}"), getattr(bus, f"ql_{letter}")) * S_BASE / 1e3 for letter in "abc"]


@pytest.mark.parametrize("case", CASES)
def test_export_matches_golden(case, tmp_path):
    cim_to_distopf(load_atom(case), tmp_path, name_source="name")
    table, name = case.split("/")
    assert sorted(path.name for path in tmp_path.iterdir()) == ["branch_data.csv", "bus_data.csv"]
    for written in sorted(tmp_path.iterdir()):
        assert_text_matches_golden(written.read_text(), ATOMS / table / "export" / name / written.name)


def test_wye_load_is_split_over_its_phases():
    records = buses("load/wye")
    assert powers(records["n1"]) == pytest.approx([100 + 50j] * 3)  # 300 kW, 150 kvar over 3 phases
    assert (records["n1"].has_load, records["n1"].cvr_p, records["n1"].cvr_q) == (True, 0.0, 0.0)  # model 1


def test_single_phase_load_is_on_its_phase():
    n2 = buses("load/wye")["n2"]  # IEEE13's 611: 170 kW, 80 kvar on c, model 5 (constant current)
    assert powers(n2) == pytest.approx([0, 0, 170 + 80j])
    assert (n2.phases, n2.cvr_p, n2.cvr_q) == ("c", 1.0, 1.0)


def test_balanced_delta_is_a_third_per_phase():
    n1 = buses("load/delta")["n1"]  # IEEE13's 671: 1155 kW, 660 kvar, model 1
    assert powers(n1) == pytest.approx([(1155 + 660j) / 3] * 3)


def test_two_conductor_delta_is_rotated_30_degrees():
    n2 = buses("load/delta")["n2"]  # IEEE13's 646 on 2.3: 230 kW, 132 kvar, model 2 (constant Z)
    power = 230 + 132j
    expected = [0, power / math.sqrt(3) * cmath.rect(1, -math.pi / 6), power / math.sqrt(3) * cmath.rect(1, math.pi / 6)]
    assert powers(n2) == pytest.approx(expected)
    assert (n2.cvr_p, n2.cvr_q) == (2.0, 2.0)


def test_loads_on_one_bus_sum_and_weight_their_cvr():
    n1 = buses("load/mixed")["n1"]  # model 1 (100 kW, 50 kvar) and model 2 (300 kW, 100 kvar)
    assert powers(n1) == pytest.approx([(400 + 150j) / 3] * 3)
    assert n1.cvr_p == pytest.approx((0 * 100 + 2 * 300) / 400)
    assert n1.cvr_q == pytest.approx((0 * 50 + 2 * 100) / 150)


def test_exponential_load_takes_its_exponents():
    n2 = buses("load/mixed")["n2"]  # model 4, CVRwatts 0.8, CVRvars 3
    assert (n2.cvr_p, n2.cvr_q) == pytest.approx((0.8, 3.0))


def test_conform_loads_name_their_group():
    records = buses("load/shape")  # house1 on a, house2 on b, both yearly=residential
    assert records["n1"].load_shape == "residential"
    assert powers(records["n1"]) == pytest.approx([10 + 4j, 12 + 5j, 0])
    assert (records["sourcebus"].has_load, records["sourcebus"].load_shape) == (False, None)


@pytest.mark.parametrize(("case", "message"), [
    ("errors/two_shapes", r"loads on one bus follow different shapes \['ld_house: residential', "
                          r"'ld_shop: commercial'\]"),
    ("errors/load_missing_phase", r"EnergyConsumer 'ld_stray': on phase a, which its bus \(phases 'c'\) doesn't have"),
])
def test_raises(case, message):
    with pytest.raises(ValueError, match=message):
        DistopfExporter().to_model(load_atom(case), name_source="name")


@pytest.mark.parametrize("case", PARITY_CASES)
def test_matches_upstreams_converter(case):
    """Upstream's converter on the same deck gives the same loads by bus name. It also scales a load by
    (bus base / load kV) ** cvr, which CIM has no load kV for: 611's 2.4 kV on 4.16 / sqrt 3 is 0.07 % (rel 2e-3)."""
    dss_importer = pytest.importorskip("distopf.dss_importer", reason="DistOPF is not installed (root dev group)")
    upstream = dss_importer.DSSToCSVConverter(str(ATOMS / f"{case}.dss"), s_base=S_BASE).bus_data.set_index("name")
    for name, record in buses(case).items():
        expected = [float(upstream.loc[name, column]) for column in LOAD_COLUMNS]
        actual = [getattr(record, column) for column in LOAD_COLUMNS]
        assert actual == pytest.approx(expected, rel=2e-3, abs=1e-12), name


def opendss_voltages(deck: Path) -> dict[str, dict[str, float]]:
    """Bus name -> phase letter -> pu magnitude, from OpenDSS solving the deck the atom was generated from."""
    dss = pytest.importorskip("opendssdirect", reason="OpenDSS is not installed (DistOPF depends on it)")
    dss.Text.Command(f"redirect {deck.resolve()}")
    dss.Text.Command("solve")
    voltages = {}
    for bus in dss.Circuit.AllBusNames():
        dss.Circuit.SetActiveBus(bus)
        voltages[bus] = dict(zip(["abc"[node - 1] for node in dss.Bus.Nodes()], dss.Bus.puVmagAngle()[0::2]))
    return voltages


@pytest.mark.parametrize("case", CASES)
def test_fbs_matches_opendss(case, tmp_path):
    """FBS on the export solves to OpenDSS's voltages on the same deck. The tolerance is the delta rotation's (D4-1,
    exact only at balanced voltages; 4e-4 on load/delta at about 0.97 pu); the wye cases agree to about 1e-5."""
    distopf = pytest.importorskip("distopf", reason="DistOPF is not installed (it is in the root dev group: uv sync)")
    cim_to_distopf(load_atom(case), tmp_path, name_source="name")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        distopf_case = distopf.create_case(data_path=tmp_path)
    voltages = distopf_case.run_fbs().voltages.set_index("name")
    for name, phases in opendss_voltages(ATOMS / f"{case}.dss").items():
        for letter, magnitude in phases.items():
            assert voltages.loc[name, letter] == pytest.approx(magnitude, abs=1e-3), f"{name}.{letter}"
