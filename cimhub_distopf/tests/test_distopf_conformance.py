"""Written cases load in DistOPF itself: create_case reads them, its validators pass, and FBS solves them.

DistOPF is a test-only dependency in the root ``dev`` group, pinned to the develop commit the schema follows.
Without it (a bare install) these tests skip.
"""
import warnings
from pathlib import Path

import pytest

from cimhub_distopf.distopf_writer import DistopfWriter

distopf = pytest.importorskip("distopf", reason="DistOPF is not installed (it is in the root dev group: uv sync)")


@pytest.fixture
def written_case(small_case, tmp_path) -> Path:
    DistopfWriter().write(small_case, tmp_path)
    return tmp_path


def test_create_case_reads_and_validates_without_warnings(written_case):
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # e.g. "gen_shape missing", which the writer must prevent
        case = distopf.create_case(data_path=written_case)
    assert list(case.bus_data.name) == ["sourcebus", "n2", "n3"]
    assert list(case.branch_data.tb) == [2, 3]
    assert list(case.gen_data.id) == [3]
    assert list(case.bat_data.id) == [2]
    assert list(case.cap_data.id) == [3]
    assert list(case.schedules.columns) == ["time", "PV", "default"]


def test_blank_cells_read_as_missing_not_zero(written_case):
    case = distopf.create_case(data_path=written_case)
    generator = case.gen_data.iloc[0]
    assert generator.isna()["q_a_max"] and generator.isna()["q_a_min"]  # no Q limit, not a 0 clamp
    assert generator["control_variable"] == ""  # fixed P and Q
    assert case.branch_data.isna()["s_a_max"].all()


def test_regulator_ratio_is_derived_from_the_tap(written_case):
    case = distopf.create_case(data_path=written_case)
    regulator = case.reg_data.iloc[0]
    assert regulator["ratio_a"] == pytest.approx(1 + 2 * (1.1 - 0.9) / 32)


def test_fbs_solves_the_case(written_case):
    result = distopf.create_case(data_path=written_case).run_fbs()
    voltages = result.voltages.set_index("name")[["a", "b", "c"]]
    assert voltages.loc["sourcebus"].tolist() == pytest.approx([1.0, 1.0, 1.0])
    assert (voltages.loc["n2"] < 1.0).all()  # drop along the loaded line
    assert (voltages.loc["n3"] > voltages.loc["n2"]).all()  # the regulator's +2 taps (1.0125 ratio) boost bus 3
