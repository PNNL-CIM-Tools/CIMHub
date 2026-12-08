"""D3 export (EXPORT_MAPPING.md D3): transformers and regulators, from the CIM of the atoms in ``atoms/`` (see its
README) to DistOPF branch and reg_data records and CSVs.

Expected values are worked from the DSS decks the atoms were generated from, on s_base = 1 MVA per phase: a
3-phase unit's pu is on 3 MVA, a 1-phase unit's on 1 MVA, each moved to the to-bus's base by (rated / bus)**2.
"""
from __future__ import annotations

import math
import warnings
from pathlib import Path

import cimtables
import pytest

from cimhub_core.cimtbl_testing import assert_text_matches_golden, cim_scope
from cimhub_distopf.exporter.cim_to_distopf import DistopfExporter, cim_to_distopf
from cimhub_distopf.schema import distopf_schema as schema

ATOMS = Path(__file__).parent / "atoms"
CASES = ["transformer/xfm1", "transformer/sub", "transformer/bank", "regulator/ieee13", "regulator/ganged"]
REGULATED = ["regulator/ieee13", "regulator/ganged"]
SYSTEM_VA = 3e6  # 3 * s_base


@pytest.fixture(autouse=True)
def _cim_scope():
    with cim_scope():
        yield


def load_atom(case: str):
    return cimtables.load_model(ATOMS / case / f"{Path(case).name}.cimtbl")


def export(case: str, **options) -> dict:
    """``{(record class, name or tb): record}`` of the atom's export, named by CIM ``name``."""
    model = DistopfExporter().to_model(load_atom(case), name_source="name", **options)
    records = {}
    for record in model.iter_all():
        key = record.tb if isinstance(record, schema.RegulatorRecord) else record.name
        records[(type(record), key)] = record
    return records


def branch(records: dict, name: str) -> schema.BranchRecord:
    return records[(schema.BranchRecord, name)]


def regulator(records: dict, tb: int) -> schema.RegulatorRecord:
    return records[(schema.RegulatorRecord, tb)]


@pytest.mark.parametrize("case", CASES)
def test_export_matches_golden(case, tmp_path):
    cim_to_distopf(load_atom(case), tmp_path, name_source="name")
    table, name = case.split("/")
    expected = ["branch_data.csv", "bus_data.csv", *(["reg_data.csv"] if case in REGULATED else [])]
    assert sorted(path.name for path in tmp_path.iterdir()) == expected
    for written in sorted(tmp_path.iterdir()):
        assert_text_matches_golden(written.read_text(), ATOMS / table / "export" / name / written.name)


def test_three_phase_transformer_is_diagonal_on_the_system_base():
    xfm1 = branch(export("transformer/xfm1"), "xfm1")  # 500 kVA, %r 0.55 each, XHL 2, %noloadloss 0.2, %imag 1
    scale = SYSTEM_VA / 500e3
    assert (str(xfm1.branch_type), xfm1.fb, xfm1.tb, xfm1.phases) == ("transformer", 2, 3, "abc")
    assert (xfm1.r_aa, xfm1.r_cc) == pytest.approx((2 * 0.0055 * scale,) * 2)  # 0.066
    assert xfm1.x_bb == pytest.approx(0.02 * scale)  # 0.12
    assert (xfm1.r_ab, xfm1.x_ac, xfm1.b_a) == (0.0, 0.0, None)
    assert xfm1.g_sh_a == pytest.approx(0.002 / scale)
    assert xfm1.b_sh_c == pytest.approx(0.01 / scale)  # CIM's b is -1.0 %; b_sh = -b, positive: inductive
    assert xfm1.v_ln_base == pytest.approx(480 / math.sqrt(3))
    assert xfm1.z_base == pytest.approx(480**2 / SYSTEM_VA)


def test_delta_primary_is_written_per_phase():
    sub = branch(export("transformer/sub"), "sub")  # D-Yg 115/4.16 kV, 5000 kVA, XHL 8, %r 0.5 each
    scale = SYSTEM_VA / 5000e3
    assert (sub.r_aa, sub.x_aa) == pytest.approx((0.01 * scale, 0.08 * scale))
    assert (sub.g_sh_a, sub.b_sh_a) == (None, None)
    assert sub.v_ln_base == pytest.approx(4160 / math.sqrt(3))


def test_single_phase_transformers_on_disjoint_phases_are_one_row():
    bank = branch(export("transformer/bank"), "t1+t2")  # t1 on a, t2 on b, 2.4018/0.2771 kV, 50 kVA, xhl 2, %rs 0.5
    rebase = (277.1 / (480 / math.sqrt(3))) ** 2
    scale = 1e6 / 50e3
    assert bank.phases == "ab"
    assert (bank.r_aa, bank.r_bb) == pytest.approx((0.01 * scale * rebase,) * 2)
    assert bank.x_aa == pytest.approx(0.02 * scale * rebase)
    assert bank.r_cc == 0.0
    from_rebase = (4160 / math.sqrt(3) / 2401.8) ** 2
    assert (bank.g_sh_a, bank.b_sh_a) == (None, None)  # only t2 has a core
    assert bank.g_sh_b == pytest.approx(0.004 / scale * from_rebase)  # tank noLoadLoss 0.2 kW on 50 kVA
    assert bank.b_sh_b == pytest.approx(0.02 / scale * from_rebase)  # pmc 2.0


def test_single_phase_regulators_merge_into_one_row():
    records = export("regulator/ieee13")  # 1666 kVA, 2.4 kV coils, mesh r and x 0.01 % each
    merged = branch(records, "reg1+reg2+reg3")
    impedance = 0.0001 * 1e6 / 1666e3 * (2400 / (4160 / math.sqrt(3))) ** 2
    assert (str(merged.branch_type), merged.phases) == ("transformer", "abc")
    assert (merged.r_aa, merged.x_bb, merged.r_cc) == pytest.approx((impedance,) * 3)
    assert merged.v_ln_base == pytest.approx(4160 / math.sqrt(3))
    taps = regulator(records, merged.tb)
    assert (taps.fb, taps.from_name, taps.to_name, taps.phases) == (merged.fb, "n1", "n2", "abc")
    assert (taps.tap_a, taps.tap_b, taps.tap_c) == (10, 8, 11)
    assert (taps.ratio_min, taps.ratio_max, taps.num_taps) == pytest.approx((0.9, 1.1, 32))


def test_ganged_regulator_has_one_tap_on_every_phase():
    records = export("regulator/ganged")  # 5000 kVA, 4.16 kV, tap 1.025
    reg = branch(records, "reg")
    assert reg.r_aa == pytest.approx(0.0001 * SYSTEM_VA / 5000e3)
    taps = regulator(records, reg.tb)
    assert (taps.tap_a, taps.tap_b, taps.tap_c, taps.phases) == (4, 4, 4, "abc")


def test_switch_state_normal_reads_the_normal_tap_position():
    with pytest.raises(ValueError, match=r"normalStep is unset, the tap position switch_state='normal' reads"):
        export("regulator/ieee13", switch_state="normal")  # the DSS importer writes step only


@pytest.mark.parametrize(("case", "message"), [
    ("errors/three_winding", "has 3 windings; a DistOPF branch has two ends"),
    ("errors/off_nominal", "rated ratio 4160/460 V is not the base-voltage ratio 4160/480 V"),
    ("errors/line_to_line_coil", "has a winding on two phases"),
    ("errors/tap_from_end", "is on the end at the from-bus"),
    ("errors/bank_num_taps", r"phase b's tap range \(0.9-1.1, 16 taps\) differs from phase a's"),
    ("errors/single_phase_system", "is not the base-voltage ratio"),
])
def test_raises(case, message):
    with pytest.raises(ValueError, match=message):
        DistopfExporter().to_model(load_atom(case))


def solve(case: str, tmp_path):
    distopf = pytest.importorskip("distopf", reason="DistOPF is not installed (it is in the root dev group: uv sync)")
    cim_to_distopf(load_atom(case), tmp_path, name_source="name")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        distopf_case = distopf.create_case(data_path=tmp_path)
    return distopf_case, distopf_case.run_fbs().voltages.set_index("name")


@pytest.mark.parametrize("case", CASES)
def test_distopf_reads_and_solves_the_export(case, tmp_path):
    distopf_case, voltages = solve(case, tmp_path)
    buses = distopf_case.bus_data.set_index("name")
    assert voltages.loc["sourcebus", "a"] == pytest.approx(buses.loc["sourcebus", "v_a"])
    for name, phases in buses.phases.items():  # a phase the bus doesn't carry is NaN
        assert voltages.loc[name, list(phases)].between(0.9, 1.1).all(), name


def test_fbs_applies_the_regulator_taps(tmp_path):
    _, voltages = solve("regulator/ieee13", tmp_path)
    boost = voltages.loc["n2", ["a", "b", "c"]] / voltages.loc["n1", ["a", "b", "c"]]
    expected = [1 + tap * 0.2 / 32 for tap in (10, 8, 11)]  # no load, so no drop
    assert boost.tolist() == pytest.approx(expected, rel=1e-4)
