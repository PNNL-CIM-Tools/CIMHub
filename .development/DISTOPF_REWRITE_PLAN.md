# DistOPF rewrite on cim18v17: wave plan

**Status:** approved 2026-12-07 with every proposed default in §3 (DO-3 then revised by the user). D0 committed
(`ef9a59e`); D1 committed (`e9a220c`); D2 committed (`5376ed9`); D3 committed (`d4ae609`; G6 from `e2dddff`, merged from develop in
`8c1ea75`); G20's final sign (inductive b negative) cherry-picked as `549645b` from `1e854a5`, D3 switched to
`b_sh = -b` (`0277531`). D4 (loads) spec approved 2026-12-08, built with core G9 and G10 on this branch
(`cimhub_core/derived/load.py`, by the user's leave), committed (`74c42f8`). D5 (DER) committed (`f69eca4`), with core G11 on this branch (D5-4). D6 (capacitors) committed (`a2e3d54`), with the whole IEEE13 feeder exporting (the D2-1 exit). D7 (schedules) committed (`5ffeb91`). D8 (IEEE13 parity) committed (`a90b687`). D9 (split phase) spec approved 2026-12-11 (D9-1 to D9-4 as recommended) and built, with core G4, G21 and G22 on this branch (D9-1; G5 not needed); not yet committed.
**Master plan:** [`REWRITE_PLAN.md`](REWRITE_PLAN.md) (its F3 wave for `cimhub_distopf`). **Pattern:**
[`RAW_REWRITE_PLAN.md`](RAW_REWRITE_PLAN.md) for the exporter half, `cimhub_opendss/docs/EXPORT_MAPPING.md` for an
unbalanced per-phase exporter on the getters.
**Export mapping spec:** `cimhub_distopf/docs/EXPORT_MAPPING.md`, grown one section per slice, each section
approved before its code.

User decisions, 2026-12-07:
- **Target format: the DistOPF case CSVs** that `distopf.create_case(data_path=...)` reads, pinned to upstream
  `GRIDAPPSD/distopf` **`develop` @ `56d0707`** (v1.2.0). The same morning's choice of "GAD schema v1"
  (`feature/gad`, `gad_models`) is **reversed**: the DistOPF team says it is untested on their side. `main`
  (v1.1.1, `1dbc5dd`) reads the same columns; `develop` adds 7 commits (dashboard, solver listing, and
  `56d0707`, which makes battery SOC a fraction of `energy_capacity` in the Pyomo/CVXPY models). PyPI has only
  1.0.2, which predates the `pa` → `p_a` column rename.
- **Export only this wave:** LinkML schema, writer, CIM → DistOPF exporter. The reader, the `.cimtbl` importer and
  its `CIMTBL_MAPPING.md` are a later wave.
- **Workspace:** branch `feature/distopf`, worktree `~/CIMHub-distopf` beside the repo checkout. The upstream source
  is cloned for inspection into the gitignored `.reference/distopf/` (checked out at `develop`);
  `scripts/leak-gate.sh` skips `.reference/`. This branch adds `cimhub_distopf` to the root `pyproject.toml`
  members and re-locks, and touches nothing else at the root.

## Context

- The seed is `CIMHub_2_0/cimhub_distopf` (frozen, the read-only regression oracle). Its exporter targets the
  `cimhub_2026` profile: every transformer, regulator and centre-tap path reads `TransformerTankEnd.Terminal`,
  `TransformerTankInfo` or `ShortCircuitTest`, none of which exist in cim18v17, and it has no
  `AutoTransformer`/`VoltageRegulator` or `SynchronousMachine` handler. Nothing in `exporter/` is carried over.
- The old LinkML schema already describes these tables with the underscored names (`p_a`, `r_aa`), so it **is the
  seed**: the §1.2 delta is applied to it, and every `ifabsent` is removed.
- The old writer (`exporter/distopf_writer.py`, 51 lines) is the seed for the new writer's shape.

## 1. The target format

### 1.1 Files and conventions

The reference for column order is upstream's own OpenDSS converter on `develop`
(`dss_importer/dss_to_csv_converter.py`: `_BRANCH_COLUMNS` :46, `_BAT_COLUMNS` :63, `_GEN_COLUMNS` :80,
`_LOAD_COLUMNS` :114, `get_cap_data` :1591, `get_reg_data` :1622) and the built-in cases under `cases/csv/`.
The reader is `api.create_case_from_csv` (`api.py`) through the `handle_*_input()` functions
(`utils/input_handlers.py`).

| file | required | one row per | key columns |
|---|---|---|---|
| `branch_data.csv` | yes | branch (`type`: line, switch, transformer, reactor, triplex_line, center_tap_xfmr) | `fb, tb, from_name, to_name, phases, status` |
| `bus_data.csv` | yes | bus, **with its loads** (`pl_*`, `ql_*`, `cvr_p`, `cvr_q`, `load_shape`) | `id, name, bus_type, phases, v_min, v_max` |
| `gen_data.csv` | no | **bus** (all generators on it summed), per-phase columns | `id, name, phases` |
| `bat_data.csv` | no | bus, totals | `id, name, phases, s_max, energy_capacity` |
| `cap_data.csv` | no | bus, per-phase `q_a..q_c` | `id, name, phases` |
| `reg_data.csv` | no | regulated branch, per-phase `tap_a..tap_c` | `fb, tb, phases` |
| `schedules.csv` | no | time step; one column per shape (`PV`, `default`, `<shape>.p`/`.q`, `price`, `v_a..v_c`) | `time` |

Conventions:
- Identity is **id-keyed**: `id` is the bus id, and device tables are indexed by `id − 1`. The alternative
  `device_name`/`bus_name` tables are rejected by the matrix, matrix_bess and FBS paths, so they are not used.
  Several devices on one bus become one row: powers summed, phases unioned, `name` = the bus name, as upstream's
  converter does.
- Powers are pu on `s_base`. Impedances are pu on the branch `z_base = v_ln_base² / s_base`. Energy is pu·h.
  Bus `v_*` and limits are pu magnitude. `s_base`, `v_ln_base` and `z_base` columns are informational.
- Bus ids are 1..N; exactly one `SWING` bus. The matrix models index branches by `tb − 1`, so the network is a
  radial tree numbered from the swing with `fb`/`tb` oriented downstream. `handle_branch_input` sorts by `tb` and
  drops `status == "OPEN"`.
- Phases are lowercase strings (`a`, `b`, `c`, `s1`, `s2`, combined as `abc`, `s1s2`).
- Blank is not 0, and blank is not safe everywhere. FBS reads `r_*`/`x_*`, `pl_*`/`ql_*`, `cvr_*`, gen `p_*`/`q_*`
  and cap `q_*` with no NaN guard (a blank makes the solve NaN; found in D1), and a blank `has_*` reads as True, so
  those columns default to 0 / false in the schema, as upstream's converter writes them. `handle_bus_input` fills
  a **missing** column with 0 / "" / False, so `v_min`, `v_max`,
  `bus_type` and the swing `v_a..v_c` must be written. A written 0 in `s_*_max` or `q_*_min`/`q_*_max` clamps the
  model; blank means unlimited. `status` must be present in `branch_data`. `gen_shape` absent becomes `PV` with a
  warning, so it is written. `control_variable` blank means fixed P and Q.

### 1.2 Delta from the old LinkML schema

| table | added | removed / changed |
|---|---|---|
| branch | `b_a, b_b, b_c` (line charging, pu on z_base); `g_sh_a..c, b_sh_a..c` (transformer core at the from-bus, pu on s_base); `s_s1_max, s_s2_max`; `type` gains `reactor` | `length` (no reader); `s_*_max` 0 default → blank |
| bus | – (per-phase `cvr_p_<ph>` dropped in D0: nothing on `develop` reads it; FBS reads `cvr_p`/`cvr_q` only) | `v_min`/`v_max`, `bus_type`, `v_a..v_c` required |
| gen | `gen_shape` | `type`, `s_base`, `s_s1s2_max` (unread); `control_variable` default `PQ` → blank; `q_*` limits 0 default → blank |
| bat | `p`, `q` (`q_min`, `q_max` accepted) | `s_max`, `energy_capacity` 0 default → required > 0; "pu on 1 MVA" → pu on `s_base` |
| cap | `q_s1`, `q_s2` | – |
| reg | `ratio_min`, `ratio_max`, `num_taps` (read as 0.9 / 1.1 / 32 when blank; ratio = 1 + step·tap) | `ratio_a..c` not written (derived from the taps on read; a ratio without its tap raises); `tap_*` integer |
| schedules | open columns (one per shape; `<shape>.p`/`.q`, `<shape>.<ph>.p`; `v_a..v_c`) | the fixed `PV`/`default`/`price` record becomes `ScheduleColumn` (`name` + `values`), one per column; the writer puts them under a 0-based `time` column |

## 2. Slices

| # | slice | contents | exit |
|---|---|---|---|
| D0 | workspace + schema | `cimhub_distopf/` package skeleton (pyproject, README, docs site stub); workspace member; the seed LinkML schema with the §1.2 delta and no `ifabsent`; generated dataclasses; a test that the slots cover upstream's converter column lists | `scripts/test-all.sh distopf` green, leak gate clean |
| D1 | writer | `DistopfWriter` (FormatWriter): objects in, one CSV per table in upstream's column order, blank for absent, empty optional tables not written | written cases load through `distopf.create_case` and pass its validators (DO-14) |
| D2 | exporter skeleton + network | `cim_to_distopf` / `DistopfExporter` (FormatExporter); bus numbering and orientation on `cimtopology.core.Topology.sort()`; `bus_data` (no loads yet); `branch_data` for lines (phase matrix in pu, Kron-reduced, `b_*`), switches, series compensators (`reactor`) | atoms export, load in DistOPF and solve (the IEEE13 exit moved to D6, D2-1) |
| D3 | transformers + regulators | 2-winding transformers (`r_*`, `x_*`, `g_sh_*`, `b_sh_*`), `VoltageRegulator`/`AutoTransformer` → branch + `reg_data` | IEEE13 regulators and XFM1 match (D8) |
| D4 | loads | `bus_data` `pl_*`, `ql_*`, `cvr_p`, `cvr_q`, `load_shape` from `get_phase_loads` / `get_load_response` | IEEE13 loads match |
| D5 | DER | `gen_data` (PV and machines), `bat_data` | atom per class |
| D6 | capacitors | `cap_data` from `get_shunt_reactive_power` | IEEE13 caps match; the whole IEEE13 CIM exports and passes upstream's validators (from D2, D2-1) |
| D7 | schedules | `schedules.csv` from `get_group_schedule` / `get_device_schedule` | atom |
| D8 | parity | IEEE13 CIM (from `cimhub_opendss.dss_to_cim` on the public IEEE13 DSS) → `cim_to_distopf`, compared table by table with upstream's built-in `cases/csv/ieee13` and with upstream's `dss_to_csv_converter` on the same DSS; plus solved voltages through upstream FBS | expected differences listed in `EXPORT_MAPPING.md` |
| D9 | split phase | triplex lines, centre-tap transformers, `primary_phase`, s1/s2 loads | needs core G4-G6 (§4); separate approval |

D2-D7 each start with their `EXPORT_MAPPING.md` section, approved before code.

### D0 result (2026-12-07)

- `cimhub_distopf/`: pyproject (`cimhub-core`, `cim-topology`, `cim-tables`), README, LICENSE, docs site stub
  (`mkdocs.yml`, `docs/index.md`, `docs/EXPORT_MAPPING.md` conventions only), registered in
  `scripts/build-docs.sh` (builds `--strict`) and `scripts/gen-schema.sh`.
- Schema `src/cimhub_distopf/schema/`: `main.yaml`, `classes/{branch,bus,generator,battery,capacitor,regulator}.yaml`,
  `case/schedule.yaml`, generated `distopf_schema.py`. Columns follow upstream's converter order, with the
  solver-only columns appended (branch `s_{a,b,c,s1,s2}_max`, bat `q_min`/`q_max`, cap `q_s1`/`q_s2`). Enums
  `BranchType`, `BranchStatus` (OPEN/CLOSED, as upstream's converter writes), `BusType`. No `ifabsent`. Every CIM
  mapping names a cim18v17 class or attribute (transformer core: `PowerTransformerEnd.g/b`, `TransformerCore.g/b`).
  Annotations are `order`, `value_type` and `native_name` (branch `type`) only; float precision is left to the
  writer (D1). (D1 revised "no `ifabsent`": the NaN-unsafe value columns default to 0 / false; see §1.1.)
- `tests/test_schema.py` (16 tests): the column lists of `develop` @ 56d0707 pinned per table, contiguous orders,
  one identifier per class, no defaults, CIM names resolve.
- Root: `cimhub-distopf` in the members, sources and root dependencies; `uv.lock` gains only the
  `cimhub-distopf` entries (20 lines). A plain `uv lock` (and `uv run`, which `scripts/test-all.sh` uses) also
  pulls `mermaid-python` and the ipython stack from uncommitted work in the sibling `../CIM-Graph` checkout; that
  drift is kept out of this branch, so run `PYTEST="uv run --frozen pytest" scripts/test-all.sh distopf` until
  CIM-Graph commits or drops it.
- DO-14's dependency group is deferred to D1, the first slice that runs DistOPF.
- DO-3 was filed as U22, then withdrawn the same day for a spoke-local helper (see DO-3).

### D1 result (2026-12-07)

- `src/cimhub_distopf/distopf_writer.py`: `DistopfWriter` (FormatWriter). One CSV per table (`TABLES`), header
  from the schema (`order`, `native_name`); `None` blank, floats `repr`, bools `True`/`False`; rows sorted by
  `id` / `tb`; a case without buses or branches raises (as `create_case` does); empty optional tables are not
  written. `schedules.csv` is built from the `ScheduleColumn`s under a 0-based `time` column (equal lengths,
  no column named `time`); `serialize` refuses a `ScheduleColumn`.
- Found by the first FBS run: blank `r_*`/`x_*`, loads, CVR, gen `p_*`/`q_*` and cap `q_*` make FBS return NaN, and
  a blank `has_*` reads True. Those 47 columns now default to 0 / false in the schema (§1.1); every limit and
  control column still has none. `test_schema.py` pins the list.
- Tests: `tests/conftest.py` (a 3-bus case using every table), `test_distopf_writer.py` (exact text, files,
  ordering, errors), `test_distopf_conformance.py` (`create_case` with warnings as errors, blank limits read as
  NaN, the regulator ratio derived from the tap, FBS converges with the expected drop and boost). 42 tests.
- DO-14: `distopf @ git+https://github.com/GRIDAPPSD/distopf@56d0707…` is in the root `dev` group (user's call,
  2026-12-07, in place of a separate `distopf` group), so `uv sync` and CI's wheels venv both install it and the
  conformance tests run in CI. They still `importorskip` it, as the ditto tests do, so a bare install skips them.
- `uv.lock`: +1068 lines, additions only: DistOPF's tree, plus `mermaid-python` and the ipython stack
  that `../CIM-Graph` now has committed (`0346553`).

### D2 result (2026-12-07)

- Spec: `EXPORT_MAPPING.md` D2, approved with D2-1 to D2-4 as recommended (IEEE13 exit moved to D6; switches 1 mOhm
  resistive, the DSS rule B3; coordinates blank; `switch_state='actual'` by default).
- Core G1, G2, G19 merged from `bugfix/core_updates` (`34f4b29`, merge `509ebd2`).
- `src/cimhub_distopf/exporter/`: `cim_to_distopf.py` (`DistopfExporter`, `cim_to_distopf`, the coverage check
  and bus numbering), `branches.py` (lines, switches, series reactors), `buses.py`.
- Tests: `tests/test_export_network.py` (24) on the atoms in `tests/atoms/` (README there), generated from small DSS
  decks by `tests/atoms/regenerate.py`.
- Core floor: `cimhub-core>=2.1.1,<2.2`, since D2 needs G1/G2, which 2.1.0 lacks. Core's 2.1.1 bump (`14a5c2a`)
  is merged here.

## 3. Decisions to make (proposed default in bold)

| # | question | proposal |
|---|---|---|
| DO-1 | `s_base` | **Exporter kwarg, default 1e6 VA**, the upstream default (the built-in cases write 1000000.0). It is a per-phase base (z_base = V_LN²/s_base = V_LL²/(3·s_base)), so impedance pu is `get_qty(..., 'pu', base='system', system_base=3*s_base)`. |
| DO-2 | branch base side | **To-bus**, as upstream's current converter (old CIMHub used the from bus). |
| DO-3 | per-unit power | `get_qty` turns only ohm/S into pu (`cimtables/graph_write.py:213`), not W/VAr/VA/Wh. **Decided 2026-12-07 (user): the pu ↔ physical conversion of power and energy lives in the spoke, a documented exception to I2 and to "all base conversion through `get_qty`"**. A pu load or battery energy has no meaning of its own (CIM defines pu only for impedance and admittance), and a hand-inspected `.cimtbl` should read kW / kVAr / kWh. Export: read with `get_qty(..., 'kW')` (kVAr, kVA, kWh) and divide by `s_base` (energy by `s_base` × 1 h) in one function in `cimhub_distopf/exporter/`, written in D4, its first user. Import (later wave): the mapper multiplies by the case's `s_base` and writes `p (kW)`, `q (kVAr)`, `ratedE (kWh)` columns, never `(pu)`; its `CIMTBL_MAPPING.md` lists this as the one place values are not copied verbatim. Impedances stay on `get_qty(..., 'pu', ...)` (DO-1). |
| DO-4 | several devices on one bus | **Sum into one row** (powers and ratings summed, phases unioned, `name` = bus name), as upstream's converter. Devices with different `gen_shape` on one bus raise. |
| DO-5 | which table a DER goes to | **PEC with a PhotovoltaicUnit, and SynchronousMachine → `gen_data`; BatteryUnit → `bat_data`**; any other unit kind and a second EnergySource raise. |
| DO-6 | generator sign | **Generation positive** through `get_der_output(sign='generation')` (old CIMHub and upstream's CIM importer both skip the flip). |
| DO-7 | regulator rows | **One row per regulated branch.** `tap_<ph>` = step − neutralStep per phase, `ratio_min`/`ratio_max` from `get_tap_ratio`, `num_taps` = highStep − lowStep. Two tap changers on one phase of one branch raise (the old exporter summed them). |
| DO-8 | switch state | **Exporter option `switch_state='normal'\|'current'`** as DSS; open switches are written as `status=OPEN` rows (upstream drops them on read). Switch impedance: a spoke constant to settle in D2 (upstream's CIM importer uses 1e-4 Ω r and x; the old exporter 1e-8 Ω; the DSS exporter 1 mΩ). |
| DO-9 | delta loads | **Raise** until a `derived` delta→wye helper exists (upstream rotates by ±30°). *Superseded in D4 (D4-1): G9 exists, so delta loads are rotated.* |
| DO-10 | `v_min`/`v_max` | **Exporter kwargs, default 0.95/1.05** (upstream defaults; they must be written). Node limits from CIM wait for core G15. |
| DO-11 | geometry-only lines | **Raise** until the getter geometry engine (G7) exists. |
| DO-12 | swing bus | **Exactly one EnergySource → SWING**, `v_a..v_c` from `get_source(...).magnitude_pu`; zero or several raise (or a `source=` kwarg as DSS `circuit_source=`). |
| DO-13 | upstream pin | **`develop` @ `56d0707`** in tests and docs; move to the next tagged release when there is one (`main` is v1.1.1, PyPI 1.0.2). |
| DO-14 | conformance oracle | `distopf` 1.2.0 is not on PyPI. **Optional test-only dependency group installed from the pinned git commit**, with the conformance and FBS tests marked and skipped (with a message) when it is missing; or hand-written expected CSVs only. |

## 4. Core and upstream asks

Spokes don't edit core. Each item goes to the core owner or into `UPSTREAM_REQUESTS.md` before the slice that needs
it; until it lands, that slice raises on the case.

G1, G2 and G19 (D2) went to the core owner on 2026-12-07; the later asks go with their slices. The core owner
answered the same day, in core's working tree (`bugfix/core_updates`, uncommitted; D2 starts once it is merged here):

- G1: `getters.feeder_network.get_feeder_network(network, *, which)` (`which` 'actual' or 'normal', driving
  `get_switch_state` and `get_in_service`). Buses are ConnectivityNode mRIDs. A regulator (AutoTransformer) is a
  branch and a PowerTransformer a transformer. Open switches stay in as `Branch(switch=True, open=True)` and
  `Topology.sort()` gives them role 'open': D2 drops those rows. Out-of-service equipment is left out. Never run
  `walk()` on it (its kv fields are None).
- G2: `getters.line_impedance.get_line_phase_impedance(line, unit="ohm", admittance_unit=None, *, base_power=None)`,
  the whole line on the phase conductors (neutrals always Kron-reduced), from the phase code, the sequence code or
  the lumped values (`MatrixSource`). D2 passes `unit='pu', base_power=3*s_base`. Raises on s1/s2 (D9).
- G19: option (a). A ConnectivityNode with no BaseVoltage is a model error; `v_ln_base` is
  `get_base_voltage(node, 'V', form='LN')`.

| # | ask | owner | needed by |
|---|---|---|---|
| G1 | FeederModel → `cimtopology.core.Network` adapter (`build_feeder_network(model, *, switch_state)`); GLM builds one locally today (`cimhub_gridlabd/.../exporter/buses.py:165-178`), so DistOPF is the second consumer | cim-topology (or core) | D2 |
| G2 | whole-line phase impedance with Kron reduction and lumped r0/x0 expansion (`get_line_phase_impedance(line, unit, *, base_power, reduce_neutral=True)`) | core | D2 |
| G6 | narrowed in D3: move RAW's `impedance_on_bus_base` / `admittance_on_bus_base` into `cimhub_core.derived` (DistOPF is the second user); mesh→star only if D9 needs it. **Done** (`e2dddff`, `derived/per_unit.py`) | core | D3, D9 |
| G20 | one documented sign for `CoreAdmittance.b` (tank form: a positive magnitude; end form: CIM's b verbatim, +%imag from DSS, negative MAG2 from RAW). **Done**: inductive b negative, following CGMES (`1e854a5`, cherry-picked as `549645b`; export-getters rule 5a) | core | D3-2 follow-up |
| G11 | `get_battery_unit(..., efficiency_unit='pu')` (efficiency is PerCent in cim18v17). **Done** on this branch (D5-4) | core | D5 |
| G10 | ZIP / exponential `LoadResponse` → CVR factors. **Done** on this branch: `derived.load.cvr_factors` | core `derived` | D4 |
| G12 | branch apparent-power limits (`s_*_max`) | core (backlog `export-getters/reference.md:144`) | D2 (optional column) |
| G15 | node voltage limits | core | DO-10 follow-up |
| G19 | base voltage of a node with no `BaseVoltage` | core | D2 |
| G4, G5 | split-phase leg voltage, service phase per node (GLM computes it locally). **G4 done** on this branch (`get_base_voltage(form='leg')`, D9-1); **G5 not needed**: the exporter carries each centre tap's phase down its sorted rows | core | D9 |
| G21 | `get_line_phase_impedance` on s1/s2 (a triplex line's phase code, N folded out). **Done** on this branch (D9-1) | core | D9 |
| G22 | mesh → star of three windings (the deferred half of G6). **Done** on this branch: `derived.mesh.mesh_to_star` (D9-1) | core `derived` | D9 |
| G9 | delta → wye load rotation. **Done** on this branch: `derived.load.delta_to_wye`; takes a `DerOutput` too (D5-3) | core `derived` | D4 (D4-1), D5 |

## 5. Not carried over

The old `exporter/` and `importer/` trees, `common.py`, all old tests (`tests/test_*.py`, `powerflow_harness.py`),
the cim17/`cimhub_2026` imports, the in-package `distopf/` clone, and the old silent defaults (battery 1C
fallback, `start_soc` 0.5, efficiency `or 1.0`, every `ifabsent 0.0`).

## 6. Upstream issues found (for the DistOPF maintainers, not worked around)

- `cim_importer` writes switch status `"open"` lowercase; `handle_branch_input` drops only `"OPEN"`.
- `cim_importer/processors/line_processor.py:96` multiplies the whole-line `ACLineSegment.r` by length, and :71-73
  maps impedance rows to a/b/c by index.
- `cim_importer/processors/generator_processor.py:122-125` writes `p<phase>` (`pa`), which the rename shim skips
  when `p_a` is already present, so per-phase values are probably lost (not yet confirmed by a run).
- `dss_importer/dss_to_csv_converter.py` `_get_transformer_zmatrix` writes a 1-phase transformer as `eye(3)` · its r
  and x · tap², and `get_branch_data` sums the rows of a bank on one bus pair. So IEEE13's bank of three 1-phase
  regulators gets all three units on every phase, at Σ tap² = 3.374 × one unit's impedance (2.022e-4 pu, against
  5.994e-5). The old converter has the same sum without the tap² (3 ×). Found in D8 (`EXPORT_MAPPING.md` D8).
- `dss_importer/dss_to_csv_converter.py` writes any load on a secondary's hot nodes 1 and 2 as `pl/ql_s1s2` (240 V
  across the legs), whatever its connection. A 2-phase wye load there (IEEE13_CDPSM's `House`, kV 0.208) is two
  legs to neutral in OpenDSS. Found in D9 (`EXPORT_MAPPING.md` D9).

## Verification

- Per slice: `scripts/test-all.sh distopf` green, `scripts/leak-gate.sh` clean, its `EXPORT_MAPPING.md` section
  approved.
- D1: every written case loads through `distopf.create_case` and passes `validators.py`.
- D2-D7: atoms (CIM in, expected CSV text out) per table; IEEE13 passes upstream's validators and solves in FBS.
- D8: the cross-format comparison runs in CI with the expected differences listed.
- Nothing is committed without an explicit "commit" from the user.
