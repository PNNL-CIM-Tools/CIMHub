"""DistOPF writer: a ``GraphModel`` of DistOPF record dataclasses -> a directory of case CSV files.

Usage::

    from cimhub_distopf.distopf_writer import DistopfWriter

    DistopfWriter().write(model, "case_dir")   # then distopf.create_case(data_path=Path("case_dir"))

The layout comes from the LinkML schema (``get_schema_annotations``):

- One file per record class (``TABLES``). A case needs at least one bus and one branch (DistOPF raises
  otherwise); the other tables are written only when the model has rows for them, since DistOPF treats a
  missing file as an empty table.
- Columns in ``order``, headed by ``native_name`` when the field name differs (``branch_type`` -> ``type``).
- A ``None`` field is written blank. DistOPF reads a blank cell as "not given" and a 0 as a value, so nothing is
  defaulted. A float is written in its shortest exact form (``repr``), a bool as ``True``/``False``.
- Rows come out sorted by their ``id`` (bus tables) or ``tb`` (branch and regulator tables), the order DistOPF
  sorts them into on read.
- ``schedules.csv`` is column-oriented: each ``ScheduleColumn`` is one column under a 0-based ``time`` column, and
  every column must have the same length.
"""
from __future__ import annotations

import csv
import io
from pathlib import Path

from cimhub_core import GraphModel, get_schema_annotations
from cimhub_core.base import FormatWriter
from cimhub_distopf.schema import distopf_schema as schema

__all__ = ["DistopfWriter", "TABLES", "SCHEDULES_FILE"]

# record class -> (file name, sort key), in the order the files are written
TABLES = {
    schema.BusRecord: ("bus_data.csv", "id"),
    schema.BranchRecord: ("branch_data.csv", "tb"),
    schema.GeneratorRecord: ("gen_data.csv", "id"),
    schema.BatteryRecord: ("bat_data.csv", "id"),
    schema.CapacitorRecord: ("cap_data.csv", "id"),
    schema.RegulatorRecord: ("reg_data.csv", "tb"),
}
SCHEDULES_FILE = "schedules.csv"


def columns(record_class) -> list[tuple[str, str]]:
    """``(field name, CSV header)`` of a record class, in column order."""
    annotations = get_schema_annotations(record_class)
    if not annotations:
        raise ValueError(f"{record_class.__name__} has no schema annotations")
    ordered = sorted(annotations.items(), key=lambda item: item[1]["order"])
    return [(name, slot.get("native_name", name)) for name, slot in ordered]


def format_value(value) -> str:
    """One cell's text; ``None`` is blank."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, float):
        return "0.0" if value == 0 else repr(value)  # -0.0 is written as 0.0
    return str(value)  # int, str, and the schema enums (whose str is their value)


def csv_text(rows: list[list[str]]) -> str:
    """Rows as CSV text: comma separated, quoted only where a cell needs it, ``\\n`` line ends."""
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\n").writerows(rows)
    return buffer.getvalue()


def schedules_text(schedule_columns: list[schema.ScheduleColumn]) -> str:
    """``schedules.csv``: a 0-based ``time`` column, then one column per ``ScheduleColumn``."""
    lengths = {len(column.values) for column in schedule_columns}
    if len(lengths) != 1:
        found = {column.name: len(column.values) for column in schedule_columns}
        raise ValueError(f"schedule columns have different lengths: {found}")
    names = [column.name for column in schedule_columns]
    if "time" in names:
        raise ValueError("a schedule column may not be named 'time'; the writer adds that column")
    rows = [["time", *names]]
    for step in range(lengths.pop()):
        rows.append([str(step), *(format_value(float(column.values[step])) for column in schedule_columns)])
    return csv_text(rows)


class DistopfWriter(FormatWriter):
    """Write DistOPF records as the case CSV files of one directory."""

    def serialize(self, obj) -> str:
        """One CSV row (no line end) of a table record, matching its class's header."""
        if type(obj) not in TABLES:
            raise TypeError(f"{type(obj).__name__} is not a DistOPF table record; schedules are written by write()")
        return csv_text([[format_value(getattr(obj, name)) for name, _ in columns(type(obj))]]).rstrip("\n")

    def write(self, model: GraphModel, destination: str) -> None:
        """Write every record in *model* into the directory *destination* (created if absent)."""
        unknown = [cls.__name__ for cls in model.graph if cls not in TABLES and cls is not schema.ScheduleColumn]
        if unknown:
            raise TypeError(f"not DistOPF records: {sorted(unknown)}")
        for record_class in (schema.BusRecord, schema.BranchRecord):
            if not model.list_by_class(record_class):
                raise ValueError(f"a DistOPF case needs at least one {record_class.__name__}")
        directory = Path(destination)
        directory.mkdir(parents=True, exist_ok=True)

        for record_class, (file_name, sort_key) in TABLES.items():
            records = model.list_by_class(record_class)
            if not records:
                continue
            records = sorted(records, key=lambda record: int(getattr(record, sort_key)))
            header = csv_text([[native for _, native in columns(record_class)]])
            body = "".join(self.serialize(record) + "\n" for record in records)
            (directory / file_name).write_text(header + body, encoding="utf-8")

        schedule_columns = model.list_by_class(schema.ScheduleColumn)
        if schedule_columns:
            (directory / SCHEDULES_FILE).write_text(schedules_text(schedule_columns), encoding="utf-8")
