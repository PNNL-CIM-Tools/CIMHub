"""D8 parity (EXPORT_MAPPING.md D8): the IEEE13 export (``atoms/feeder/ieee13``, the public deck at its published
taps, D6-3) compared table by table with upstream's converter on the same deck and with upstream's built-in
``cases/csv/ieee13``.

Each expected difference is listed cell by cell (D8-1), with its cause, so a new difference fails and so does one
that goes away. Rows are matched by bus name (``parity.py``).
"""
from __future__ import annotations

from pathlib import Path

import cimtables
import pandas as pd
import pytest
from fbs_check import fbs_voltages
from parity import differences, read_case

from cimhub_core.cimtbl_testing import cim_scope
from cimhub_distopf.exporter.cim_to_distopf import cim_to_distopf

ATOMS = Path(__file__).parent / "atoms"
REGULATOR, SWITCH, SUB, XFM1 = ("650", "rg60"), ("671", "692"), ("sourcebus", "650"), ("633", "634")


def diagonal(pair: tuple, quantities: str) -> set[tuple]:
    """The branch's r_aa, r_bb, r_cc (and x_..) cells."""
    return {("branch_data", pair, f"{quantity}_{letter}{letter}") for quantity in quantities for letter in "abc"}


def cells(table: str, row, *columns: str) -> set[tuple]:
    return {(table, row, column) for column in columns}


#: CIM names verbatim (D2); upstream lowercases them and joins a bank's names
NAMES = {("branch_data", pair, "name") for pair in (SUB, REGULATOR, XFM1)}
#: the switch: D2-2's 1 mOhm, where upstream has the deck's r1 times the switch length (1e-7 Ohm)
SWITCH_R = diagonal(SWITCH, "r")
#: D4: CIM gives a load no rated voltage, so no (bus base / kV) ** cvr rescale of 611 (constant I) and 652 (constant Z)
RATED_KV = cells("bus_data", "611", "pl_c", "ql_c") | cells("bus_data", "652", "pl_a", "ql_a")

CONVERTER = {
    # upstream's bug (plan §6): each 1-phase unit is eye(3) * r, x * tap², summed over the bank, so 3.374 x on every phase
    *diagonal(REGULATOR, "rx"),
    *SWITCH_R, *RATED_KV, *NAMES,
}

#: columns the built-in case fills differently on every row, left out of that comparison: its coordinates (ours are
#: blank, D2-3) and a blank status on every branch but the switch (DistOPF reads blank as closed)
BUILTIN_SKIPPED = ["latitude", "longitude", "status"]
#: its constant-power loads are what OpenDSS's solve drew, up to 1.5e-4 off the nameplate
BUILTIN_LOAD_REL = {f"{power}l_{letter}": 2e-4 for power in "pq" for letter in "abc"}
BUILTIN = {
    # hand-set in the built-in case: Sub at 8.79e-4 + j1.60e-3 (the deck's, and ours, 6e-6 + j4.8e-5) and the bank at
    # 2.64e-3 + j4.79e-3
    *diagonal(SUB, "rx"), *diagonal(REGULATOR, "rx"),
    *SWITCH_R, *NAMES,
    # the delta loads: split by the solved phase currents in the built-in case, evenly in ours (D4-1)
    *cells("bus_data", "671", "pl_a", "pl_b", "pl_c", "ql_a", "ql_b", "ql_c"),
    *cells("bus_data", "646", "pl_b", "pl_c", "ql_b", "ql_c"),
    *cells("bus_data", "692", "pl_a", "pl_c", "ql_a", "ql_c"),
    # the voltage-dependent loads: the power at the solved voltage with cvr 0 in the built-in case, ours the nameplate
    # with cvr (D4)
    *RATED_KV,
    *{("bus_data", bus, column) for bus in ("611", "646", "652", "692") for column in ("cvr_p", "cvr_q")},
    # 100 kvar at its 2.4 kV rating in the built-in case; ours at the bus base (D6, as upstream's converter)
    ("cap_data", "611", "q_c"),
    # taps 9, 6, 9 where OpenDSS's RegControls stopped on upstream's deck; ours the published 10, 8, 11 (D6-3)
    *cells("reg_data", REGULATOR, "tap_a", "tap_b", "tap_c"),
    # reg_data rows for Sub and XFM1 at ratio 1, in the built-in case only
    ("reg_data", SUB, "row"), ("reg_data", XFM1, "row"),
}


@pytest.fixture(scope="module")
def ours(tmp_path_factory) -> Path:
    directory = tmp_path_factory.mktemp("ours")
    with cim_scope():
        network = cimtables.load_model(ATOMS / "feeder" / "ieee13" / "ieee13.cimtbl")
        cim_to_distopf(network, directory, name_source="name")
    return directory


@pytest.fixture(scope="module")
def upstreams(tmp_path_factory) -> Path:
    """Upstream's converter on the same deck."""
    dss_importer = pytest.importorskip("distopf.dss_importer", reason="DistOPF is not installed (root dev group)")
    directory = tmp_path_factory.mktemp("upstream")
    dss_importer.DSSToCSVConverter(str(ATOMS / "feeder" / "ieee13.dss"), s_base=1e6).to_csv(str(directory))
    return directory


def test_matches_upstreams_converter(ours, upstreams):
    found = differences(read_case(upstreams), read_case(ours))
    assert sorted(found, key=str) == sorted(CONVERTER, key=str)


def test_fbs_matches_upstreams_converter(ours, upstreams):
    """3.3e-4 at most; swapping upstream's values for the listed ones into our case makes the two solutions equal."""
    gap = (fbs_voltages(ours) - fbs_voltages(upstreams)).abs()
    assert gap.max().max() < 5e-4


def test_matches_builtin_case(ours):
    distopf = pytest.importorskip("distopf", reason="DistOPF is not installed (root dev group)")
    builtin = read_case(Path(distopf.CASES_DIR) / "csv" / "ieee13")
    builtin = {table: rows.drop(columns=BUILTIN_SKIPPED, errors="ignore") for table, rows in builtin.items()}
    found = differences(builtin, read_case(ours), rel_by_column=BUILTIN_LOAD_REL)
    assert sorted(found, key=str) == sorted(BUILTIN, key=str)


def write_case(directory: Path, buses: list[dict], branches: list[dict]) -> Path:
    directory.mkdir()
    pd.DataFrame(buses).to_csv(directory / "bus_data.csv", index=False)
    pd.DataFrame(branches).to_csv(directory / "branch_data.csv", index=False)
    return directory


def test_rows_match_by_name_phases_by_letter_and_blank_is_zero(tmp_path):
    first = write_case(tmp_path / "first", [{"id": 1, "name": "s", "pl_a": 0.0}, {"id": 2, "name": "n", "pl_a": 0.5}],
                       [{"fb": 1, "tb": 2, "r_aa": 0.1, "phases": "cb"}])
    second = write_case(tmp_path / "second", [{"id": 2, "name": "s", "pl_a": None}, {"id": 1, "name": "n", "pl_a": 0.5}],
                        [{"fb": 2, "tb": 1, "r_aa": 0.1, "phases": "bc"}])
    assert differences(read_case(first), read_case(second)) == set()


def test_a_differing_value_and_a_row_one_case_lacks(tmp_path):
    first = write_case(tmp_path / "first", [{"id": 1, "name": "s"}, {"id": 2, "name": "n"}],
                       [{"fb": 1, "tb": 2, "r_aa": 0.1}])
    second = write_case(tmp_path / "second", [{"id": 1, "name": "s"}, {"id": 2, "name": "n"}, {"id": 3, "name": "m"}],
                        [{"fb": 1, "tb": 2, "r_aa": 0.1 * (1 + 1e-6)}, {"fb": 2, "tb": 3, "r_aa": 0.1}])
    assert differences(read_case(first), read_case(second)) == {
        ("branch_data", ("s", "n"), "r_aa"), ("branch_data", ("n", "m"), "row"), ("bus_data", "m", "row")}
    assert differences(read_case(first), read_case(second), rel_by_column={"r_aa": 1e-5}) == {
        ("branch_data", ("n", "m"), "row"), ("bus_data", "m", "row")}
