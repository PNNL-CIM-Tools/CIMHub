"""The whole IEEE13 feeder (the D2-1 exit, moved to D6): ``atoms/feeder/ieee13`` is the public IEEE13 deck with its
published taps (D6-3; see the atoms README). Its CIM exports, loads in DistOPF with warnings as errors (upstream's
``CaseValidator``) and solves in FBS.
"""
from __future__ import annotations

from pathlib import Path

import cimtables
import pytest
from fbs_check import assert_fbs_matches_opendss

from cimhub_core.cimtbl_testing import assert_text_matches_golden, cim_scope
from cimhub_distopf.exporter.cim_to_distopf import cim_to_distopf

ATOMS = Path(__file__).parent / "atoms"


@pytest.fixture(autouse=True)
def _cim_scope():
    with cim_scope():
        yield


@pytest.fixture
def exported(tmp_path) -> Path:
    cim_to_distopf(cimtables.load_model(ATOMS / "feeder" / "ieee13" / "ieee13.cimtbl"), tmp_path, name_source="name")
    return tmp_path


def test_export_matches_golden(exported):
    written = sorted(path.name for path in exported.iterdir())
    assert written == ["branch_data.csv", "bus_data.csv", "cap_data.csv", "reg_data.csv"]  # no DER: no gen or bat
    for name in written:
        assert_text_matches_golden((exported / name).read_text(), ATOMS / "feeder" / "export" / "ieee13" / name)


def test_fbs_matches_opendss(exported):
    """Within 5e-3 pu: upstream's own converter on this deck is 3.7e-3 off OpenDSS, from DistOPF's model (D6-3)."""
    assert_fbs_matches_opendss(exported, ATOMS / "feeder" / "ieee13.dss", tolerance=5e-3)
