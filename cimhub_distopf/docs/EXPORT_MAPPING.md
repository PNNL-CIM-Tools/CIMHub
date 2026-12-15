# CIM to DistOPF export mapping

How `cim_to_distopf` fills each DistOPF case table from a cim18v17 model through the core getters. Each section
is written and approved before its exporter slice is coded. The slices are listed in the wave plan (D2-D9).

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

## D3: transformers and regulators (spec approved 2026-12-07, D3-1 to D3-5 as recommended)

### Layout and API

```
src/cimhub_distopf/exporter/
  transformers.py     branch_data values of a PowerTransformer or AutoTransformer (VoltageRegulator)
  regulators.py       RegulatorRecord rows (reg_data.csv)
```

`to_model` keeps its signature. The case gains `RegulatorRecord`s, so `DistopfWriter` writes `reg_data.csv` when
there is at least one. `branches.BRANCH_TYPE` gains `PowerTransformer` and `AutoTransformer` (and so
`VoltageRegulator`), both `type=transformer` as upstream's converter writes them. `LATER` loses its D3 entries.

### Equipment coverage in D3

| CIM | D3 |
|---|---|
| PowerTransformer, 2 windings per unit, 3-phase or 1-phase wye coils | `type=transformer` |
| AutoTransformer / VoltageRegulator, 2 ends | `type=transformer`, plus a `reg_data` row when it has a RatioTapChanger that moves |
| RatioTapChanger on either kind | `reg_data` (below) |
| TapChangerControl | untranscribed: `reg_data` has no settings (the OPF picks taps; FBS keeps them fixed) |
| 3 or more windings (not a centre tap) | raise "has 3 windings; a DistOPF branch has two ends". A star-point bus would be invented, and no case needs one yet |
| centre tap (s1/s2) | raise "mapped in D9" (as D2's `phase_letters`) |
| a 1-phase coil between two phases, a 2-phase unit | raise: DistOPF's per-phase branch has no line-to-line or open-wye winding |
| a coil whose two windings carry different phases | raise: DistOPF joins phase a to phase a |
| PhaseTapChanger (any kind) | raise: DistOPF has no phase shifter |

A unit is `get_transformer_units(transformer)`: each TransformerTank, else the transformer itself. A
PowerTransformer whose tanks sit on different phases (a bank in one object) is one row, each tank on its own phases.

### Bus bases across a transformer

D2's rule "a branch whose two buses have different base voltages raises" no longer applies to a PowerTransformer.
DistOPF has no off-nominal ratio: each bus's `v_ln_base` already carries the ratio, so a unit's rated ratio must equal
the ratio of its two buses' BaseVoltages. Each winding's pu voltage is its coil voltage (`Winding.base_u`) on a
1-phase coil, compared with the bus's LN base, or its `rated_u` on a 3-phase end, compared with the LL base. The two
ratios differ by more than `rel_tol=1e-3` (a sixth of a 0.625 % regulator step) → raise, naming both. An
AutoTransformer keeps its D2 rule: both sides on one BaseVoltage.

### Transformer rows (`type=transformer`)

`model = get_transformer_model(unit, "pu", base_power=n * s_base)`, where `n` is the unit's phase conductors (1 or
3). Every value comes out in pu of the unit's own winding voltage on the power of the DistOPF phases it carries, and
then moves to the to-bus's base by core's `impedance_on_bus_base(pu, rated, bus)` = pu × (rated / bus)²
(core ask G6, below):

- `r_<ii>` = (r₁ + r₂ + mesh(1,2).r) on each of the unit's phases (`None` terms count 0; mesh r is where the DSS
  importer puts a regulator's stand-in %R).
- `x_<ii>` = mesh(1,2).x on each phase. Off-diagonals stay 0.0: the bank is per phase.
- `b_*`: blank (no line charging).
- `g_sh_<i>`, `b_sh_<i>`: the core admittance (`model.core`) on each phase, moved to the from-bus by
  `admittance_on_bus_base`. CIM's core is `g + j b` (an inductive `b` is negative, export-getters rule 5a) and
  DistOPF's is `g - j b_sh` at the from-bus in pu on `s_base`, so `b_sh = -b`, positive when inductive. Unset in CIM
  → blank (FBS reads NaN as 0). See D3-2 for the sign.
- `v_ln_base`, `z_base`: the to-bus's (DO-2); `z_base` is `cimtables.impedance.z_base(to_end, 3 * s_base, on_system_base=True)`, the to-end's
  BaseVoltage on the system power (without `on_system_base` it would take the end's ratedU and ratedS).
- The winding connection (D, Y, Yn), the phase shift and `rground`/`xground` are untranscribed (D3-1).
- `status`: CLOSED (a transformer is never `role=open`).

A regulator's AUTO form reads the same way: its ends' `baseU` (the coil voltage) is the pu voltage, its mesh
gives r and x, and it has no core.

### Parallel units on disjoint phases (a bank)

The IEEE13 regulator is three single-phase VoltageRegulators between `brkr` and `rg60`, one per phase. D2 raises on
two branches between one pair of buses. D3 relaxes this: closed branches between the same pair of buses, of one
`type`, whose phases don't overlap, are written as **one** row (D3-4). The phases are the union, each column comes
from the unit that carries that phase, and `name` is the units' names joined by `+` in phase order. Overlapping
phases, or different types, still raise "is parallel to". Upstream's converter sums every column of parallel
branches, which is the same thing when the phases are disjoint.

### reg_data (DO-7)

One `RegulatorRecord` per transformer row that has at least one RatioTapChanger with `lowStep < highStep`:

| column | from |
|---|---|
| `fb`, `tb`, `from_name`, `to_name` | the transformer row's |
| `tap_<i>` | position − `neutralStep` on each phase the tap changer's unit carries, position being `step` (`switch_state='actual'`) or `normalStep` (`'normal'`; D3-5); not a whole number → raise. Phases without a tap changer stay blank |
| `phases` | the phases with a `tap_<i>` |
| `ratio_min`, `ratio_max` | `get_tap_ratio(tap, which='low')`, `(which='high')` |
| `num_taps` | `highStep - lowStep` |

DistOPF takes one ratio per tap position, `1 + tap * (ratio_max - ratio_min) / num_taps`, so the phases of one row
must agree on `ratio_min`, `ratio_max` and `num_taps`, else raise. Two tap changers on one phase of one row raise
(DO-7). A tap changer on the end at the from-bus raises (D3-3): FBS multiplies the from-bus voltage by the ratio
toward the to-bus. A fixed tap (`lowStep = highStep`) is ratio 1, so it gives no row.

### Core asks

| # | ask | needed for |
|---|---|---|
| G6 (narrowed) | move `impedance_on_bus_base` and `admittance_on_bus_base` from `cimhub_raw`'s `importer/cimtbl/derived.py` into `cimhub_core.derived`; DistOPF is their second user. The mesh → star half of G6 is not needed (3 windings raise). **Done**: `cimhub_core.derived.per_unit` (`e2dddff`) | transformer rows |
| G20 | one documented sign for `CoreAdmittance.b`. Before: it depended on the form: a tank's was `percentMagnetizingCurrent`, a magnitude (positive); an end's was CIM's `b` verbatim, which the DSS importer writes as +%imag and the RAW importer as MAG2, negative when inductive. **Done**: the interim rule of `e2dddff` (positive) was reversed by `1e854a5` (cherry-picked here as `549645b`), following CGMES: CIM's `b` is the imaginary part of `g + j b`, so an inductive core is negative on every form, and the DSS importer writes end `b = -%imag` (export-getters rule 5a) | D3-2's follow-up; not blocking |

### Tests (planned)

Atoms, DSS decks through `regenerate.py`, with CSV goldens:
- `transformer/xfm1`: IEEE13's XFM1 (Yg-Yg, 500 kVA, 4.16/0.48 kV, XHL 2 %, %R 0.55 each), with %noloadloss and %imag
  added, between two lines. Hand-worked: r = 0.011 × 3e6 / 500e3 = 0.066, x = 0.12 pu; g_sh and b_sh per phase.
- `transformer/sub`: IEEE13_original's `Sub` (D-Yg, 115/4.16 kV, 5000 kVA, XHL 8 %, %R 0.5): a delta primary, diagonal.
- `transformer/bank` (built in place of `transformer/single_phase`): 1-phase transformers t1 on phase a and t2 on
  phase b between one bus pair, one merged row `t1+t2`; only t2 has a core.
- `regulator/ieee13`: Reg1-Reg3 with their RegControls and taps (steps 10, 8, 11). One merged row
  `xf_reg1+xf_reg2+xf_reg3`, `tap_a..c` = 10, 8, 11, ratio 0.9-1.1, 32 taps. FBS gives rg60 about 1.0625 × brkr on
  phase a, minus the drop.
- `regulator/ganged`: one 3-phase regulator with one tap changer: the same tap on a, b, c.

Raises, one atom each: IEEE13_CDPSM's 3-winding `Sub3`, an off-nominal ratio (4.16/0.46 kV rated on 4.16/0.48 kV
buses), a line-to-line 1-phase coil, a tap on the from-bus end (a regulator's buses reversed), and a bank whose
units differ in `num_taps`. Each atom's case loads and solves with DistOPF as in D2.

### As built (D3)

- Modules as planned, plus `exporter/phases.py` (`phase_letters`, `phases_text`, moved out of `branches.py` so that
  `transformers.py` can use them without a cycle). `ExportContext` gains `switch_state` and holds `groups` (each
  branch_data row's SortedRows, the tree row first; `cim_to_distopf.branch_groups`) in place of `rows`. `bus_ids` no
  longer raises on a second branch between one bus pair; `branches.branch_record` merges the group or raises "is
  parallel to".
- A lone 1-phase transformer raises (`errors/single_phase_system`): the topology walk bases its secondary as a
  single-phase system at the coil's 277 V nominal, which core reads as 160 V LN, off the coil's 277 V by √3. The
  planned `transformer/single_phase` is `transformer/bank` instead, whose secondary is a 2-phase 480 V system.
- D3-2 as built follows G20's final rule (`549645b`): `b_sh = -model.core.b`, and a positive `b` (a capacitive core)
  raises, citing export-getters rule 5a. The interim rule (`d4ae609`) took `b` positive; the goldens are the same under
  both, since `b_sh` is positive either way. `transformer/xfm1` was regenerated: its end 1 `b` is now -1.0 %.
- D3-5: the DSS importer writes `step` and no `normalStep`, so `switch_state='normal'` on a DSS-born regulator raises
  "normalStep is unset". There is no positive atom for a normal position yet.
- `regulator/ieee13`'s FBS solve gives n2/n1 = 1 + tap × 0.2 / 32 on each phase within 1e-4 (no load, so no drop).
- Fail-fast rules with no atom yet (each raises in code): parallel branches of different types; two units of one
  transformer on one phase; a unit joining different phases; a PhaseTapChanger; a positive core `b`; a tap position
  that is not a whole step; two tap changers on one phase; a unit with no mesh impedance.

### Decisions for D3 (approved 2026-12-07)

| # | question | proposal |
|---|---|---|
| D3-1 | delta and other non-wye 3-phase units | **Write them as diagonal per-phase impedances, as upstream's converter**. DistOPF has no winding connection, so the 30° shift and the zero-sequence path are untranscribed, and magnitudes are right for balanced flow. Or raise on any D/Z winding (but IEEE13's substation is D-Yg) |
| D3-2 | the sign of the core `b` | **A positive `b` → `b_sh` (inductive, as the tank form and the DSS importer); a negative one raises**, naming G20, until core documents one sign. Or write `b` as is; or `b_sh = -b` (the RAW / pi-model sign). *Superseded by G20 (`549645b`): `b_sh = -b`, a positive `b` raises; see As built* |
| D3-3 | a tap changer at the from-bus end | **Raise.** Or negate the tap, as upstream's converter (`direction = -1`), which is only first-order right: 1/(1 + k·s) ≈ 1 − k·s |
| D3-4 | parallel branches on disjoint phases | **Merge into one row of the same type, names joined by `+`**. Or merge only transformer-type rows and keep raising for lines and switches |
| D3-5 | tap position | **`switch_state` also picks the tap position** (`step` or `normalStep`), one snapshot option. Or a separate `tap_state` keyword |

## D4: loads (spec approved 2026-12-08: D4-1 and D4-2 in core, D4-3 as recommended, D4-4 the group's name)

### Layout and API

```
src/cimhub_distopf/exporter/
  loads.py        a bus's pl_*, ql_*, cvr_p, cvr_q from its EnergyConsumers
  per_unit.py     power_pu: W or VAr to pu on s_base (DO-3's one place; D5 and D6 reuse it)
```

Core (`cimhub_core/derived/load.py`, G9 and G10, added on this branch by the user's leave, since the core owner works
on another branch): `delta_to_wye(loads)` takes `get_phase_loads`' `PhaseLoads` of a delta load and gives the wye
injections per phase; `cvr_factors(response)` takes `get_load_response`'s `LoadResponse` and gives `CvrFactors(p, q)`.

`to_model` keeps its signature. `buses.bus_record` takes each bus's load columns from `loads.py`, and `LATER` loses
`EnergyConsumer`. A load reaches its bus through its terminal's ConnectivityNode. A load on a node with no bus id
raises (an isolated node already raises in D2).

### Equipment coverage in D4

| CIM | D4 |
|---|---|
| EnergyConsumer, ConformLoad, NonConformLoad; `phaseConnection` Y or Yn | `pl_<ph>`, `ql_<ph>` on each phase conductor |
| the same, `phaseConnection` D on 3 conductors | branches AB, BC, CA, each turned into wye injections (D4-1) |
| the same, D on 2 conductors | its one branch, turned into wye injections (D4-1) |
| D on 1 conductor; `phaseConnection` I or G | raise: no phase-to-phase branch, or no DistOPF form |
| a load on s1/s2 | raise "mapped in D9" |
| a load on a phase its bus doesn't have | raise: DistOPF drops it (`check_connection`) |
| out of service (`get_in_service(which=switch_state)` false) | skipped, as D2 |
| `LoadResponseCharacteristic` | `cvr_p`, `cvr_q` (D4-2, D4-3) |
| a ConformLoad's LoadGroup | `load_shape` = the group's name (D4-4); its schedule waits for D7 |
| a NonConformLoad's LoadGroup | raise: its schedule is in value units, and `load_shape` names a multiplier |

Ungrounded wye (`grounded` false) is written as wye. At balanced voltages its phase currents equal those of a grounded
wye. DistOPF has no neutral to tell them apart.

### bus_data load columns

| column | from |
|---|---|
| `pl_a..c`, `ql_a..c` | the sum over the bus's loads of `get_phase_loads(consumer, "W", "VAr").per_phase` (wye), or of the D4-1 injections (delta), each divided by `s_base` (`per_unit.power_pu`, DO-3) |
| `has_load` | true when the bus has an in-service load, even one of zero power |
| `cvr_p`, `cvr_q` | D4-2 per load, then D4-3 per bus; 0 on a bus with no load |
| `load_shape` | `export_name(group, name_source)` of the bus's ConformLoads' one LoadGroup (D4-4); blank when none has one. Loads on one bus with two groups, or some with a group and some without, raise (DO-4 for shapes) |
| `pl_s1..`, `ql_s1..`, `pl_s1s2`, `ql_s1s2` | 0 (D9) |

CIM gives a load no rated voltage: p and q are at the BaseVoltage. So there is no rated-to-base rescale. Upstream's
converter multiplies by `(bus base / load kV) ** cvr`, and the DSS importer refuses a kV more than 1 % off its bus.

### Delta to wye (D4-1)

`cimhub_core.derived.load.delta_to_wye` (G9). A delta branch from phase i to phase j (i to the next phase in a, b, c, a order, so CA is c→a) with power S draws
`S / √3 ∠ −30°` at i and `S / √3 ∠ +30°` at j at balanced voltages. Upstream's converter writes the same. The two
injections sum to S. A balanced 3-phase delta comes out as S/3 per phase, as a wye. A branch's S is the consumer's
`per_phase` value: cimtables names the branch children of a delta consumer A = AB, B = BC, C = CA, as the GLM
exporter reads them. A 2-conductor delta is one branch carrying the total.

### CVR (D4-2, D4-3)

`cimhub_core.derived.load.cvr_factors` (G10). DistOPF models a load as P = P0 (1 + cvr_p / 2 · (V² − 1)), and Q the same with `cvr_q`. Its slope at V = 1 is cvr, so:

- ZIP (`exponential` false): `cvr = 2·Z + I`, from the p (or q) impedance and current fractions of
  `get_load_response`. It is exact for constant power (0) and constant impedance (2). For constant current (1) the
  error is (V − 1)² / 2, which is 0.125 % of P0 at 0.95 pu.
- Exponential: `cvr` = the voltage exponent, exact for 0 and 2.
- A bus has one `cvr_p` and one `cvr_q`. Several loads on one bus give the |p|-weighted mean (`cvr_q` by |q|), as
  upstream's converter does. Their total then has the right slope at V = 1.

### Tests

Atoms are DSS decks through `regenerate.py`, with CSV goldens, each solved in FBS as D2 and D3:

- `load/wye`: a 3-phase wye model 1 load and IEEE13's 611 (1-phase wye on c, model 5, so cvr 1, 1).
- `load/delta`: IEEE13's 671 (3-phase delta, model 1) and 646 (delta on 2.3, model 2). Hand-worked: 671 is
  1155/3 kW and 660/3 kVAr per phase; 646's b is (230 + j132) / √3 ∠ −30° kVA, its c the same at +30°.
- `load/mixed`: model 1 (100 kW) and model 2 (300 kW) on one bus, so `cvr_p` = (0 · 100 + 2 · 300) / 400 = 1.5, and
  model 4 (CVRwatts 0.8, CVRvars 3) on another.
- Upstream parity: upstream's `DSSToCSVConverter` on each load deck gives the same `pl_*`, `ql_*`, `cvr_*` by bus
  name, within its `(base / kV) ** cvr` rescale (rel 2e-3 for 2.4 kV on a 4.16 kV bus).
- ZIP with mixed fractions: a unit test of the CVR function on `LoadResponse` values (the DSS importer raises on model
  8, so there is no atom).
- Raises, one atom each where the DSS importer can make one: a load on a phase its bus doesn't have. The rest (I/G
  connection, 1-conductor delta, s1/s2) are hand-edited `.cimtbl` atoms or listed as untested fail-fast rules.

### As built (D4)

- Modules as planned. `ExportContext` gains `consumers`, the in-service EnergyConsumers by mRID. `MAPPED` gains
  `EnergyConsumer`, and `errors/has_load` is gone.
- Core: `cimhub_core/derived/load.py` (`delta_to_wye`, `cvr_factors`, `CvrFactors`, `NEXT_PHASE`) with
  `cimhub_core/tests/test_derived_load.py`. The delta injections are checked there against V · conj(I) at balanced
  voltages, and the ZIP slope against a numerical derivative.
- Atoms: `load/wye`, `load/delta`, `load/mixed`, as planned, and `load/shape` (two ConformLoads of one yearly
  LoadShape). The DSS importer drops the shape's points without a `time_points` sidecar, which D4 doesn't read. Raises:
  `errors/two_shapes`, `errors/load_missing_phase`.
- Upstream parity holds on wye, delta and mixed: `pl_*`, `ql_*` and `cvr_*` by bus name, exact except 611's
  (2401.78 / 2400) ** 1 rescale. Upstream refuses `load/shape`: it will not resample a 1 h LoadShape to its 1 ms
  solution step.
- FBS in place of the planned solve check: FBS on each export matches OpenDSS's own solve of the deck within 1e-3 pu.
  The wye cases agree to about 1e-5, and `load/delta` to 4e-4, the rotation's balanced-voltage assumption at about
  0.97 pu. An unloaded phase may sit above the source (n1's phase a in `load/wye`, at 1.0014 in both), from the line
  coupling under the 1-phase load on c.
- Fail-fast rules with no atom yet (each raises in code): a delta load on one conductor; `phaseConnection` I or G; a
  NonConformLoad with a group; a load on s1/s2 (D9); a load on a node with no bus id.

### Decisions for D4 (approved 2026-12-08)

| # | question | proposal |
|---|---|---|
| D4-1 | delta loads (DO-9 said raise) | Turn each branch into wye injections at balanced voltage, ±30°, as upstream; spoke-local in `loads.py`. Or raise, as DO-9 planned, which blocks IEEE13 (671, 692 and 646 are delta). **Or core G9 in `derived` (chosen)** |
| D4-2 | CVR from the load response | `cvr = 2·Z + I` (ZIP), the exponent (exponential); spoke-local. **Or core G10 in `derived`, as planned (chosen)** |
| D4-3 | several loads on one bus with different CVR | **The |p|-weighted (|q|-weighted) mean, as upstream**. Or raise when they differ |
| D4-4 | `load_shape` | Blank until D7, which writes the shape and its `schedules.csv` column together. **Or write the group's name now (chosen)**: until D7 DistOPF reads the shape, whose column is missing, as a multiplier of 1 |

## D5: DER (spec approved 2026-12-08, D5-1 to D5-4 as recommended)

### Layout and API

```
src/cimhub_distopf/exporter/
  generators.py   gen_data rows: a bus's PV inverters and synchronous machines, summed per phase
  batteries.py    bat_data rows: a bus's battery inverters, summed
  per_unit.py     gains energy_pu: Wh to pu·h on s_base (DO-3)
```

`to_model` keeps its signature and now also returns `GeneratorRecord` and `BatteryRecord` rows. The writer already
leaves out an empty optional table (D1). `buses.bus_record` sets `has_gen` on each bus with a gen_data row. `LATER`
loses `PowerElectronicsConnection` and `SynchronousMachine`, and `ExportContext` gains the in-service ones by mRID, as
`consumers`. A DER reaches its bus through its terminal's ConnectivityNode, with the same raises as a load (D4).

Core: `get_battery_unit` gains `efficiency_unit` (default `'percent'`, as today), so D5 reads the efficiencies with
`efficiency_unit='pu'` (G11, D5-4). `get_qty` already reads a PerCent as `'pu'`.

### Equipment coverage in D5

| CIM | D5 |
|---|---|
| PowerElectronicsConnection with one PhotoVoltaicUnit | gen_data (DO-5) |
| SynchronousMachine | gen_data (DO-5) |
| PowerElectronicsConnection with one BatteryUnit | bat_data (DO-5) |
| a connection with no unit, several units (a PV and a battery behind one inverter) or another unit kind | raise (`get_inverter_unit`, DO-5) |
| AsynchronousMachine, any other conducting equipment | raise "not mapped", as now |
| out of service (`get_in_service(which=switch_state)` false) | skipped, as D2 |
| `phaseConnection` Y, Yn; a machine (CIM gives it none) | per phase as `get_der_output` gives it |
| `phaseConnection` D | D5-3 |
| on s1/s2 | raise "mapped in D9" |
| on a phase its bus doesn't have | raise, as D4 |
| a generator with p < 0 (absorbing) on a phase | raise: DistOPF's generators can't absorb P (Pyomo checks `p_<ph> >= 0`) |
| a device schedule (`EnergyConnectionSchedule`) | not read: `gen_shape` waits for D7 |

### gen_data (one row per bus, DO-4)

| column | from |
|---|---|
| `id`, `name` | the bus id and name |
| `p_<ph>`, `q_<ph>` | the sum over the bus's generators of `get_der_output(eq, "W", "VAr", sign="generation").per_phase` (D5-1), divided by `s_base` |
| `s_<ph>_max` | the sum of each generator's `rated_s / conductors` (`get_inverter_rating`, `get_machine_rating`; ratedS is required, so a missing one raises) |
| `q_<ph>_min`, `q_<ph>_max` | the sum of each generator's `min_q / conductors`, `max_q / conductors` in the generation sign; blank when any generator on that phase has no limit |
| `phases` | the union of the generators' phases |
| `control_variable` | blank: fixed P and Q, the snapshot CIM holds |
| `gen_shape` | blank until D7. A CIM device schedule is the device's own W over time, not a shared multiplier, so D7 settles the column. With no schedules.csv, DistOPF holds p constant |
| s1/s2 columns, `primary_phase` | 0 / blank (D9) |

### bat_data (one row per bus, DO-4)

| column | from |
|---|---|
| `id`, `name` | the bus id and name |
| `s_max` | the sum of `get_inverter_rating(...).rated_s` |
| `energy_capacity` | the sum of `get_battery_unit(...).rated_e` in Wh, by `per_unit.energy_pu` (Wh / (s_base · 1 h)). Unset raises: DistOPF requires it above 0 |
| `start_soc` | Σ storedE / Σ ratedE (D5-2) |
| `min_soc` | Σ minimumE / Σ ratedE (D5-2) |
| `max_soc` | blank: CIM has no maximum (DistOPF reads 1) |
| `charge_efficiency`, `discharge_efficiency` | `get_battery_unit(..., efficiency_unit="pu")` (D5-2, D5-4). Batteries on one bus with different efficiencies raise |
| `annual_cycle_limit` | blank: no CIM home (DistOPF reads 365) |
| `control_variable` | blank: fixed p and q (upstream's converter writes `P`) |
| `p`, `q` | the sum of `get_der_output(eq, "W", "VAr", sign="generation").total` (discharge positive), divided by `s_base`. DistOPF splits them evenly over `phases` |
| `q_min`, `q_max` | the sum of `get_inverter_rating(...).min_q`, `max_q` in the generation sign; blank when any battery has no limit |
| `phases` | the union of the batteries' phases |

### Tests (planned)

Atoms are DSS decks through `regenerate.py`, with CSV goldens and hand values, each solved in FBS against OpenDSS's
own solve of the deck (D4's check):

- `der/pv`: a 3-phase PVSystem (Pmpp 500 kW, irradiance 1, kvar 100, kVA 600) and two 1-phase PVSystems on one bus
  (summed per phase).
- `der/machine`: a 3-phase Generator, model 1 (1000 kW, 300 kvar, kVA 1500), which is a SynchronousMachine.
- `der/battery`: a discharging Storage (200 kW, kWrated 250, kWhrated 1000, %stored 60, %reserve 20, efficiencies
  95 / 90) and a charging one on another bus.
- Upstream parity: upstream's `DSSToCSVConverter` on each deck gives the same `p_*`, `q_*`, `s_*_max`,
  `q_*_min`/`max` by bus, and the same battery `s_max`, `energy_capacity`, `start_soc`, `min_soc`, efficiencies and
  `p`, `q`. The PV atom uses irradiance 1, where upstream's Pmpp equals CIM's p (D5-1).
- Raises: a generator absorbing P, two batteries with different efficiencies, a DER on a phase its bus doesn't have.
  Hand-edited `.cimtbl` atoms, or listed as untested rules: several units on one connection, a wind unit.

### Decisions for D5 (approved 2026-12-08)

| # | question | proposal |
|---|---|---|
| D5-1 | generator `p_<ph>` | **CIM's p, the snapshot output (`get_der_output`), so FBS matches OpenDSS**. Or a PV unit's maxP (Pmpp), as upstream's converter, the available power before a shape |
| D5-2 | battery values CIM leaves unset | **storedE and ratedE are required (raise); minimumE and the efficiencies are blank when unset** (DistOPF reads 0 and 1). Or all blank (DistOPF reads start_soc as 0.5, the old fallback §5 dropped). Or all required |
| D5-3 | a delta DER (`phaseConnection` D) | **Rotate it with core `delta_to_wye`, as delta loads (D4-1)**: its type hint widens to take `get_der_output`'s `DerOutput`, which has the same fields. Or raise |
| D5-4 | G11, efficiency in pu | **Add `efficiency_unit` to core `get_battery_unit` on this branch, as G9 and G10**. Or ask the core owner and raise on batteries until it lands |

### As built (D5)

- Modules as planned, plus `devices.py`: a shunt device's bus (`device_node`), its power per phase letter
  (`phase_power`: wye as given, a machine as wye, delta through `delta_to_wye`) and `sum_or_none`, shared by loads
  and DER. `loads.py` now uses it. `per_unit.power_pu` takes one value (W, VAr or VA; None stays blank), and
  `energy_pu` is new.
- `ExportContext` gains `generators` and `batteries`, split by `der_table` (DO-5). `MAPPED` gains
  PowerElectronicsConnection and SynchronousMachine, and `LATER` holds only ShuntCompensator (D6). `to_model` works
  out the bus phases once (`buses.bus_phases`) and hands them to loads, generators and batteries.
- Core: `get_battery_unit(..., efficiency_unit='percent'|'pu')` (G11) and `delta_to_wye` on a `DerOutput` (D5-3),
  each with a test.
- Atoms: `der/pv`, `der/machine`, `der/battery` as planned. Raises: `errors/gen_absorbing`,
  `errors/battery_efficiencies`, `errors/der_missing_phase`.
- Upstream parity holds on all three decks, exact (abs 1e-12) on every value D5 writes. Upstream also writes ±s for
  the machine's q limits, which CIM leaves unset, and names a row after its first device, not after its bus (DO-4).
- FBS on each export matches OpenDSS's own solve within 1e-5 pu (about 1e-6): every DER in the atoms is constant P
  and Q.
- A battery's p, q and ratings are bus totals. DistOPF splits them evenly over `phases`, so two 1-phase batteries of
  different size on one bus come out balanced. No atom has one.
- Fail-fast rules with no atom yet (each raises in code): an inverter with no unit, several units or a wind unit;
  ratedE or storedE unset; a delta DER on one conductor; a DER on s1/s2 (D9); a DER on a node with no bus id.

## D6: capacitors (spec approved 2026-12-08, D6-1 to D6-3 as recommended)

### Layout and API

```
src/cimhub_distopf/exporter/
  capacitors.py   cap_data rows: a bus's shunt capacitors, summed per phase
```

`to_model` keeps its signature and now also returns `CapacitorRecord` rows. `buses.export` sets `has_cap` on each bus
with a cap_data row, as `has_gen`. `MAPPED` gains `LinearShuntCompensator`, `LATER` is gone (every class D2 to D6
doesn't map raises "not mapped"), and `ExportContext` gains the in-service capacitors by mRID, as `consumers`. A
capacitor reaches its bus through `devices.device_node`, with the same raises as a load (D4). No core change: the
getter is `get_shunt_reactive_power`.

### What DistOPF reads

`q_<ph>` is a nominal Q in pu on s_base, which both solvers scale by the bus voltage squared (Pyomo
`q_cap = cap_q_nom · v2`; FBS the same). So it is Q at 1 pu of the **bus's** base voltage, and `q` must be ≥ 0 (Pyomo's
`validate_cap_data`). A row has no on/off column: FBS takes every row as on, and Pyomo's mixed-integer mode
(`cap_mi`) switches each phase of a row on or off as one step. Upstream's converter writes
`kvar · (bus base / rated kV)² / s_base / phases`, skips a capacitor whose steps are all off, and sums by bus.

### Equipment coverage in D6

| CIM | D6 |
|---|---|
| LinearShuntCompensator | cap_data |
| NonlinearShuntCompensator, any other conducting equipment | raise "not mapped" |
| out of service (`get_in_service(which=switch_state)` false) | skipped, as D2 |
| no section in service | D6-1 |
| `phaseConnection` Y, Yn | the total split evenly over its phase conductors (`get_shunt_reactive_power(...).per_phase`) |
| `phaseConnection` D | D6-2 |
| a negative Q (a shunt reactor, bPerSection < 0) | raise: DistOPF's q is ≥ 0 |
| a BaseVoltage other than its bus's | raise: its Q would be on another base |
| `gPerSection`, a per-phase `bPerSection` | raise (core `get_shunt_reactive_power`) |
| on s1/s2; on a phase its bus doesn't have | raise "mapped in D9"; raise, as D4 |
| RegulatingControl (a CapControl), aVRDelay, switchOnCount, voltageSensitivity | untranscribed: cap_data has no control settings (the OPF switches capacitors itself, FBS holds them on) |

### cap_data (one row per bus, DO-4)

| column | from |
|---|---|
| `id`, `name` | the bus id and name |
| `q_<ph>` | the sum over the bus's capacitors of `get_shunt_reactive_power(shunt, "VAr", sections=switch_state, voltage="base").per_phase` (D6-1), divided by `s_base`. `voltage="base"` gives b · V_base², which is upstream's rated-to-base rescale with no unit math in the spoke |
| `phases` | the union of the capacitors' phases |
| `q_s1`, `q_s2` | 0 / blank (D9) |

### Tests (planned)

Atoms are DSS decks through `regenerate.py`, with CSV goldens and hand values, each solved in FBS against OpenDSS's
own solve (D4's check, within 1e-5 where every load is constant power):

- `capacitor/wye`: IEEE13's Cap1 (3-phase, 600 kvar at 4.16 kV) on n1, and on n2 IEEE13's Cap2 (phase c, 100 kvar at
  2.4 kV, so 100 · (4160/√3 / 2400)² kvar at base) with a 50 kvar one on phase a, summed into one row `ac`.
- `capacitor/switched`: a 3-phase delta bank of two 150 kvar steps with one in service (`states=[1 0]`), and a bank
  with its one step off (no row, D6-1).
- `feeder/ieee13` (D6-3): the whole public IEEE13 feeder exports, loads in `create_case` with warnings as errors
  (upstream's `CaseValidator`), and FBS solves it.
- Upstream parity: upstream's `DSSToCSVConverter` gives the same `q_*` by bus on every deck, IEEE13's included.
- Raises: a 2-conductor delta capacitor (a deck); a shunt reactor and a NonlinearShuntCompensator (hand-edited
  copies of `errors/has_capacitor`, which goes: no class is "mapped later" after D6).

### Decisions for D6 (approved 2026-12-08)

| # | question | proposal |
|---|---|---|
| D6-1 | which sections `q` counts | **The sections in service by `switch_state` (`sections` for 'actual', `normalSections` for 'normal'), so FBS matches OpenDSS; a capacitor with none in service writes no row**, as upstream skips one with every step off. A bank with 2 of 3 sections in becomes one 2-section step the OPF can switch. Or the whole bank (`maximumSections`): the OPF can switch every section, but FBS then counts banks as on that CIM has off |
| D6-2 | a delta capacitor | **A 3-phase delta bank is split evenly over its phases (exact at balanced voltages, like a wye bank); a delta capacitor on 2 conductors raises**: its wye equivalent puts ±P on each phase, which cap_data can't hold. Every capacitor in cimhub_opendss's public decks (IEEE13, IEEE123, EPRI K1 and M1) is wye. Or split every delta evenly, as upstream does (dropping that P) |
| D6-3 | the IEEE13 deck for the D2-1 exit | **A copy of the public `IEEE13Nodeckt.dss` (cimhub_opendss's `decks/IEEE/IEEE13_original`) as `feeder/ieee13.dss`, with its redirect to `IEEELineCodes.dss` dropped (unused: the deck defines its own `mtx60x` codes), its BusCoords dropped (coordinates are blank, D2-3) and the deck's own commented-out alternate script enabled (the published taps, `Controlmode=OFF`)**, so OpenDSS solves at the taps CIM holds. FBS then matches OpenDSS within 5e-3: upstream's own converter on that deck is 3.7e-3 off, from DistOPF's model, and ours is within 4e-4 of upstream's FBS; D8 explains the gap table by table. Or the deck verbatim, with no FBS check (its RegControls move the taps in OpenDSS's solve, 0.08 pu off) |

### As built (D6)

- `capacitors.py` as planned. `MAPPED` gains LinearShuntCompensator and `LATER` is gone, so `check_coverage` raises
  "not mapped" on every other conducting equipment class. `ExportContext` gains `capacitors`, and `buses.export`
  takes the cap_data bus ids for `has_cap`. No core change.
- The OpenDSS importer maps only one-step capacitors, so the multi-section case is `capacitor/sections`, a
  hand-edited copy of `capacitor/switched` (two 300 kvar sections, one in service): 'actual' writes one section,
  'normal' two.
- Atoms: `capacitor/wye`, `capacitor/switched`, `capacitor/sections`, `feeder/ieee13`. Raises:
  `errors/capacitor_delta_two_wire` (a deck), `errors/shunt_reactor` and `errors/nonlinear_shunt` (hand-edited from
  the removed `errors/has_capacitor`; the second is `test_export_network`'s "not mapped" case).
- Upstream parity: the same `q_*` by bus on `capacitor/wye`, `capacitor/switched` and `feeder/ieee13` (abs 1e-9 kvar).
  Upstream joins a row's phases in device order (`ca`); we write them in a, b, c order (`ac`).
- FBS against OpenDSS: `capacitor/wye` 3.7e-6, `capacitor/switched` 7.9e-7 (tested within 1e-5); `feeder/ieee13`
  3.9e-3 (tested within 5e-3; upstream's converter on the same deck is 3.7e-3 off, and D8 explains the gap).
- The whole IEEE13 feeder exports under `switch_state='actual'`. Under 'normal' it raises, because its tap changers
  have no `normalStep` (D3's rule).
- Fail-fast rules with no atom yet (each raises in code): a capacitor whose BaseVoltage differs from its bus's; a
  phaseConnection other than Y, Yn or D; a capacitor on s1/s2 (D9); `gPerSection` or a per-phase `bPerSection`
  (core).

## D7: schedules (spec approved 2026-12-11, D7-1 to D7-4 as recommended)

### Layout and API

```
src/cimhub_distopf/exporter/
  schedules.py    schedules.csv columns: the load groups' curves and each gen_data row's multiplier
```

`DistopfExporter(time_points=None)` and `cim_to_distopf(network, destination, *, time_points=None, **opts)` take the
TimePoint tables of the network's schedules (`cimhub_core.time_points.read_time_points`, or the dict an importer
fills), as `DssExporter` does. Without them no `schedules.csv` is written and one WARNING names every schedule whose
points are dropped. `rows_by_schedule` is imported only when `time_points` is given, so cimhub_distopf still needs no
pyarrow (the `time-points` extra waits for the bootstrap session's re-lock, as only it edits `uv.lock`). `to_model`
returns `ScheduleColumn` records beside the tables; the writer already puts them under a 0-based `time` column (D1).
No core change: the getters are `get_group_schedule`, `get_schedule_points` and `get_device_schedule`.

### What DistOPF reads

`schedules.csv` has one row per step, `time` 0, 1, ..., and one column per curve. Both solvers (FBS and Pyomo) read:

- a load: the column named by its bus's `load_shape` (blank reads as `default`) multiplies `pl_*` and `ql_*`; failing
  that, `<shape>.<ph>.p` / `.q`, then `<shape>.p` / `<shape>.q`. A missing column, or a blank cell, is 1.
- a generator: the column named by `gen_shape` multiplies `p_<ph>`, which is the "nominal (available) power before
  gen_shape". `q_<ph>` is held at its value at every step. A blank `gen_shape` follows a column named `PV` when one
  exists, else p is constant. A named shape with no column raises, and so do negative values.
- the swing voltage `v_a..v_c` and `price`: optional columns CIM has no source for (untranscribed).

The step length is not in the CSVs: it is `create_case(..., delta_t=<hours per step>)`, and the steps solved are
`start_step` and `n_steps`. The exporter can't write them; the case's user passes them (the docs and the tests say
so). Upstream's converter takes the first 96 multipliers of each LoadShape and raises when a shape's interval differs
from the solution step.

### Equipment coverage in D7

| CIM | D7 |
|---|---|
| a ConformLoadGroup's one time series (`get_group_schedule(...).schedule`) with points | column(s) named by `load_shape` (D4-4) |
| the same, value units other than none / unset | raise: `load_shape` names a multiplier (as the DSS exporter) |
| a group whose schedules are days by Season or DayType | raise: schedules.csv holds one time series |
| a group with no schedule, or a schedule with no points | no column: DistOPF reads 1 (as D4-4); no points is in the WARNING |
| a PV inverter's or SynchronousMachine's `EnergyConnectionSchedule` with points (`get_device_schedule`) | its gen_data row's `gen_shape` and column (D7-1, D7-2) |
| a battery inverter's `EnergyConnectionSchedule` | D7-3 |
| points not evenly spaced (`step` None); two schedules on one device | raise (core raises on the second) |
| a NonConformLoad's group | raise, as D4 |

### Columns

| column | from |
|---|---|
| `<group name>` | a group with value1 only, or value2 equal to value1 at every point: value1 (p and q follow it) |
| `<group name>.p`, `<group name>.q` | a group whose value2 differs: value1 and value2 |
| `<bus name>_gen` (upstream's name for a blended shape) | the gen_data row's multiplier, D7-1; the row's `gen_shape` names it |

Every column covers the same steps: the schedules' start (a group's `startTime`, a device's first point), step
(`timeStep`, the device's `step`) and number of points must agree, else raise naming each one. There is no resampling
and no truncation. A column named `time`, `default`, `PV`, `price` or `v_a..v_c`, or two columns with one name (a group
named `n2_gen`), raise: DistOPF reads those names with another meaning.

### Generators (one row per bus, DO-4)

A bus's generators share one `gen_shape`, which scales every phase of the row by one multiplier. The row's output at
step t is p_ph(t) = the sum over its generators of their share of the phase: a scheduled one's points (its total p(t)
split over its phases as `get_der_output` splits its snapshot), an unscheduled one's snapshot p, held. Then (D7-1)
`p_<ph>` is the row's peak, max over t of p_ph(t), and the column is p_ph(t) / `p_<ph>`, which must be the same on
every phase of the row (else raise: one multiplier can't give it). A row with no scheduled generator has a blank
`gen_shape` and the D5 snapshot. A row whose peak is 0 keeps p 0 and a blank `gen_shape`.

`q_<ph>` is held by both solvers, so a scheduled generator's q points must be constant (D7-2). Its `q_<ph>` is then
that constant split over its phases, in place of the snapshot q. A schedule with no q points keeps the snapshot q.
A point with p < 0 raises, as D5's snapshot rule.

### Tests (planned)

Atoms are DSS decks through `regenerate.py`, which also writes the importer's time points beside each master
(`<case>.RegularTimePoint.parquet`, `<case>.EnergyConnectionTimePoint.parquet`; D7-4). The tests read them back with
`read_time_points`.

- `schedule/load`: a 4-point hourly LoadShape with mult only on n1's loads (one column), and one with mult and qmult
  on n2's (`.p` and `.q`).
- `schedule/der`: on n1 a 3-phase load on the first shape and a scheduled 3-phase PVSystem (`%cutin=0 %cutout=0`,
  pf 1); on n2 a scheduled 3-phase Generator (kvar 0) and an unscheduled 3-phase PVSystem (one blended `n2_gen`
  column). Hand values: n1's peak and multipliers from Pmpp × mult; n2's from (kW × mult + Pmpp) / its peak.
- A battery's schedule (D7-3), in its own deck: the WARNING and bat_data unchanged.
- Golden CSVs (schedules.csv among them); `create_case(n_steps=4, delta_t=1)` loads each with warnings as errors.
- FBS against OpenDSS in yearly mode (1 h steps): every bus's voltage at each of the 4 steps within 1e-5 pu, on
  `schedule/load` and `schedule/der`.
- Without `time_points`: no schedules.csv, the WARNING, the D4 and D5 records unchanged.
- Raises, one atom each: two shapes with different intervals; a PV at pf 0.9 (q follows p, D7-2); n2's PV on one
  phase only (the row's phases scale differently); a LoadShape named `default`. The rest (value units, days, uneven
  points) are listed as untested fail-fast rules, or hand-edited `.cimtbl` atoms where the importer can't make one.
- Upstream parity: none. Upstream's converter takes Pmpp as p and the LoadShape as the multiplier, so on these decks
  its gen columns equal ours only where the snapshot is the peak, and it refuses a 1 h shape at its 1 ms step (D4's
  `load/shape`). D8 compares the built-in cases.

### Decisions for D7 (approved 2026-12-11)

| # | question | proposal |
|---|---|---|
| D7-1 | a scheduled generator's `p_<ph>` and multiplier | **The row's peak over the schedule, and p(t) / peak (in [0, 1], like a PV shape)**: DistOPF's p is the available power before gen_shape, and a snapshot of 0 (a PV at night) still works. The D5 snapshot is not solved once a schedule is written (each step is p × its multiplier). Or the D5 snapshot and p(t) / snapshot, raising when the snapshot is 0 and a point isn't |
| D7-2 | a scheduled generator whose q points vary (a PV at pf 0.9) | **Raise: DistOPF holds q, so the case would give another q at every step but one**. Or write q constant (the snapshot) with one WARNING |
| D7-3 | a battery's schedule | **Not exported, named in the WARNING: bat_data has no shape; the OPF dispatches p, and FBS holds the bat_data p**. Or raise |
| D7-4 | the time points of the test atoms | **`regenerate.py` writes the importer's Parquet tables beside each master (a few KB; the first binary fixtures in the repo, made from the deck)**, so the FBS check runs on the importer's own points. Or the tests build them with `add_regular_time_points` / `add_device_time_points` from values written in the test (text only, but the points can drift from what OpenDSS solves, a PV's 20 % cut-in for one) |

### As built (D7)

- `schedules.py` as planned: the load groups' curves (`load_curves`), the one-timing check (`check_timing`), the
  reserved and repeated names, and the one WARNING (`warn_dropped`). `generators.py` makes each row's peak, multiplier
  and `<bus name>_gen` column (`row_output`) and checks a scheduled generator's points (`check_scheduled`).
  `ExportContext` gains `group_points` (None without time points) and `device_schedules` (the generators' schedules
  with points). `generators.export` now also returns the rows' curves. No core change.
- Atoms: `schedule/groups` (planned as `schedule/load`, whose master would share its name with the `load` part),
  `schedule/der`, `schedule/battery`. Raises: `errors/schedule_steps`, `errors/schedule_pf`,
  `errors/schedule_phases`, and `errors/schedule_reserved`, which names its LoadShape `price` (OpenDSS has a built-in
  LoadShape `default`). `regenerate.py` writes the importer's time points beside every master whose deck has yearly
  shapes (D7-4), `load/shape` and `errors/two_shapes` among them, and they regenerate byte for byte.
- On `schedule/der`, n1's row is its 450 kW peak (the snapshot is 500 kW) with multipliers 1/9, 2/3, 1, 1/3, and n2's
  is (300 kW × gshape + 60 kW) over its 360 kW peak.
- FBS over the 4 steps (`create_case(n_steps=4, delta_t=1)`, warnings as errors) against OpenDSS in yearly mode with
  1 h steps: `schedule/groups` 5.0e-6, `schedule/der` 1.7e-6 (tested within 1e-5). OpenDSS's first yearly solve is
  the shapes' first point, which is step 0.
- Without time points the export is D4's and D5's (no schedules.csv, `gen_shape` blank, the snapshot p), and the
  WARNING names every group and device with a schedule.
- Fail-fast rules with no atom yet (each raises in code): a group schedule's values in a unit other than none; a
  group with days by Season or DayType; a timeStep that is unset or not positive; device points not evenly spaced or
  with no p; a negative p at a step; a scheduled delta DER on 2 conductors; two columns of one name.

## D8: parity on IEEE13 (spec approved 2026-12-11, D8-1 to D8-3 as recommended)

D8 adds tests and this list, and no exporter code. The CIM is `atoms/feeder/ieee13` (D6-3: the public IEEE13 deck at
its published taps). Its export is compared table by table with two references, and solved in FBS beside the first.

```
tests/
  parity.py               read a case directory into {table: rows by key}; the differing (table, row, column)s
  test_parity_ieee13.py   our export against upstream's converter and upstream's built-in case
```

### How tables are compared

Each case's CSVs are read with pandas. A blank numeric cell reads as 0, which is how DistOPF reads the columns where
it matters (§Conventions). Rows are matched by name, not id, because the two numberings differ:

- bus_data, cap_data, gen_data, bat_data: by the bus name;
- branch_data and reg_data: by the (from, to) bus names, using `fb`/`tb` through the case's own bus ids where a file
  has no `from_name`.

A column is compared only when both files have it, and the ids (`id`, `fb`, `tb`) never are. `phases` is compared as a set of letters (upstream writes `cb`,
we write `bc`). Numbers match within `rel 1e-9, abs 1e-12`. The test collects every (table, row, column) that differs.
It then asserts that this collection is exactly the expected list below, so a new difference fails, and so does a
listed one that has gone.

### Upstream's converter on the same deck (`DSSToCSVConverter(feeder/ieee13.dss, s_base=1e6)`)

Measured on develop @ 56d0707. Everything else is equal: every line's r, x and b, Sub, XFM1, both capacitors, every
other load and cvr value, the taps, the phases and the bus bases.

| table, rows, columns | upstream | ours | why |
|---|---|---|---|
| branch_data `650`–`rg60` (the regulator bank), `r_aa..x_cc` diagonal | 2.022e-4 | 5.994e-5 | **Upstream bug**: `_get_transformer_zmatrix` writes each 1-phase unit as `eye(3)` · its r and x · tap², and `get_branch_data` sums the bank's three rows. So every phase carries all three units, at Σ tap² = 3.374 times one unit. Ours is one unit's impedance on its own phase (D3). This goes in the plan's §6 |
| branch_data `671`–`692` (the switch), `r_aa, r_bb, r_cc` | 1.73e-8 (the deck's r1, 1e-4 Ω per unit length, × the switch length 0.001) | 1.73e-4 (1 mΩ) | D2-2: CIM gives a switch no impedance, so the export writes the DSS rule's 1 mΩ |
| bus_data `611` `pl_c, ql_c`; `652` `pl_a, ql_a` | × (2401.78 / 2400)^cvr | the nameplate | D4: CIM gives a load no rated voltage, so there is no rated-to-base rescale. Upstream scales the constant-current and constant-Z loads by (bus base / load kV)^cvr |
| branch_data Sub, XFM1 and the regulator bank, `name` | `sub`, `xfm1`, `reg1reg2reg3` | `Sub`, `XFM1`, `Reg1+Reg2+Reg3` | names are the CIM names verbatim (D2). Upstream lowercases them and joins a bank's names |

FBS on the two cases differs by 3.3e-4 pu at most (bus 675). Swapping upstream's values for those three differences
into our export makes the two FBS solutions identical (0.0). The test asserts the two solutions are within 5e-4.

### Upstream's built-in `cases/csv/ieee13`

The built-in case is upstream's old converter (`dss_to_csv_converter_old.py`) run on upstream's own copy of the
deck (`cases/dss/ieee13_dss`), with three hand edits: cvr set to 0, Sub's and the regulators' impedances replaced, and
reg_data rows added for Sub and XFM1. Re-running the old converter reproduces every other value to 1e-9. Upstream's
deck runs its RegControls, so its taps are where OpenDSS's control loop stopped, and its loads are the powers drawn at
that solve's voltages. It also has no capacitance on several line codes. The built-in case is therefore a different
operating point of the same feeder, and the comparison checks what both cases should share:

| compared, expected equal | expected different, and why |
|---|---|
| the bus names, every bus's phases, `v_ln_base`, the swing bus and `v_a..v_c` | not compared: latitude and longitude (the built-in has coordinates; ours are blank, D2-3) and branch `status` (the built-in leaves it blank on every branch but the switch, and DistOPF reads blank as closed) |
| the branches as (from, to) pairs, their `type` and phases; every `type=line` row's r and x; XFM1 | Sub (built-in 8.79e-4 + j1.60e-3, hand-set; the deck's 6e-6 + j4.8e-5 is ours, and the old converter's) and the regulator bank (built-in 2.64e-3 + j4.79e-3, hand-set); the switch's r (the built-in's 1e-7 Ω, as upstream's converter) |
| cap 675 | cap 611: built-in 0.1, its 100 kvar at the 2.4 kV rating; ours 0.10015, at the bus base (D6, the same as upstream's converter) |
| the constant-power wye loads on 634, 645, 670 and 675 (within rel 2e-4: the built-in's are the powers OpenDSS's solve drew, up to 1.5e-4 off the nameplate) | 671, 646 and 692 (delta; the built-in splits each by the solved phase currents, ours evenly, D4-1) and 611 and 652 (voltage dependent; the built-in is the power at the solved voltage with cvr 0, ours the nameplate with cvr, D4); `cvr_p` and `cvr_q` on 611, 646, 652 and 692 (0 everywhere in the built-in) |
| – | reg_data: taps 9, 6, 9 (OpenDSS's RegControls on upstream's deck) against the published 10, 8, 11 (D6-3); the built-in's extra Sub and XFM1 rows (ratio 1, tap 0) |
| – | branch `b_*`: the built-in has no column (not compared) |

There is no FBS comparison with the built-in case, because its taps and loads are another operating point.

### FBS against OpenDSS (the D6-3 gap, explained)

Both exports solve within about 3.8e-3 pu of OpenDSS on the deck (ours 3.9e-3, upstream's 3.7e-3, test tolerance
5e-3). The gap is not in either converter; it comes from how DistOPF's model differs from OpenDSS's. The cause was
found by solving variants of the deck through upstream's converter. Each step below removes one cause, and the number
is the gap that remains:

| variant (each includes the ones above it) | gap | the cause it removes |
|---|---|---|
| the deck | 3.7e-3 | – |
| the delta loads (671, 646, 692) made wye at their even split, constant power | 9.2e-4 | **DistOPF has no delta load**: both converters split each one evenly over its phases (D4-1), which is exact only at balanced voltages. This is most of the gap |
| the regulator bank at one unit's impedance | 1.1e-3 | upstream's bank bug above (it happens to cancel some of the next cause) |
| a stiff source (MVAsc 2e9) | 1.0e-3 | DistOPF holds the swing bus at 1.0001 pu, while OpenDSS's Vsource has a Thevenin impedance (1.5e-4 at the sourcebus) |
| every load `Vminpu=0.8 Vmaxpu=1.2` | 4.7e-5 | **OpenDSS solves a load as constant impedance outside [Vminpu, Vmaxpu]**, default [0.95, 1.05]. IEEE13 has phase b at 1.053 pu on 671, 675, 680 and 692 |

The 4.7e-5 left over is under the tolerance of the D4 atoms. None of these causes is a value CIM holds and the export
drops, so the feeder test keeps its 5e-3 tolerance, and this table is its reason.

### Not compared

- Upstream's CIM importer and its `cases/cim/IEEE13.xml`: that file is CIM100, and CIMHub reads cim18v17 only.
- The other built-in cases (ieee34, ieee123 and others): they have no CIM atom here. A deck becomes an atom only
  with its own slice, and IEEE123 needs the split-phase work in D9.

### Tests (planned)

- `test_matches_upstreams_converter`: the table comparison above; the differing (table, row, column)s equal the
  listed set exactly.
- `test_fbs_matches_upstreams_converter`: the two cases' FBS voltages agree within 5e-4 pu.
- `test_matches_builtin_case`: the compared columns equal (the load columns within rel 2e-4), and the
  differing ones exactly the listed set.
- All three skip, with a message, when DistOPF is not installed (it is in the root dev group), as D6's parity test.
  The built-in case is read from the installed package (`distopf.CASES_DIR / "csv" / "ieee13"`), not from
  `.reference/`. A table one case leaves empty (upstream's gen_data) compares equal to one the other doesn't write.
- `parity.py` gets unit tests on small hand-written frames: name matching, `cb` against `bc`, blank against 0.

### Decisions for D8 (approved 2026-12-11)

| # | question | proposal |
|---|---|---|
| D8-1 | how exact the expected-difference lists are | **Exact sets of (table, row, column)**, so any new difference fails and the doc stays true. Or by column only (looser: a new row differing in a listed column passes unseen) |
| D8-2 | the built-in case, a different operating point | **Compare what both should share (topology, lines, XFM1, cap 675, the constant-power loads) and list the rest with its cause, no FBS.** Or only topology and line impedances. Or leave it out: it tests upstream's old converter more than our export |
| D8-3 | upstream's regulator bank impedance bug | **Record it in the plan's §6 with the measured 3.374 ×, as the other upstream issues; no change on our side.** Or also draft an issue for the DistOPF maintainers for you to file (I won't post anything) |

### As built (D8)

- `tests/parity.py` (`read_case`, `differences`) and `tests/test_parity_ieee13.py` as planned, with 5 tests. No
  exporter or core change. `fbs_check.fbs_voltages` is split out of `assert_fbs_matches_opendss`, so a case can be
  solved without OpenDSS.
- Against upstream's converter, the differing cells are exactly the four listed rows: 6 regulator cells, 3 switch
  cells, 4 load cells and 3 names. FBS on the two cases is within 3.3e-4 pu (tested within 5e-4).
- Against the built-in case, the planned rel 1e-5 on its constant-power loads was too tight: they are the powers
  OpenDSS's solve drew, up to 1.5e-4 off the nameplate (675's ql_a). The load columns are compared within rel 2e-4,
  every other column within 1e-9. The delta and voltage-dependent loads still differ by more than 9e-4. Coordinates
  and `status` are left out of that comparison, because the built-in fills them differently on every row.
- The regulator bank bug is recorded in the plan's §6 (D8-3).

## D9: split phase (spec approved 2026-12-11, D9-1 to D9-4 as recommended)

D9 maps the 120/240 V secondary that a centre-tap transformer feeds: the transformer, its triplex lines, and the
loads and DER on s1, s2 and across s1–s2. Today every s1/s2 conductor raises "mapped in D9" (`phases.py`,
`devices.py`, `transformers.py`).

### Layout and API

```
src/cimhub_distopf/exporter/
  split_phase.py   center_tap_xfmr and triplex_line rows; each secondary bus's primary phase
```

`to_model` keeps its signature. `branches.py` and `transformers.py` hand split-phase equipment to `split_phase.py`.
`phases.py` gains the s1/s2 letters, and `loads.py` and `generators.py` the s1/s2 columns.

### What DistOPF reads (develop @ 56d0707)

- **Buses.** A secondary bus is one whose `phases` holds `s1` and/or `s2`. Its `v_ln_base` is one leg (120 V for a
  120/240 V service), and its `primary_phase` is the letter of the primary phase feeding it. FBS raises (KeyError)
  without that letter.
- **center_tap_xfmr rows.** FBS finds the row by topology: a secondary bus whose parent has a/b/c. It never reads
  `type`. The model is the T-equivalent `v_s1 = V_p − z_p(I1 − I2) − z_1·I1`, `v_s2 = V_p − z_p(I1 − I2) + z_2·I2`.
  - `V_p` is the parent's primary-phase pu voltage. There is no ratio: the bases carry it, so the secondary leg base
    over the primary LN base must equal the rated ratio (the D3 rule).
  - The row writes `r/x_s1s1 = z_p + z_1`, `r/x_s1s2 = −z_p` and `r/x_s2s2 = z_p + z_2`, in pu on the secondary bus's
    `z_base` (the leg² / s_base).
  - `g_sh`/`b_sh` sit on the primary phase's column at the from-bus, with b positive when inductive (`b_sh = −b`, as
    D3). `primary_phase` on the row is what the OPF models read.
- **triplex_line rows.** The 2×2 s1/s2 matrix with the neutral folded out, in pu on the leg base: `r/x_s1s1`,
  `r/x_s1s2` (the physical mutual), `r/x_s2s2`. FBS applies no shunt on secondary phases, so a triplex line's `b` is
  not solved.
- **Loads.** `pl/ql_s1` and `pl/ql_s2` are leg to neutral, and `pl/ql_s1s2` is across the two legs (240 V). CVR uses
  `|v_s1|²`, `|v_s2|²`, and their mean for s1s2.
- **Generators.** `p/q_s1`, `p/q_s2`, `s_s1_max`, `s_s2_max`, and `q_s*_max/min`, with `phases` `s1s2` (or one leg).
  There is no s1s2 generator column.
- **Not supported on a secondary:** capacitors (FBS reads `q_a..q_c` only) and batteries (bat_data has no s1/s2
  columns in our schema). Upstream's converter refuses a centre tap with a phase-to-phase primary, a delta winding,
  non-unity taps or unequal halves.

### Equipment coverage in D9

| CIM | D9 |
|---|---|
| a 1-phase PowerTransformer whose ends are a phase-to-neutral primary and one `s1s2N` end (connectionKind I), read through `get_transformer_model` (which already reads centre taps: windings 1, s1→N, N→s2) | a `center_tap_xfmr` row: `z_p`, `z_1` and `z_2` are the star of the model's mesh (G22) plus each winding's r, put on the leg base by `impedance_on_bus_base` (G6); `primary_phase` is the primary's letter |
| the same with a phase-to-phase primary (`transformer/center_tap`'s `n1.1.2`), a tap changer, unequal halves, or a primary that isn't a/b/c to N | D9-4 |
| an ACLineSegment on s1, s2 (and N) | a `triplex_line` row from `get_line_phase_impedance` on s1/s2 with N Kron-reduced (G21), in pu with `base_power = 4 · s_base` (the leg base, (V_LL / 2)² / s_base, as D2's `3 · s_base` is the LN base); its `b`: D9-3 |
| a secondary node | `phases` = the s1/s2 legs of its terminals; `v_ln_base` = the leg (G4); `primary_phase` = its centre tap's, carried down the sorted tree (no G5, below) |
| an EnergyConsumer on s1 or s2 to N, or wye on s1s2 (two legs to N, the DSS importer's 2-phase rule) | `pl/ql_s1`, `pl/ql_s2`: `get_phase_loads` per phase, as D4 |
| an EnergyConsumer delta on s1s2 (240 V across the legs) | `pl/ql_s1s2` (no delta-to-wye rotation, D4-1: DistOPF has the column) |
| a PowerElectronicsConnection or SynchronousMachine on s1, s2, or wye s1s2 | `p/q_s1`, `p/q_s2` per leg and `s_s*_max` per leg, as D5; `primary_phase` on the row |
| the same delta on s1s2 (a 240 V inverter) | D9-2 |
| a schedule on any of these | as D7: a load's group column; a gen row's multiplier over its legs |
| a LinearShuntCompensator, battery, Switch or other equipment on s1/s2; a 2-winding or 3-phase transformer to s1s2 | D9-4 |

### Core asks

| # | ask | why |
|---|---|---|
| G4 | `get_base_voltage(obj, unit, form='leg')`: a split-phase node or equipment's leg, LL / 2 (it raises for 'LN' today: "read form='LL'") | the secondary `v_ln_base`. GLM computes it locally (`glm_voltage`), so DistOPF would be the second user |
| G21 | `get_line_phase_impedance` accepts s1/s2 conductors (N folded out as now, s1/s2 kept in conductor order), unit and `base_power` as today | the triplex matrix. Core can only read the per-length matrix with s1/s2 today (`get_line_phase_impedance_matrix`) |
| G22 | `cimhub_core.derived` mesh→star of three windings: `x_i = ½(x_ij + x_ik − x_jk)` (the deferred half of G6) | the T-equivalent `z_p`, `z_1`, `z_2` from the model's mesh |

**G5 is not needed.** The primary phase of a secondary bus comes from the sorted tree the exporter already has: a
centre tap's to-bus takes the tap's letter, and every later bus takes its from-bus's. That is one pass over the
branch rows, not a graph walk. A secondary bus reached any other way raises.

### Tests (planned)

Atoms are DSS decks through `regenerate.py`, using IEEE13_CDPSM's `CT5` centre-tap code (25 kVA, 2.4/0.12/0.12 kV,
%Rs 0.6/1.2/1.2, XHL 2.04, XHT 2.04, XLT 1.36) and a public triplex code (EPRI K1's `triplexlinecodes.dss`):

- `split/service`: a 3-phase source and primary, with two centre taps, on phases a and b. On a's secondary: a leg load
  on s1, one on s2, a 240 V delta load across s1s2, and a triplex line to a house with a 2-phase wye load. Hand values
  for the T-equivalent, the leg base (120 V, so z_base 0.0144 Ω) and `primary_phase` a and b.
- `split/pv`: a 240 V PVSystem (2-phase s1s2, wye, as IEEE13_CDPSM's) and a 120 V one on s2.
- Golden CSVs; `create_case` loads each with warnings as errors.
- FBS against OpenDSS's own solve, within 1e-5 where every load is constant power. This is the first check of the
  centre-tap T-model against a solver.
- Upstream parity: upstream's converter on the same decks, compared cell by cell with `parity.py` (D8). The
  differences are listed after the build.
- Raises, one atom each: a phase-to-phase primary (`transformer/center_tap`'s pattern), a capacitor on a secondary, a
  battery on a secondary, and a switch on a secondary. D9-3's WARNING is tested on a triplex code with capacitance.

### Decisions for D9 (approved 2026-12-11)

| # | question | proposal |
|---|---|---|
| D9-1 | G4, G21, G22 are core changes, and spoke sessions don't edit core | **Build them in `cimhub_core` on this branch by your leave, as G9–G11, with their own core tests, and tell the core owner afterwards.** Or send them to the core owner and build D9 once they land |
| D9-2 | a 240 V DER (delta across s1–s2) | **Split evenly onto `p/q_s1` and `p/q_s2` (half each, with `s_s*_max` half the rating), as upstream's converter does**: DistOPF has no s1s2 generator column, and the split is exact at balanced legs. Or raise |
| D9-3 | a triplex line's charging `b` | **Not written, named in one WARNING**: FBS applies no shunt on secondary phases, and upstream writes none. Or raise |
| D9-4 | what DistOPF can't hold on a secondary (capacitor, battery, switch or fuse, a phase-to-phase or tapped centre tap, a 2-winding or 3-phase transformer to s1s2) | **Raise, naming the equipment and the reason**, as every earlier slice. Or skip it with a WARNING |

### As built (D9)

- **Code.** `split_phase.py` as planned. `branches.py` hands any branch on s1/s2 to it, `set_primary_phases` carries
  each centre tap's letter down the sorted rows (no G5), and `buses.bus_phases` puts a centre tap's row on its
  primary phase at the from-bus. In `phases.py`, `phase_tokens` covers loads and generators, and `phase_letters` keeps
  raising on s1/s2 for everything D9-4 refuses. Capacitors and batteries check before their getters.
  `transformers.core_values` is shared with D3.
- **Core, on this branch (D9-1).**
  - G4: `get_base_voltage(..., form='leg')`. Equipment off s1/s2 raises; a node's is LL / 2.
  - G21: `get_line_phase_impedance` reads a split-phase line's PerLengthPhaseImpedance, with N folded out. Sequence
    and lumped values on s1/s2 raise, and the sequence getter still refuses s1/s2.
  - G22: `cimhub_core.derived.mesh.mesh_to_star`.
  - Each has core tests (core 570 → 577).
- **Atoms.** `split/service` and `split/pv`, plus four raises: `errors/split_primary_ll`, `split_capacitor`,
  `split_battery` and `split_switch`. A centre tap with a tap changer and one with unequal halves raise in code but
  have no atom: the DSS importer maps neither.
- **Measured.** The centre-tap row is 0.72 + j0.816 with mutual −0.24 − j0.544, the same as upstream's
  `minimal_triplex_corrected` for the same CT5 impedances.
- **FBS against OpenDSS.** `split/service` is within 1.0e-6 pu, tested within 1e-5; this is the first check of
  DistOPF's centre-tap T-model against a solver. Two causes of a gap showed up, and the atoms are built to keep them
  out of the sharp check:
  - **Off-nominal ratio.** CT5's primary is rated 2.4 kV on a 2.4018 kV bus base, a 7.4e-4 off-nominal ratio that
    D3's tolerance accepts and DistOPF can't hold, so FBS reads the secondary 6e-4 low in volts. The atoms rate the
    primary at 4.16/√3 kV, and their `voltagebases` put each secondary node on 120 V.
  - **The core.** OpenDSS's magnetizing current flows through the primary's leakage impedance, while DistOPF's
    `g_sh`/`b_sh` sit at the from-bus (D3). With the core removed, the impedance OpenDSS applies is exactly the row's.
    So `split/service` has no core, and `split/pv` keeps CT5's: 1.9e-4 off, tested within 3e-4.
- **Upstream parity.** Upstream's converter on the same decks, compared cell by cell (`parity.py`, which now keys
  gen, bat and cap rows by their bus):
  - `split/service`: the house's 2-phase wye load. Upstream writes any load on hot nodes 1 and 2 as `s1s2`; the DSS
    importer and OpenDSS take a 2-phase wye load as two legs to neutral, which FBS on ours matches within 1e-6. This
    is recorded in the plan's §6.
  - `split/pv`: the gen row's name; upstream names it after a device.
  - Everything else matches, the centre tap's core and the 240 V PV's halves among it.
