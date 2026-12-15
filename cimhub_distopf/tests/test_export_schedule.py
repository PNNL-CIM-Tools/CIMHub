"""D7 export (EXPORT_MAPPING.md D7): schedules, from the CIM of the atoms in ``atoms/schedule/`` (see its README) and
their time points (the importer's Parquet tables beside each master, D7-4) to schedules.csv and gen_shape.

Expected values are worked from the DSS decks the atoms were generated from, in pu of s_base = 1 MVA per phase.
"""
from __future__ import annotations

import logging
from pathlib import Path

import cimtables
import pytest
from fbs_check import assert_fbs_matches_opendss

from cimhub_core.cimtbl_testing import assert_text_matches_golden, cim_scope
from cimhub_core.time_points import read_time_points
from cimhub_distopf.distopf_writer import SCHEDULES_FILE
from cimhub_distopf.exporter.cim_to_distopf import DistopfExporter, cim_to_distopf
from cimhub_distopf.schema import distopf_schema as schema

ATOMS = Path(__file__).parent / "atoms"
CASES = ["schedule/groups", "schedule/der", "schedule/battery"]
S_BASE = 1e6  # VA per phase
STEPS = 4  # every shape in the decks: 4 hourly points
WARNING = "are not exported"


@pytest.fixture(autouse=True)
def _cim_scope():
    with cim_scope():
        yield


def load_atom(case: str):
    """The atom's network and its time points."""
    master = ATOMS / case / f"{Path(case).name}.cimtbl"
    network = cimtables.load_model(master)
    return network, read_time_points(master, network)


def export(case: str, with_points: bool = True) -> dict:
    """Record class -> its records by name."""
    network, time_points = load_atom(case)
    model = DistopfExporter(time_points if with_points else None).to_model(network, name_source="name")
    return {cls: {record.name: record for record in model.list_by_class(cls)}
            for cls in (schema.GeneratorRecord, schema.BatteryRecord, schema.ScheduleColumn)}


def columns(records: dict) -> dict[str, list[float]]:
    return {name: column.values for name, column in records[schema.ScheduleColumn].items()}


@pytest.mark.parametrize("case", CASES)
def test_export_matches_golden(case, tmp_path):
    network, time_points = load_atom(case)
    cim_to_distopf(network, tmp_path, time_points=time_points, name_source="name")
    table, name = case.split("/")
    for written in sorted(tmp_path.iterdir()):
        assert_text_matches_golden(written.read_text(), ATOMS / table / "export" / name / written.name)


def test_a_group_is_one_column_or_p_and_q():
    found = columns(export("schedule/groups"))
    assert found == {
        "residential": pytest.approx([0.5, 0.8, 1.0, 0.7]),  # mult only: p and q follow it
        "commercial.p": pytest.approx([0.6, 1.0, 0.9, 0.4]),  # mult
        "commercial.q": pytest.approx([0.3, 0.9, 1.0, 0.2]),  # qmult
    }


def test_a_generator_row_is_its_peak_and_a_multiplier():
    records = export("schedule/der")
    n1, n2 = records[schema.GeneratorRecord]["n1"], records[schema.GeneratorRecord]["n2"]
    # n1: pv1, 500 kW x solar [0.1 0.6 0.9 0.3]; peak 450 kW, not the 500 kW snapshot (D7-1)
    assert (n1.gen_shape, [n1.p_a, n1.p_b, n1.p_c]) == ("n1_gen", pytest.approx([450e3 / 3 / S_BASE] * 3))
    # n2: g1, 300 kW x gshape [1.0 0.5 0.8 0.2], and pv2's 60 kW held; peak 360 kW
    n2_total = [300 * mult + 60 for mult in (1.0, 0.5, 0.8, 0.2)]
    assert (n2.gen_shape, [n2.p_a, n2.p_b, n2.p_c]) == ("n2_gen", pytest.approx([360e3 / 3 / S_BASE] * 3))
    assert [n1.q_a, n2.q_a] == [0, 0]  # pf 1 and kvar 0: q points all 0
    assert columns(records) == {
        "n1_gen": pytest.approx([mult / 0.9 for mult in (0.1, 0.6, 0.9, 0.3)]),
        "n2_gen": pytest.approx([total / 360 for total in n2_total]),
        "residential": pytest.approx([0.5, 0.8, 1.0, 0.7]),
    }


def test_a_battery_schedule_is_dropped_with_a_warning(caplog):
    """D7-3: bat_data has no shape; its row is the one written without time points."""
    with caplog.at_level(logging.WARNING):
        records = export("schedule/battery")
    assert "PowerElectronicsConnection 'storage_b1'" in caplog.text and WARNING in caplog.text
    assert records[schema.ScheduleColumn] == {}
    assert records[schema.BatteryRecord] == export("schedule/battery", with_points=False)[schema.BatteryRecord]


def test_without_time_points_no_schedule_is_written(caplog, tmp_path):
    """The D5 snapshot and a blank gen_shape, and one WARNING naming the schedules."""
    with caplog.at_level(logging.WARNING):
        records = export("schedule/der", with_points=False)
    assert records[schema.ScheduleColumn] == {}
    n1 = records[schema.GeneratorRecord]["n1"]
    assert (n1.gen_shape, n1.p_a) == (None, pytest.approx(500e3 / 3 / S_BASE))
    dropped = ["ConformLoadGroup 'lg_residential'", "PowerElectronicsConnection 'pv_pv1'",
               "SynchronousMachine 'gen_g1'"]
    assert all(name in caplog.text for name in dropped), caplog.text
    cim_to_distopf(load_atom("schedule/der")[0], tmp_path, name_source="name")
    assert not (tmp_path / SCHEDULES_FILE).exists()


@pytest.mark.parametrize(("case", "message"), [
    ("errors/schedule_steps", r"schedules cover different steps \(start, step, points\): "
                              r"\{\"ConformLoadSchedule 'ls_residential'\": '2020-01-01T01:00:00\+00:00, 3600.0 s, 4', "
                              r"\"gen_data 'n1'\": '2020-01-01T00:30:00\+00:00, 1800.0 s, 4'\}"),
    ("errors/schedule_pf", r"EnergyConnectionSchedule 'pv_pv1_yearly': q varies over its points"),
    ("errors/schedule_phases", r"gen_data 'n1': its phases \['a', 'b', 'c'\] follow different multipliers"),
    ("errors/schedule_reserved", r"schedule columns \['price'\]: DistOPF reads"),
])
def test_raises(case, message):
    network, time_points = load_atom(case)
    with pytest.raises(ValueError, match=message):
        DistopfExporter(time_points).to_model(network, name_source="name")


@pytest.mark.parametrize("case", ["schedule/groups", "schedule/der"])
def test_fbs_matches_opendss_yearly(case, tmp_path):
    """FBS over the 4 steps of schedules.csv (``create_case(n_steps=4, delta_t=1)``, warnings as errors) gives
    OpenDSS's voltages at each hour of a yearly run of the deck: every load and DER here is constant P and Q."""
    network, time_points = load_atom(case)
    cim_to_distopf(network, tmp_path, time_points=time_points, name_source="name")
    assert_fbs_matches_opendss(tmp_path, ATOMS / f"{case}.dss", tolerance=1e-5, steps=STEPS)
