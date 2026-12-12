"""DistOPF's FBS on an export (``fbs_voltages``), and against OpenDSS's own solve of the deck the atom was generated
from (D4, D5), at a snapshot or over the steps of a yearly run (D7).

Both are optional (the root dev group): each check skips, with a message, when its package is missing.
"""
from __future__ import annotations

import warnings
from pathlib import Path

import pytest


def bus_voltages(dss) -> dict[str, dict[str, float]]:
    """Bus name -> phase letter -> pu magnitude, of OpenDSS's last solve."""
    voltages = {}
    for bus in dss.Circuit.AllBusNames():
        dss.Circuit.SetActiveBus(bus)
        voltages[bus] = dict(zip(["abc"[node - 1] for node in dss.Bus.Nodes()], dss.Bus.puVmagAngle()[0::2]))
    return voltages


def opendss_voltages(deck: Path, steps: int | None = None) -> list[dict[str, dict[str, float]]]:
    """OpenDSS's bus voltages on ``deck``: one snapshot solve, or each of ``steps`` 1 h steps in yearly mode (a
    shape's first point is in force at the first)."""
    dss = pytest.importorskip("opendssdirect", reason="OpenDSS is not installed (DistOPF depends on it)")
    dss.Text.Command(f"redirect {deck.resolve()}")
    if steps is None:
        dss.Text.Command("solve")
        return [bus_voltages(dss)]
    dss.Text.Command("set mode=yearly stepsize=1h number=1 controlmode=off")
    solved = []
    for _ in range(steps):
        dss.Solution.Solve()
        solved.append(bus_voltages(dss))
    return solved


def fbs_voltages(case_dir: Path, steps: int = 1):
    """FBS's pu voltage magnitudes on the case CSVs in ``case_dir`` (loaded with warnings as errors), indexed by
    (step, bus name), one column per phase letter; ``steps`` 1 h steps of schedules.csv."""
    distopf = pytest.importorskip("distopf", reason="DistOPF is not installed (it is in the root dev group: uv sync)")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        distopf_case = distopf.create_case(data_path=case_dir, n_steps=steps, delta_t=1)
    return distopf_case.run_fbs().voltages.set_index(["t", "name"])[list("abc")]


def assert_fbs_matches_opendss(case_dir: Path, deck: Path, tolerance: float, steps: int | None = None) -> None:
    """FBS on the case CSVs in ``case_dir`` gives OpenDSS's voltages on ``deck`` within ``tolerance`` pu: at the
    snapshot, or at each of ``steps`` 1 h steps of schedules.csv against a yearly run."""
    voltages = fbs_voltages(case_dir, steps or 1)
    for step, solved in enumerate(opendss_voltages(deck, steps)):
        for name, phases in solved.items():
            for letter, magnitude in phases.items():
                assert voltages.loc[(step, name), letter] == pytest.approx(magnitude, abs=tolerance), \
                    f"step {step}: {name}.{letter}"
