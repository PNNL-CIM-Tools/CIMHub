# DistOPF case CSV LinkML schema

LinkML classes for the DistOPF case CSV files, one class per file: `classes/` holds the network tables (branch,
bus, generator, battery, capacitor, regulator) and `case/schedule.yaml` the time series. `main.yaml` imports them
all. `distopf_schema.py` is generated from `main.yaml` with `gen-python`. Regenerate it after any YAML change with
`scripts/gen-schema.sh distopf` (run from the repository root), and commit the YAML and the module together.

The columns and their order follow upstream's OpenDSS-to-CSV converter (`dss_importer/dss_to_csv_converter.py`)
on GRIDAPPSD/distopf `develop` at `56d0707`. The readers are the `handle_*_input` functions in
`utils/input_handlers.py`. Columns the solvers read but that converter doesn't write are appended after its own
columns. `tests/test_schema.py` pins both lists.

Defaults follow what DistOPF does with a blank cell. Its FBS solver and its readers take the impedance entries
(`r_*`, `x_*`), loads (`pl_*`, `ql_*`), `cvr_p`/`cvr_q`, generator `p_*`/`q_*` and capacitor `q_*` as numbers,
with no NaN guard, so a blank there makes the solve return NaN. A blank `has_*` reads as True. Those columns
default to `float(0.0)` / `false` (`ifabsent`), the values DistOPF's own converter writes. Every other column has
no default. A blank limit or control column (`q_*_max`, `s_*_max`, `control_variable`, ...) means "not given",
and a written 0 there would clamp the model. `tests/test_schema.py` pins the list.

Seeded on 2026-12-07 from the field list of the earlier CIMHub DistOPF schema. Its changes are in
`.development/DISTOPF_REWRITE_PLAN.md` §1.2.
