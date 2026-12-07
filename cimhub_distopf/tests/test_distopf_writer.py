"""DistopfWriter: records in, case CSV text out (exact text; no DistOPF needed)."""
import pytest

from cimhub_core import GraphModel
from cimhub_core.base import FormatWriter
from cimhub_distopf.distopf_writer import TABLES, DistopfWriter, columns, format_value
from cimhub_distopf.schema import distopf_schema as schema


def test_is_a_format_writer():
    assert issubclass(DistopfWriter, FormatWriter)


def test_branch_row_leaves_unset_columns_blank():
    """Unset columns are blank, except the impedance entries, which default to 0.0 (the schema's ifabsent)."""
    record = schema.BranchRecord(fb=1, tb=2, branch_type="switch", name="sw1", status="OPEN", phases="ab",
                                 r_aa=0.5, from_name="a", to_name="b")
    cells = DistopfWriter().serialize(record).split(",")
    row = dict(zip([native for _, native in columns(schema.BranchRecord)], cells))
    assert len(cells) == len(columns(schema.BranchRecord))
    impedance = {f"{kind}_{pair}": "0.0" for kind in "rx"
                 for pair in ("aa", "ab", "ac", "bb", "bc", "cc", "s1s1", "s1s2", "s2s2")}
    assert {key: value for key, value in row.items() if value} == {
        **impedance, "fb": "1", "tb": "2", "from_name": "a", "to_name": "b", "r_aa": "0.5", "type": "switch",
        "name": "sw1", "status": "OPEN", "phases": "ab",
    }


@pytest.mark.parametrize(("value", "text"), [
    (None, ""), (0.0, "0.0"), (-0.0, "0.0"), (1e-05, "1e-05"), (0.1 + 0.2, "0.30000000000000004"), (3, "3"),
    (True, "True"), (False, "False"), ("abc", "abc"),
])
def test_format_value(value, text):
    assert format_value(value) == text


def test_a_name_with_a_comma_is_quoted():
    record = schema.CapacitorRecord(id=4, name="bus,4", q_a=0.1, phases="a")
    assert DistopfWriter().serialize(record) == '4,"bus,4",0.1,0.0,0.0,a,0.0,0.0'


def test_write_files_and_headers(small_case, tmp_path):
    DistopfWriter().write(small_case, tmp_path)
    written = sorted(path.name for path in tmp_path.iterdir())
    assert written == ["bat_data.csv", "branch_data.csv", "bus_data.csv", "cap_data.csv", "gen_data.csv",
                       "reg_data.csv", "schedules.csv"]
    for record_class, (file_name, _) in TABLES.items():
        header = (tmp_path / file_name).read_text().splitlines()[0]
        assert header == ",".join(native for _, native in columns(record_class))


def test_optional_tables_are_not_written_when_empty(small_case, tmp_path):
    model = GraphModel.from_objects(
        record for record in small_case.iter_all() if isinstance(record, (schema.BusRecord, schema.BranchRecord))
    )
    DistopfWriter().write(model, tmp_path)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["branch_data.csv", "bus_data.csv"]


def test_rows_are_sorted_as_distopf_reads_them(tmp_path, small_case):
    model = GraphModel.from_objects(small_case.iter_all())
    model.add_to_graph(schema.BranchRecord(fb=1, tb=4, branch_type="switch", name="a_switch", status="OPEN",
                                           phases="abc"))
    DistopfWriter().write(model, tmp_path)
    rows = (tmp_path / "branch_data.csv").read_text().splitlines()[1:]
    assert [row.split(",")[1] for row in rows] == ["2", "3", "4"]  # by tb, not by name


def test_schedules_are_written_by_column(small_case, tmp_path):
    DistopfWriter().write(small_case, tmp_path)
    assert (tmp_path / "schedules.csv").read_text() == "time,PV,default\n0,0.5,1.0\n1,0.6,0.9\n"


def test_schedule_columns_of_different_lengths_raise(small_case, tmp_path):
    small_case.add_to_graph(schema.ScheduleColumn(name="price", values=[70.0]))
    with pytest.raises(ValueError, match="different lengths"):
        DistopfWriter().write(small_case, tmp_path)


def test_a_schedule_column_named_time_raises(small_case, tmp_path):
    model = GraphModel.from_objects(
        record for record in small_case.iter_all() if not isinstance(record, schema.ScheduleColumn)
    )
    model.add_to_graph(schema.ScheduleColumn(name="time", values=[0.0, 1.0]))
    with pytest.raises(ValueError, match="'time'"):
        DistopfWriter().write(model, tmp_path)


@pytest.mark.parametrize("missing", [schema.BusRecord, schema.BranchRecord])
def test_a_case_without_buses_or_branches_raises(small_case, tmp_path, missing):
    model = GraphModel.from_objects(record for record in small_case.iter_all() if not isinstance(record, missing))
    with pytest.raises(ValueError, match=missing.__name__):
        DistopfWriter().write(model, tmp_path)


def test_a_foreign_record_raises(small_case, tmp_path):
    small_case.graph[dict]["x"] = {}
    with pytest.raises(TypeError, match="not DistOPF records"):
        DistopfWriter().write(small_case, tmp_path)


def test_serialize_rejects_a_schedule_column():
    with pytest.raises(TypeError, match="schedules are written by write"):
        DistopfWriter().serialize(schema.ScheduleColumn(name="PV", values=[1.0]))
