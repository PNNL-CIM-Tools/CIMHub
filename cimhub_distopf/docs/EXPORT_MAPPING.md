# CIM to DistOPF export mapping

How `cim_to_distopf` fills each DistOPF case table from a cim18v17 model through the core getters. Each section
is written and approved before its exporter slice is coded. The slices are listed in the wave plan (D2-D7).

## Conventions

- Bus ids are 1..N in the depth-first order of `cimtopology.core.Topology.sort()` from the one swing bus, so
  every branch's `fb` is upstream of its `tb`.
- `s_base` is per phase (default 1 MVA). A branch's `z_base` is `v_ln_base² / s_base` on its to-bus, which is
  `v_ll_base² / (3 · s_base)`: the impedance base of a three-phase system base of `3 · s_base`. Impedances
  therefore come from `get_qty(..., 'pu', base='system', system_base=3 * s_base)`.
- A value CIM doesn't give is left unset. It is written blank, except in the columns DistOPF reads with no NaN
  guard (impedances, loads, CVR, generator P/Q, capacitor Q, `has_*`), whose schema default is 0 / false.

## D2: exporter skeleton, buses, lines, switches, series reactors (spec approved 2026-12-07, D2-1 to D2-4 as recommended; done 2026-12-07)

### Layout and API

```
src/cimhub_distopf/exporter/
  __init__.py
  cim_to_distopf.py   DistopfExporter (FormatExporter), cim_to_distopf(network, destination, **opts), the bus order
  buses.py            BusRecord rows
  branches.py         BranchRecord rows: lines, switches, series compensators
```

`DistopfExporter().to_model(network, *, s_base=1e6, v_min=0.95, v_max=1.05, switch_state="actual",
name_source=None)` returns a `GraphModel` of `BusRecord` and `BranchRecord`. `cim_to_distopf(network,
destination, **opts)` calls it, then `DistopfWriter().write`.

- `s_base` (DO-1) is VA per phase; `v_min`/`v_max` (DO-10) go on every bus.
- `switch_state` (DO-8) is `which` for `get_feeder_network`, so it drives both the switch state and in-service.
  Its values are core's, `'actual'` and `'normal'`; the plan's `'current'` is renamed. The default is `'actual'`,
  as in the DSS exporter, and an unset `Switch.open` raises.
- `name_source` is core's `resolve_name_source` (`name` / `mrid` / `uri`, default `$CIMHUB_NAME_SOURCE`, else
  `mrid`); bus and branch `name` come from `export_name`. Names are not sanitized: the writer's csv quoting
  handles commas and quotes.

### Equipment coverage in D2

| CIM | D2 |
|---|---|
| EnergySource | the swing bus (DO-12: exactly one, else raise) |
| ACLineSegment | `type=line`; s1/s2 conductors raise (D9, `triplex_line`) |
| Switch and every subclass | `type=switch` |
| SeriesCompensator | `type=reactor` |
| PowerTransformer, AutoTransformer | raise "mapped in D3" |
| EnergyConsumer, ShuntCompensator, PowerElectronicsConnection, SynchronousMachine | raise, naming the slice (D4, D6, D5) |

So D2 raises on any conducting equipment it doesn't map yet, rather than writing a partial case that looks
whole. Out-of-service equipment (`get_in_service(which=switch_state)` false) is not exported.

### Bus order and orientation

From `Topology(get_feeder_network(network, which=switch_state)).sort()`:

- Bus 1 is the source's node. Each further bus is numbered by when it first appears as a row's `downstream`
  bus, so ids are 1..N in depth-first order and every closed branch has `fb` (its row's `upstream`) < `tb`.
  `sort()` walks children in graph order, so the numbering is deterministic for a given model but not upstream's
  converter's (it sorts neighbours by name). D8 compares cases by bus name, not id.
- Role `open` (an open switch): written with `status=OPEN`, `fb`/`tb` = its row's upstream/downstream ids (DO-8).
  DistOPF drops it on read. Both its buses must already be numbered from the closed tree, or it raises.
- Role `link` (a closed branch that closes a loop) raises: DistOPF's models are radial.
- A row with `energized=False` (an island no source reaches) raises, naming its root. So does any
  `gaps().isolated_nodes` node.
- Two closed branches between the same pair of buses raise. Upstream's converter adds their impedances, which is
  not the parallel impedance.

### bus_data

| column | from |
|---|---|
| `id`, `name` | the bus order above; `export_name(node, name_source)` |
| `bus_type` | `SWING` on the source's bus, `PQ` elsewhere |
| `v_a`, `v_b`, `v_c` | swing: `get_source(source, angle_unit="deg").magnitude` / `get_base_voltage(node, "V", form="LL")`, the magnitude in pu of the bus's base, on all three. The source angle is untranscribed (DistOPF has no swing angle). Other buses: 1.0, the flat start upstream writes |
| `v_ln_base` | `get_base_voltage(node, "V", form="LN")` (G19: a node with no BaseVoltage raises) |
| `s_base` | the `s_base` argument |
| `v_min`, `v_max` | the arguments |
| `phases` | the a/b/c phases of the closed branches at the bus (and the source's, on the swing), in `abc` order, as upstream's `_energized_phases` |
| `has_gen`, `has_load`, `has_cap`, loads, `cvr_*` | false / 0 (schema defaults) until D4-D6 |
| `load_shape`, `primary_phase` | blank (D4, D9) |
| `latitude`, `longitude` | blank. A node has no Location in CIM. The DSS exporter places buses from terminal points with its own spoke-local logic, so reuse waits for a core node-coordinate getter (a new ask, filed when wanted) |

### branch_data, common columns

| column | from |
|---|---|
| `fb`, `tb`, `from_name`, `to_name` | the bus order |
| `name` | `export_name(equipment, name_source)` |
| `type` | the coverage table |
| `status` | `CLOSED`, or `OPEN` for role `open` |
| `phases` | the equipment's a/b/c conductors (`get_conductor_phases`, the neutral left out), in `abc` order |
| `s_base`; `v_ln_base`; `z_base` | the argument; the to-bus's `get_base_voltage(node, "V", form="LN")` (DO-2); `cimtables.impedance.z_base(equipment, 3 * s_base)` |
| `primary_phase` | blank (D9) |
| `g_sh_*`, `b_sh_*` | blank (transformer core, D3) |
| `s_*_max` | blank (core G12) |

Every impedance is pu on the equipment's own BaseVoltage and `3 * s_base`, which is the to-bus's `z_base` when
both sides share a BaseVoltage. A branch whose two buses have different base voltages raises (only a
transformer may change the voltage).

### Lines (`type=line`)

`get_line_phase_impedance(line, "pu", base_power=3 * s_base)` (G2): the whole line on its phase conductors, the
neutral Kron-reduced. Its source is the phase code, the sequence code expanded, or the lumped values expanded.

- `r_<ij>`, `x_<ij>`: the lower triangle mapped to the a/b/c pairs (`aa, ab, ac, bb, bc, cc`); a pair the line
  doesn't carry stays 0.0 (the schema default).
- `b_<i>`: the total shunt susceptance per phase in pu, as DistOPF's line-charging and FBS models read it (FBS
  puts half at each end). Upstream's converter reduces the nodal matrix under balanced voltages,
  `b_i = B_ii - 0.5 * sum_{j != i} B_ij`, and this exporter does the same on CIM's `b` lower triangle, which is
  nodal like DSS's CMatrix (negative off-diagonals: the importer writes -457 nS/mi on an `oh-2x_4cu_4cun` atom).
  With no `b` in CIM, `b_*` is blank.
- A line with a nonzero `g` raises: DistOPF has no line conductance.
- Geometry with no code or lumped values raises (DO-11; G2 raises it).

### Switches (`type=switch`)

CIM gives a switch no impedance. The proposal follows the DSS exporter's user rule B3, a small invented 1 mOhm
resistive impedance: `r_ii = 1e-3 / z_base(switch, 3 * s_base)` on each of its phases, `x_*` 0.0 (one constant,
`SWITCH_RESISTANCE_OHM`, in `branches.py`). Upstream's CIM importer uses 1e-4 Ohm on both r and x. An open tie
between different phases (`get_switch_sides` sides differ) raises; DistOPF has no such branch.

### Series compensators (`type=reactor`)

`get_series_compensator(compensator, "pu", base_power=3 * s_base)`. One conductor is `r`, `x` alone, as core
expands a lumped line. More are core's `derived.sequence.balanced_matrix` (self (2 Z1 + Z0) / 3, mutual
(Z0 - Z1) / 3), with Z0 = Z1 when `r0`/`x0` are unset, which leaves only the diagonal. Upstream's converter writes
only 3-phase reactors, diagonal.

### Tests

As built (`tests/test_export_network.py`, 24 tests; atoms and their origin in `tests/atoms/README.md`):
- Atoms: `.cimtbl` generated once from small DSS decks by `cimhub_opendss` (`tests/atoms/regenerate.py`, the one
  place the two packages meet), loaded here with `cimtables` alone. Reviewed CSV goldens in
  `atoms/<table>/export/<case>/`:
  - `line/codes`: 3-phase and 2-phase (conductors C, B) phase codes with charging, a 3-phase sequence code and a
    1-phase code, swing at 1.02 pu;
  - `switch/tie`: a closed switch, a fuse, and an open tie closing a loop (written OPEN);
  - `reactor/series`: a 3-phase reactor (X only) and a 1-phase one with R and X.
- Values from the decks, worked in the test: the phase-code line in pu, the charging reduction, the lateral's
  conductor order, the sequence expansion, the switch resistance, the reactors, the swing bus, numbering with
  `fb < tb` on every closed branch, names by `name` and by the default `mrid`.
- Each atom's case loads with `distopf.create_case` (warnings as errors) and FBS solves it, every carried phase
  within 0.9-1.1 pu.
- Raises, one atom each: a closed loop, parallel lines, an island behind an open switch, two sources, a load
  ("D4"), a transformer ("D3"), and two hand-edited copies of `switch/tie`: a line across two base voltages and a
  line with `gch`.
- Not covered by an atom: a lumped-only line (the DSS importer writes inline values as a sequence code; core's G2
  tests cover the lumped expansion), s1/s2 conductors (core's G2 raises on them), and a cross-phase tie (no deck
  makes one).

### Decisions for D2 (approved 2026-12-07)

| # | question | proposal |
|---|---|---|
| D2-1 | the plan's D2 exit ("IEEE13 exports") | **Move the whole-feeder IEEE13 test to D6**, the first slice where every IEEE13 class is mapped. D2 exits on its atoms. Exporting a partial IEEE13 would mean silently skipping transformers, loads and capacitors |
| D2-2 | switch impedance | **1 mOhm resistive (the DSS rule B3)**; or upstream's CIM importer's 1e-4 Ohm r and x; or zero (CIM has none) |
| D2-3 | coordinates | **Blank in D2**, filed as a core ask when the user wants them |
| D2-4 | `switch_state` default | **`'actual'`** (DSS exporter); or `'normal'` (as-built) |
