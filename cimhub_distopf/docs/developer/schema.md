# The LinkML schema

The DistOPF case tables are LinkML classes. The YAML is the single source of truth for what each table holds and how
it is written. `distopf_schema.py` is generated from it and never edited by hand. The schema describes the case format
only: it holds no CIM objects and no unit conversion. Its CIM mapping slots document where each column comes from,
but the exporter's code is the mapping. The rules for writing a native schema are in the
[`linkml-native-schema` skill](https://github.com/PNNL-CIM-Tools/CIMHub/blob/develop/.claude/skills/linkml-native-schema/SKILL.md).

## Layout

Everything is under
[`src/cimhub_distopf/schema/`](https://github.com/PNNL-CIM-Tools/CIMHub/tree/develop/cimhub_distopf/src/cimhub_distopf/schema).

| Path | Holds |
|---|---|
| `main.yaml` | The root. It declares no classes; it imports every class file. |
| `classes/bus.yaml` | `BusRecord`, `BusType`: `bus_data.csv` |
| `classes/branch.yaml` | `BranchRecord`, `BranchType`, `BranchStatus`: `branch_data.csv` |
| `classes/generator.yaml` | `GeneratorRecord`: `gen_data.csv` |
| `classes/battery.yaml` | `BatteryRecord`: `bat_data.csv` |
| `classes/capacitor.yaml` | `CapacitorRecord`: `cap_data.csv` |
| `classes/regulator.yaml` | `RegulatorRecord`: `reg_data.csv` |
| `case/schedule.yaml` | `ScheduleColumn`: one column of `schedules.csv` (a `name` and its `values`) |
| `distopf_schema.py` | The generated dataclasses: `schema.BusRecord`, `schema.BranchRecord`, ... |
| `README.md` | Where the columns come from, and the defaults rule |

Every class has exactly one `identifier: true` slot, and every slot an `order` and a `value_type`
(`test_every_slot_is_serialized`). The generated module must stay
beside its YAML, because `cimhub_core.serialization.get_schema_annotations` finds the YAML from the module's location.

## Where the columns come from

The columns and their order follow upstream's OpenDSS-to-CSV converter (`dss_importer/dss_to_csv_converter.py`) on
GRIDAPPSD/distopf `develop` at `56d0707`. Its readers are the `handle_*_input` functions in `utils/input_handlers.py`.
Columns the solvers read but that converter doesn't write come after its own columns. Examples are a branch's
`s_*_max`, a battery's `q_min` and `q_max`, and a capacitor's `q_s1` and `q_s2`. `tests/test_schema.py` pins both
lists, so a column added or moved upstream shows up as a failing test when the pin moves.

## Defaults: blank is not 0

DistOPF reads a blank cell as "not given", and a 0 as a value. Its FBS solver and its readers take some columns as
numbers with no blank check: impedance entries (`r_*`, `x_*`), loads (`pl_*`, `ql_*`), `cvr_p` and `cvr_q`,
generator `p_*` and `q_*`, and capacitor `q_*`. A blank there makes the solve return NaN. A blank `has_*` reads as
`True`. These columns default to `float(0.0)` or `false` (`ifabsent`), the values DistOPF's own converter writes.

Every other column has no default. A blank limit or control column (`q_*_max`, `s_*_max`, `control_variable`, ...)
means "not given", and a written 0 there would clamp the model. `test_only_nan_unsafe_columns_have_a_default` pins
the list.

## Regenerating distopf_schema.py

After any change to a YAML file, regenerate and commit both together:

```bash
scripts/gen-schema.sh distopf
```

The script runs `gen-python --no-generation-date` through `uvx`, so nothing touches the workspace's `uv.lock`, and the
output is the same from run to run. Then run `scripts/test-all.sh distopf`: `test_schema.py` checks the columns
against upstream's lists, and that every slot is serialized.

## The annotations the code reads

gen-python does not carry LinkML annotations into the dataclasses. The writer reads them from the YAML at run time
through `get_schema_annotations(cls)`, which returns `{slot: {annotation: value, ...}}`.

| Annotation | Where | Read by |
|---|---|---|
| `order` | slot | `distopf_writer.columns`: the column order. Every serialized slot has one (`test_every_slot_is_serialized`). |
| `value_type` | slot | No code here. It documents the cell's type (`int`, `float`, `string`), as other spokes' schemas do. |
| `native_name` | slot | `distopf_writer.columns`: the CSV header when it differs from the field name (`type` for `branch_type`). |

`get_schema_annotations` also returns each slot's `range`, `required`, `ifabsent`, `identifier` and `description`.

```python
from cimhub_core.serialization import get_schema_annotations
from cimhub_distopf.distopf_writer import columns
from cimhub_distopf.schema import distopf_schema as schema

print(get_schema_annotations(schema.BranchRecord)["branch_type"]["native_name"])   # type
print(columns(schema.CapacitorRecord))   # [('id', 'id'), ('name', 'name'), ('q_a', 'q_a'), ...]
```

## The CIM mapping slots

Each class and slot can carry `exact_mappings`, `close_mappings` and `related_mappings`
(`cim:ConnectivityNode`), and `comments` that start `Export:` and say what the exporter does. They are documentation
only: no code reads them. `test_cim_mappings_name_cim18v17` checks that every target is a cim18v17 class or attribute.
When a module changes, update the slot comment in the same commit, as nothing else checks the text.

## The schema reference

The reference pages in `docs/schema/` are generated and never committed (`cimhub_*/docs/schema/` is in `.gitignore`).
[`scripts/build-docs.sh`](https://github.com/PNNL-CIM-Tools/CIMHub/blob/develop/scripts/build-docs.sh) generates them
before it builds the site:

```bash
scripts/build-docs.sh distopf --serve    # generate docs/schema/, then serve the site
scripts/build-docs.sh distopf            # generate, then mkdocs build --strict
```

For `distopf` the script removes `cimhub_distopf/docs/schema` and runs `gen-doc` on `src/cimhub_distopf/schema/main.yaml`.
`gen-doc` writes `schema/index.md` and one page per class, slot and enum. `mkdocs.yml` puts `schema/index.md` in
the nav and lists `schema/*` under `not_in_nav`, so the other pages are reached from the index.
