# Conversion reference

What each CIM class becomes in a DistOPF case. The pages are lookup tables, one section per group of CIM classes,
with the column each value lands in and the formula behind it. For the steps of an export see the
[user guide](../guide/index.md); for the code behind it, the [developer docs](../developer/index.md); for the complete
design record, with each decision and the reason for it, the [export mapping](../EXPORT_MAPPING.md).

The core site documents what the exporter is built on: the
[getters](https://pnnl-cim-tools.github.io/CIMHub/core/guide/getters/), the
[units and bases](https://pnnl-cim-tools.github.io/CIMHub/core/guide/units/) and its
[reference](https://pnnl-cim-tools.github.io/CIMHub/core/reference/). All CIM names here are cim18v17. DistOPF's
behaviour described here is that of `develop` at commit `56d0707`.

## Which classes convert

| CIM class | DistOPF | Page |
|---|---|---|
| `EnergySource`, `ConnectivityNode`, `BaseVoltage` | `bus_data`: the swing bus, every bus's base and phases | [buses](buses.md) |
| `ACLineSegment` | `branch_data`, `type=line` | [lines](lines.md) |
| `Switch` and its subclasses | `branch_data`, `type=switch` | [lines](lines.md) |
| `SeriesCompensator` | `branch_data`, `type=reactor` | [lines](lines.md) |
| `PowerTransformer`, `AutoTransformer`, `VoltageRegulator` | `branch_data`, `type=transformer` | [transformers](transformers.md) |
| `RatioTapChanger` | `reg_data` | [transformers](transformers.md) |
| `EnergyConsumer`, `LoadResponseCharacteristic`, `ConformLoadGroup` | `bus_data` load columns, `cvr_*`, `load_shape` | [loads](loads.md) |
| `LinearShuntCompensator` | `cap_data` | [loads](loads.md) |
| `PowerElectronicsConnection` (PV), `SynchronousMachine` | `gen_data` | [DER](der.md) |
| `PowerElectronicsConnection` (battery) | `bat_data` | [DER](der.md) |
| a centre-tap `PowerTransformer`, an `ACLineSegment` on `s1`/`s2`, and the loads and DER on them | `center_tap_xfmr` and `triplex_line` rows, the `s1`/`s2` columns | [split phase](split-phase.md) |

Conducting equipment of any other class raises (`<Class> [...]: not mapped`), so nothing is dropped silently. The
full list, and the forms that raise inside a class that converts, are on [What converts](../guide/coverage.md).

## How to read a section

Each section names the CIM classes it covers, then gives a table of the DistOPF columns it fills, its fail-fast
rules, what differs from upstream's own OpenDSS converter, and a short excerpt from a reviewed golden CSV in
`cimhub_distopf/tests/atoms/`. A column row has two columns:

| Column | Says |
|---|---|
| column | the DistOPF CSV column, as the file heads it (`type` for the schema's `branch_type`) |
| from | the getter it reads, the formula, or the rule that fills it when CIM holds no value |

Columns a section doesn't mention keep their schema default: 0 or `False` for the columns DistOPF reads with no blank
check, blank for the rest.

### Per unit and signs

`s_base` is VA per phase (default 1 MVA). A power is its getter value in W, VAr or VA divided by `s_base`. That
division is the exporter's one unit step (`per_unit.power_pu`), because CIM defines pu only for impedance. An energy
is Wh over `s_base · 1 h`. An impedance comes from its getter in pu of the system base `3 · s_base`, which is
`v_ln_base² / s_base` on a 3-phase system: DistOPF's `z_base`.

Generators and batteries are written in the generation sign: positive `p` is power into the network, and a
battery's positive `p` is discharge. CIM's terminal `p` is positive into the equipment, so the getters take
`sign="generation"`, and the spoke never negates on its own.

### Fail fast

"Raises" means the export stops with a `ValueError` that names the object (its class and mRID, from core's
`describe`) and the rule. Nothing is guessed, and no case is written. A value CIM leaves unset is written blank where
DistOPF accepts a blank, and raises where DistOPF needs a value (a battery's `ratedE`).

### Upstream's converter

DistOPF's own `DSSToCSVConverter` writes the same tables from an OpenDSS deck. The tests run it on the whole IEEE13
feeder and on the load, DER, capacitor and split-phase decks, and compare the two cases cell by cell. Each section
lists where they differ and why. The differences are the CIM model
(no load kV, no switch impedance), DistOPF's documented upstream issues, or names.

## Pages

| Page | Covers |
|---|---|
| [Buses and the swing bus](buses.md) | bus numbering, `bus_data`'s base and phase columns, the source, topology rules |
| [Lines, switches and reactors](lines.md) | `ACLineSegment`, `Switch`, `SeriesCompensator` |
| [Transformers and regulators](transformers.md) | 2-winding units, banks, the core, `VoltageRegulator`, `reg_data` |
| [Loads and capacitors](loads.md) | wye and delta loads, CVR, `load_shape`, `cap_data` |
| [Generators and batteries](der.md) | `gen_data` from PV and machines, `bat_data` from batteries |
| [Split-phase secondaries](split-phase.md) | centre taps, triplex lines, secondary buses, `s1`/`s2` loads and DER |
