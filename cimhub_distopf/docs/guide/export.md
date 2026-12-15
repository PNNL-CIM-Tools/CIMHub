# Export: CIM to DistOPF

```python
from cimhub_distopf.distopf_writer import DistopfWriter
from cimhub_distopf.exporter.cim_to_distopf import DistopfExporter, cim_to_distopf

cim_to_distopf(network, "out/ieee13", name_source="name")              # export and write in one call

model = DistopfExporter().to_model(network, name_source="name")         # records only, no files
DistopfWriter().write(model, "out/ieee13")
```

`network` is any cim18v17 network: the result of a CIMHub importer (`dss_to_cim`, `glm_to_cim`), a `.cimtbl` file
loaded with `cimtables.load_model`, or CIM XML read with cim-graph. The exporter reads it through the
[getters in `cimhub_core`](https://pnnl-cim-tools.github.io/CIMHub/core/guide/getters/) and returns a `GraphModel` of
the schema's records: `BusRecord`, `BranchRecord`, `RegulatorRecord`, `GeneratorRecord`, `BatteryRecord`,
`CapacitorRecord` and `ScheduleColumn`. Only `DistopfWriter` touches the filesystem. The package's `__init__` exports
nothing, so import from the modules.

## Options

`DistopfExporter(time_points=None).to_model(network, *, s_base=1e6, v_min=0.95, v_max=1.05,
switch_state="actual", name_source=None)`. `cim_to_distopf(network, destination, *, time_points=None, **options)` passes
`options` to `to_model`.

| Argument | Meaning |
|---|---|
| `s_base` | The power base, in VA **per phase** (DistOPF's convention). Default 1 MVA. Every power is in pu of it, and every impedance in pu of `v_ln_base² / s_base`. |
| `v_min`, `v_max` | The voltage limits in pu written on every bus. Default 0.95 and 1.05. CIM has no per-bus limit. |
| `switch_state` | `'actual'` (default) reads `Switch.open`, each tap changer's `step` and each capacitor's `sections`. `'normal'` reads `normalOpen`, `normalStep` and `normalSections`, for an as-built model. One option picks all three, so the case is one snapshot. It also decides what is in service. A value the chosen state needs that is unset raises. |
| `name_source` | What a `name` column comes from: `'name'`, `'mrid'` or `'uri'`. Without it, `$CIMHUB_NAME_SOURCE`, else `'mrid'`. Any other value raises. |
| `time_points` | The TimePoint tables of the network's schedules. With them, `schedules.csv` is written. See [Schedules](schedules.md). |

## Bus numbering

DistOPF keys every table by bus id, and its solvers expect a radial tree numbered from the swing bus. The exporter
numbers the buses 1..N depth first from the one `EnergySource`, using `cimtopology.core.Topology.sort()` on core's
`get_feeder_network`. So bus 1 is the swing bus, and every closed branch has `fb < tb`. The numbering is the same
every time for one model. It is not the same as upstream's OpenDSS converter's, which sorts neighbours by name, so
compare two cases by bus name, not by id.

An open switch is written with `status=OPEN` between the two buses the closed tree already numbered, and DistOPF
drops it on read. Closed branches between one pair of buses on phases that don't overlap (a bank of 1-phase
regulators) are one row, with their names joined by `+` (`Reg1+Reg2+Reg3`).

## Names

Each `name` is the CIM object's `name`, `mRID` or `uri()`, as `name_source` says. Names are not sanitized. The writer
quotes a cell that holds a comma or a quote, as CSV does. A bus row is named for its `ConnectivityNode`. A device
table (`gen_data`, `bat_data`, `cap_data`) has one row per bus and is named for its bus. A branch row is named for
its equipment.

| `name_source` | Use it when |
|---|---|
| `'mrid'` (default) | the model's names may repeat |
| `'name'` | you want the names a person gave the objects (the guide's examples use it) |
| `'uri'` | names must be stable across tools: `mRID` is a free-form string in cim18v17, `uri()` is not |

## What is written

| File | Rows | Written when |
|---|---|---|
| `bus_data.csv` | one per bus, with its loads summed per phase | always |
| `branch_data.csv` | one per line, switch, reactor, transformer, bank, centre tap or triplex line | always |
| `reg_data.csv` | one per transformer row with a tap changer that moves | the case has one |
| `gen_data.csv` | one per bus with PV inverters or synchronous machines, summed per phase | the case has one |
| `bat_data.csv` | one per bus with battery inverters, summed | the case has one |
| `cap_data.csv` | one per bus with capacitors in service, summed per phase | the case has one |
| `schedules.csv` | one per step, one column per curve | `time_points` was passed and a schedule has points |

DistOPF reads a missing file as an empty table. Bus and device tables are sorted by `id`, branch and regulator
tables by `tb`, the order DistOPF sorts them into. Columns follow upstream's OpenDSS-to-CSV converter, so a case
written here reads like one written there.

**Blank is not 0.** A value the model doesn't hold is written blank. DistOPF reads a blank as "not given": no
reactive limit, no apparent-power limit, the solver's own default. A 0 there would clamp the model. Some columns
are read with no blank check, so a blank there would give NaN in the solve. These are impedances, loads, CVR,
generator `p`/`q`, capacitor `q` and the `has_*` flags, and they are written as 0 or `False` when absent. The
schema's `ifabsent` lists them.

**Per unit.** Powers are divided by `s_base`. Impedances come from the getters already in pu of the system base
(`get_qty(..., 'pu', base='system')`), so the spoke does no unit math on them. A branch's `z_base` is `v_ln_base² /
s_base` on its to-bus, which is the three-phase base `v_ll² / (3 · s_base)`. A split-phase row is on its leg's
base instead (see [split phase](../reference/split-phase.md)).

## What raises

Every rule raises `ValueError`, naming the CIM object (its class and mRID) and the reason. The most common:

| Cause | Message ends |
|---|---|
| Conducting equipment of a class the exporter doesn't map | `<Class> [<mRIDs>]: not mapped` |
| Not exactly one in-service `EnergySource` | `a DistOPF case has one swing bus; the network has <n> in-service EnergySources ...` |
| A closed loop | `closes a loop; DistOPF's network is radial` |
| An island no source reaches | `is in an island no source reaches (rooted at ...)` |
| Two closed branches on one pair of buses sharing a phase | `is parallel to ...; DistOPF takes one branch per bus pair, unless their phases don't overlap` |
| A line or switch across two base voltages | `joins buses on different base voltages ...; only a PowerTransformer changes the voltage` |
| A transformer whose rated ratio is not its buses' base-voltage ratio | `rated ratio ... is not the base-voltage ratio ...; DistOPF has no off-nominal ratio` |
| A transformer with 3 windings (other than a centre tap) | `has 3 windings; a DistOPF branch has two ends` |
| A line with shunt conductance | `has shunt conductance g; DistOPF has no line conductance` |
| A load or DER on a phase its bus doesn't carry | `on phase <x>, which its bus (phases '<abc>') doesn't have` |
| A generator absorbing active power | `absorbs active power ...; DistOPF's generators can't` |
| A capacitor with negative Q (a shunt reactor) | `Q ... VAr is negative (a shunt reactor); DistOPF's cap_data q is >= 0` |
| Equipment DistOPF can't hold on a secondary | for example `a capacitor on a split-phase secondary; FBS reads cap_data's q_a..q_c only (D9-4)` |
| A tap position or switch state `switch_state` reads that is unset | `normalStep is unset, the tap position switch_state='normal' reads` |

Each [conversion reference](../reference/index.md) page lists the full set of rules for its equipment.

## What the case cannot hold

DistOPF's model is simpler than CIM's, and some of a feeder's detail has no column. The exporter writes the closest
form DistOPF takes and says so here, rather than refuse the feeder:

- **Transformer connections.** A delta or wye winding, its 30° shift and its grounding are not written. DistOPF's
  transformer is a per-phase series impedance, which is right for magnitudes in balanced flow.
- **Delta loads and DER.** Each delta branch becomes two wye injections at balanced voltages (±30°), as upstream's
  converter does. On IEEE13 this is most of the gap between FBS and OpenDSS (see
  [Checking a case](checking.md)).
- **Controls.** A `TapChangerControl` or a capacitor's `RegulatingControl` has no column: DistOPF's OPF picks taps
  and capacitor states itself, and FBS holds them where the case puts them.
- **Load voltage limits.** OpenDSS turns a load into constant impedance below its `Vminpu`. DistOPF has no such
  switch, and the CIM model doesn't hold the limit either.
- **Coordinates.** `latitude` and `longitude` are blank: a CIM node has no location of its own.
- **Switch impedance.** CIM gives a switch none, so it is written as a 1 mΩ resistance on each phase, the same rule
  the OpenDSS exporter uses.
