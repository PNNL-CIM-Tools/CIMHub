"""DistOPF's FBS on an export against OpenDSS's own solve of the deck the atom was generated from (D4, D5).

Both are optional (the root dev group): each check skips, with a message, when its package is missing.
"""
from __future__ import annotations

import warnings
from pathlib import Path

import pytest


def opendss_voltages(deck: Path) -> dict[str, dict[str, float]]:
    """Bus name -> phase letter -> pu magnitude, from OpenDSS solving ``deck``."""
    dss = pytest.importorskip("opendssdirect", reason="OpenDSS is not installed (DistOPF depends on it)")
    dss.Text.Command(f"redirect {deck.resolve()}")
    dss.Text.Command("solve")
    voltages = {}
    for bus in dss.Circuit.AllBusNames():
        dss.Circuit.SetActiveBus(bus)
        voltages[bus] = dict(zip(["abc"[node - 1] for node in dss.Bus.Nodes()], dss.Bus.puVmagAngle()[0::2]))
    return voltages


def assert_fbs_matches_opendss(case_dir: Path, deck: Path, tolerance: float) -> None:
    """FBS on the case CSVs in ``case_dir`` gives OpenDSS's voltages on ``deck`` within ``tolerance`` pu."""
    distopf = pytest.importorskip("distopf", reason="DistOPF is not installed (it is in the root dev group: uv sync)")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        distopf_case = distopf.create_case(data_path=case_dir)
    voltages = distopf_case.run_fbs().voltages.set_index("name")
    for name, phases in opendss_voltages(deck).items():
        for letter, magnitude in phases.items():
            assert voltages.loc[name, letter] == pytest.approx(magnitude, abs=tolerance), f"{name}.{letter}"
