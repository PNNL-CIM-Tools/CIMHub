# The writer

`DistopfWriter` turns a `GraphModel` of DistOPF records into one directory of case CSV files. It is the only code in
the package that touches the filesystem. The code is
[`distopf_writer.py`](https://github.com/PNNL-CIM-Tools/CIMHub/blob/develop/cimhub_distopf/src/cimhub_distopf/distopf_writer.py),
and every layout rule comes from the LinkML schema's annotations (see [The LinkML schema](schema.md)).

```python
from cimhub_distopf.distopf_writer import DistopfWriter
from cimhub_distopf.schema import distopf_schema as schema

writer = DistopfWriter()
writer.write(model, "case_dir")                                   # every table the model has rows for
print(writer.serialize(model.list_by_class(schema.BusRecord)[0]))  # one CSV row, no line end
```

## Files

`TABLES` maps each record class to its file and sort key, in the order the files are written:

| Record class | File | Sorted by | Written when |
|---|---|---|---|
| `BusRecord` | `bus_data.csv` | `id` | always: a case without one raises |
| `BranchRecord` | `branch_data.csv` | `tb` | always: a case without one raises |
| `GeneratorRecord` | `gen_data.csv` | `id` | the model has a row |
| `BatteryRecord` | `bat_data.csv` | `id` | the model has a row |
| `CapacitorRecord` | `cap_data.csv` | `id` | the model has a row |
| `RegulatorRecord` | `reg_data.csv` | `tb` | the model has a row |
| `ScheduleColumn` | `schedules.csv` (`SCHEDULES_FILE`) | column order | the model has a column |

DistOPF reads a missing file as an empty table, so an optional table with no rows is not written. Rows are sorted
into the order DistOPF sorts them into on read. The destination directory is created if absent, and files are
UTF-8.

## Columns and cells

`columns(record_class)` gives `(field name, CSV header)` pairs in the schema's `order`. The header is the slot's
`native_name` when it has one, otherwise the field name: the schema's `branch_type` is headed `type`.
`format_value` renders one cell:

| Value | Cell |
|---|---|
| `None` | blank: DistOPF reads it as "not given" |
| `bool` | `True` or `False` |
| `float` | its shortest exact form (`repr`); `-0.0` is written `0.0` |
| `int`, `str`, a schema enum | `str(value)` (an enum's `str` is its value) |

The writer defaults nothing. A field the exporter left `None` stays blank, and the defaults that DistOPF needs (0 in
the columns it reads with no blank check) are the schema's `ifabsent`, filled when the record is built. Cells are
written with Python's `csv` module: comma separated, quoted only where a cell needs it (a name with a comma), and
`\n` line ends.

## schedules.csv

`schedules.csv` is column-oriented. Each `ScheduleColumn` (a `name` and its `values`) is one column, after a 0-based
`time` column the writer adds:

```
time,n1_gen,n2_gen,residential
0,0.11111111111111112,1.0,0.5
1,0.6666666666666666,0.5833333333333334,0.8
```

Every column must have the same length, else it raises: `schedule columns have different lengths: {...}`. A column
named `time` raises, because the writer adds that one itself.

## What raises

| Cause | Error |
|---|---|
| A record of a class that is not in `TABLES` or `ScheduleColumn` | `TypeError: not DistOPF records: [...]` |
| A model with no `BusRecord` or no `BranchRecord` | `ValueError: a DistOPF case needs at least one BusRecord` |
| Schedule columns of different lengths, or one named `time` | `ValueError`, as above |
| `serialize` on a `ScheduleColumn` | `TypeError: ScheduleColumn is not a DistOPF table record; schedules are written by write()` |

## Tests

`tests/test_distopf_writer.py` checks the cell format, blank cells, quoting, the files and headers, the optional
tables, the sort order and the schedules. `tests/test_distopf_conformance.py` writes a small hand-built case that
uses every table (`tests/conftest.py`'s `small_case`), loads it with `distopf.create_case` with warnings as errors, and
solves it in FBS. It checks that a blank `q_a_max` reads as missing rather than a 0 clamp, and that DistOPF derives
the regulator's ratio from its tap as `1 + tap × (ratio_max − ratio_min) / num_taps`.
