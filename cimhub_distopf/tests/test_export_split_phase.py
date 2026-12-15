"""D9 export (EXPORT_MAPPING.md D9): split-phase secondaries, from the CIM of the atoms in ``atoms/split/`` (see its
README) to center_tap_xfmr and triplex_line rows, and the s1/s2 load and generator columns.

Expected values are worked from the DSS decks, in pu of s_base = 1 MVA per phase on a 120 V leg: z_base is
120² / 1e6 = 0.0144 Ohm. CT5's percents are on its 25 kVA at each winding's own voltage, 120² / 25e3 = 0.576 Ohm
referred to a leg.
"""
from __future__ import annotations

import logging
from pathlib import Path

import cimtables
import pytest
from fbs_check import assert_fbs_matches_opendss
from parity import differences, read_case

from cimhub_core.cimtbl_testing import assert_text_matches_golden, cim_scope
from cimhub_distopf.exporter.cim_to_distopf import DistopfExporter, cim_to_distopf
from cimhub_distopf.exporter.split_phase import set_primary_phases
from cimhub_distopf.schema import distopf_schema as schema

ATOMS = Path(__file__).parent / "atoms"
CASES = ["split/service", "split/pv"]
S_BASE = 1e6  # VA per phase
LEG_Z_BASE = 120**2 / S_BASE  # Ohm
CT5_OHM = 120**2 / 25e3  # Ohm per 1.0 of a CT5 percent / 100


@pytest.fixture(autouse=True)
def _cim_scope():
    with cim_scope():
        yield


def load_atom(case: str):
    return cimtables.load_model(ATOMS / case / f"{Path(case).name}.cimtbl")


def export(case: str) -> dict:
    """Record class -> its records by name (branches by (from, to) bus names)."""
    model = DistopfExporter().to_model(load_atom(case), name_source="name")
    found = {cls: {record.name: record for record in model.list_by_class(cls)}
             for cls in (schema.BusRecord, schema.GeneratorRecord)}
    found[schema.BranchRecord] = {(record.from_name, record.to_name): record
                                  for record in model.list_by_class(schema.BranchRecord)}
    return found


def pu(ohm: float) -> float:
    return ohm / LEG_Z_BASE


@pytest.mark.parametrize("case", CASES)
def test_export_matches_golden(case, tmp_path):
    cim_to_distopf(load_atom(case), tmp_path, name_source="name")
    table, name = case.split("/")
    for written in sorted(tmp_path.iterdir()):
        assert_text_matches_golden(written.read_text(), ATOMS / table / "export" / name / written.name)


def test_a_centre_tap_is_its_t_equivalent_on_the_leg_base():
    """CT5: the star of XHL 2.04, XHT 2.04, XLT 1.36 % is 1.36 on the primary and 0.68 on each half; r is 0.6 and
    1.2 % (DSS %Rs). The row is [[zp + z1, -zp], [-zp, zp + z2]]."""
    row = export("split/service")[schema.BranchRecord][("n1", "sa")]
    z_p = complex(0.6, 1.36) / 100 * CT5_OHM
    z_half = complex(1.2, 0.68) / 100 * CT5_OHM
    assert (str(row.branch_type), row.phases, row.primary_phase) == ("center_tap_xfmr", "s1s2", "a")
    assert (row.v_ln_base, row.z_base) == pytest.approx((120, LEG_Z_BASE))
    assert [row.r_s1s1, row.r_s1s2, row.r_s2s2] == pytest.approx([pu(z_p.real + z_half.real), -pu(z_p.real),
                                                                  pu(z_p.real + z_half.real)])
    assert [row.x_s1s1, row.x_s1s2, row.x_s2s2] == pytest.approx([pu(z_p.imag + z_half.imag), -pu(z_p.imag),
                                                                  pu(z_p.imag + z_half.imag)])


def test_secondary_buses_take_their_centre_taps_primary_phase():
    records = export("split/service")
    buses, branches = records[schema.BusRecord], records[schema.BranchRecord]
    assert {name: (bus.phases, bus.primary_phase, bus.v_ln_base) for name, bus in buses.items() if name != "sourcebus"} \
        == {"n1": ("abc", None, pytest.approx(4160 / 3**0.5)), "sa": ("s1s2", "a", 120), "house": ("s1s2", "a", 120),
            "sb": ("s1s2", "b", 120)}
    assert branches[("sa", "house")].primary_phase == "a"


def test_a_triplex_line_is_its_two_leg_matrix():
    """tpx: r [0.3 | 0.1 0.3], x [0.2 | 0.15 0.2] Ohm/kft over 100 ft."""
    row = export("split/service")[schema.BranchRecord][("sa", "house")]
    assert str(row.branch_type) == "triplex_line"
    assert [row.r_s1s1, row.r_s1s2, row.r_s2s2] == pytest.approx([pu(0.03), pu(0.01), pu(0.03)])
    assert [row.x_s1s1, row.x_s1s2, row.x_s2s2] == pytest.approx([pu(0.02), pu(0.015), pu(0.02)])
    assert (row.b_a, row.b_b, row.b_c) == (None, None, None)  # D9-3


def test_loads_on_legs_and_across_them():
    buses = export("split/service")[schema.BusRecord]
    sa, house = buses["sa"], buses["house"]
    assert [sa.pl_s1, sa.ql_s1, sa.pl_s2, sa.ql_s2, sa.pl_s1s2, sa.ql_s1s2] == pytest.approx(
        [2e3 / S_BASE, 0.5e3 / S_BASE, 1.5e3 / S_BASE, 0.3e3 / S_BASE, 3e3 / S_BASE, 0.7e3 / S_BASE])
    # a 2-phase wye load is two 120 V legs to neutral: half of its 4 kW on each
    assert [house.pl_s1, house.pl_s2, house.pl_s1s2] == pytest.approx([2e3 / S_BASE, 2e3 / S_BASE, 0])


def test_generators_on_legs_and_a_240_volt_one_halved():
    """pv1: 5 kW wye on s1s2 (half per leg); pv2: 3 kW delta across s1-s2 (half per leg, D9-2); pv3: 2.5 kW on s2."""
    gen = export("split/pv")[schema.GeneratorRecord]["sa"]
    assert (gen.phases, gen.primary_phase) == ("s1s2", "a")
    assert [gen.p_s1, gen.p_s2] == pytest.approx([(2.5e3 + 1.5e3) / S_BASE, (2.5e3 + 1.5e3 + 2.5e3) / S_BASE])
    assert [gen.s_s1_max, gen.s_s2_max] == pytest.approx([(3e3 + 2e3) / S_BASE, (3e3 + 2e3 + 3e3) / S_BASE])


def test_a_centre_taps_core_is_on_its_primary_phase():
    """%noloadloss 0.2 and %imag 0.5 of 25 kVA, on phase a at the from-bus."""
    row = export("split/pv")[schema.BranchRecord][("n1", "sa")]
    assert (row.g_sh_a, row.b_sh_a) == pytest.approx((0.002 * 25e3 / S_BASE, 0.005 * 25e3 / S_BASE))


def test_a_triplex_lines_charging_is_dropped_with_a_warning(caplog):
    with caplog.at_level(logging.WARNING):
        export("split/service")
    assert "ACLineSegment 'ln_drop'" in caplog.text and "charging (b) of 1 triplex lines is not exported" in caplog.text


@pytest.mark.parametrize(("case", "message"), [
    ("errors/split_primary_ll", r"TransformerTank 'xf_ct_ab_tank': its primary is on ab; DistOPF's centre tap takes one "
                                r"phase to neutral"),
    ("errors/split_capacitor", r"LinearShuntCompensator 'cap_c1': a capacitor on a split-phase secondary"),
    ("errors/split_battery", r"PowerElectronicsConnection 'storage_b1': a battery on a split-phase secondary"),
    ("errors/split_switch", r"LoadBreakSwitch 'sw_sw': a LoadBreakSwitch on a split-phase secondary"),
])
def test_raises(case, message):
    with pytest.raises(ValueError, match=message):
        DistopfExporter().to_model(load_atom(case), name_source="name")


def test_a_triplex_line_off_any_secondary_raises():
    line = schema.BranchRecord(fb=2, tb=3, from_name="n1", to_name="x", name="tpx", branch_type="triplex_line", status="CLOSED",
                               phases="s1s2")
    with pytest.raises(ValueError, match="triplex_line 'tpx': its from-bus 'n1' is on no centre tap's secondary"):
        set_primary_phases([line])


@pytest.mark.parametrize(("case", "tolerance"), [("split/service", 1e-5), ("split/pv", 3e-4)])
def test_fbs_matches_opendss(case, tolerance, tmp_path):
    """Within 1e-5 with no core (measured 1e-6). split/pv's CT5 core is 3e-4 off (measured 1.9e-4): OpenDSS's core
    current flows through the primary's leakage impedance, while DistOPF's g_sh/b_sh sit at the from-bus (D3)."""
    cim_to_distopf(load_atom(case), tmp_path, name_source="name")
    assert_fbs_matches_opendss(tmp_path, ATOMS / f"{case}.dss", tolerance=tolerance)


@pytest.mark.parametrize(("case", "expected"), [
    # upstream's converter writes any load on hot nodes 1 and 2 as s1s2 (240 V); a 2-phase wye load is two legs to
    # neutral (the DSS importer's rule, and OpenDSS's: FBS on ours matches OpenDSS within 1e-6)
    ("split/service", {("bus_data", "house", f"{power}l_{leg}") for power in "pq" for leg in ("s1", "s2", "s1s2")}),
    # upstream names a gen_data row after its first device, ours after its bus (D5)
    ("split/pv", {("gen_data", "sa", "name")}),
])
def test_matches_upstreams_converter(case, expected, tmp_path):
    dss_importer = pytest.importorskip("distopf.dss_importer", reason="DistOPF is not installed (root dev group)")
    upstream, ours = tmp_path / "upstream", tmp_path / "ours"
    dss_importer.DSSToCSVConverter(str(ATOMS / f"{case}.dss"), s_base=S_BASE).to_csv(str(upstream))
    cim_to_distopf(load_atom(case), ours, name_source="name")
    assert differences(read_case(upstream), read_case(ours)) == expected
