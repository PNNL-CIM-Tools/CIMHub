# The exporter

The exporter reads a cim18v17 network and returns a `GraphModel` of DistOPF records, which `DistopfWriter` writes. It
does no file I/O. The code is
[`exporter/cim_to_distopf.py`](https://github.com/PNNL-CIM-Tools/CIMHub/blob/develop/cimhub_distopf/src/cimhub_distopf/exporter/cim_to_distopf.py)
and one module per table or family beside it. The design record is the [export mapping](../EXPORT_MAPPING.md).

## The entry points

```python
import cimtables

from cimhub_core.cimtbl_testing import cim_scope
from cimhub_distopf.exporter.cim_to_distopf import DistopfExporter, cim_to_distopf
from cimhub_distopf.schema import distopf_schema as schema

with cim_scope():
    network = cimtables.load_model("cimhub_distopf/tests/atoms/transformer/xfm1/xfm1.cimtbl")
    model = DistopfExporter().to_model(network, name_source="name")      # records, nothing written
    print(next(row for row in model.list_by_class(schema.BranchRecord) if str(row.branch_type) == "transformer"))
    cim_to_distopf(network, "/tmp/xfm1_case", name_source="name")       # to_model, then DistopfWriter.write
```

| Call | Does |
|---|---|
| `DistopfExporter(time_points=None)` | `time_points` is the dict of TimePoint tables of the network's schedules (`read_time_points`, or the dict an importer filled). With it, load groups and scheduled generators get `schedules.csv` columns. |
| `.to_model(network, *, s_base=1e6, v_min=0.95, v_max=1.05, switch_state="actual", name_source=None)` | Returns the `GraphModel`. |
| `cim_to_distopf(network, destination, *, time_points=None, **options)` | `DistopfExporter(time_points).to_model(network, **options)`, then `DistopfWriter().write(model, destination)`. |

The options are described in the user guide's [Export](../guide/export.md#options).

## to_model

`export_context` checks the network and builds an `ExportContext`:

1. `check_coverage(network)` raises `<Class> [<mRIDs>]: not mapped` for any `ConductingEquipment` class not in
   `MAPPED`. So a case is never written with part of the feeder missing.
2. Exactly one in-service `EnergySource`, else it raises.
3. `Topology(get_feeder_network(network, which=switch_state))`: an isolated node raises. `sort()` gives the rows
   (each branch's upstream and downstream buses, its role and whether it is energized).
4. `bus_ids` numbers the buses 1..N from the source in tree order and raises on a loop, an island, or an open switch
   off the tree. `branch_groups` gathers the closed rows between one pair of buses into one group, tree row first.
5. The in-service devices by class: `consumers`, `generators` and `batteries` (split by `der_table`), `capacitors`. The
   time points by schedule, and each scheduled generator's `DeviceSchedule`.

`ExportContext` is a `NamedTuple`, built once and read by every module. It is never mutated.

Then `to_model` builds the tables in dependency order:

| Step | Call | Why here |
|---|---|---|
| 1 | `branches.export(context)` | every branch row; the split-phase ones go to `split_phase` |
| 2 | `split_phase.set_primary_phases(branch_records)` | each secondary bus's letter, carried down the sorted rows; writes it on the triplex rows |
| 3 | `buses.bus_phases(context, branch_records)` | each bus's phases, from its closed branches; loads and DER are checked against them |
| 4 | `generators.export(context, phases, primary_phases)` | `gen_data` rows and their multiplier curves |
| 5 | `capacitors.export(context, phases)` | `cap_data` rows |
| 6 | `buses.export(context, phases, primary_phases, generator ids, capacitor ids)` | `bus_data` rows, with the loads and `has_gen`, `has_cap` |
| 7 | `regulators.export(context, branch_records)`, `batteries.export(context, phases)` | `reg_data` and `bat_data` |
| 8 | `schedules.export(context, curves)` | the load groups' and generator rows' columns, timing checked once over all of them |

Every module is a set of plain functions: `export(...)` returns records, and a `<thing>_record` or `<thing>_values`
function builds one. A module that needs a value another computes takes it as an argument (the bus phases, the
primary phases), so the order above is the whole data flow.

## Reading CIM: only through the core getters

An exporter module never walks CIM attributes to find a value in a unit or a base. Each quantity comes from a
`cimhub_core.getters` function, in the unit the call names:

| Value | Getter |
|---|---|
| a line's impedance | `get_line_phase_impedance(line, "pu", base_power=3 * s_base)` |
| a transformer's windings, mesh and core | `get_transformer_model(unit, "pu", base_power=n * s_base)` |
| a tap changer | `get_tap_steps`, `get_tap_ratio(tap, which=...)` |
| a load | `get_phase_loads(consumer, "W", "VAr")`, `get_load_response`, `get_load_schedule` |
| a DER | `get_der_output(eq, "W", "VAr", sign="generation")`, `get_inverter_rating`, `get_machine_rating`, `get_battery_unit` |
| a capacitor | `get_shunt_reactive_power(shunt, "VAr", sections=switch_state, voltage="base")` |
| a bus's base | `get_base_voltage(node, "V", form="LN" or "leg")` |

Impedances come out in pu of the system base, so the spoke does no unit math on them. Formulas that are not a CIM
read are core's `derived` functions: `delta_to_wye`, `cvr_factors`, `mesh_to_star`, `balanced_matrix`,
`impedance_on_bus_base` and `admittance_on_bus_base`. The one unit step the spoke makes is `per_unit.power_pu` and
`energy_pu`: W, VAr, VA and Wh over `s_base`. `get_qty` has no power base, because CIM defines pu only for impedance.
The getters are on the core site's [getters guide](https://pnnl-cim-tools.github.io/CIMHub/core/guide/getters/) and
[reference](https://pnnl-cim-tools.github.io/CIMHub/core/reference/).

## Blank or 0

A getter returns `None` for a value CIM leaves unset, and the module passes the `None` on. The record's schema decides
what that becomes. A column DistOPF reads with no blank check has an `ifabsent` default of 0 or `false`. Every other
column is left blank, which DistOPF reads as "not given". Where DistOPF needs a value CIM doesn't give (a battery's
`ratedE`), the module raises. A limit summed over a bus's devices is blank when any device has none (`sum_or_none`):
one unlimited device leaves the row unlimited.

## One module end to end: capacitors

[`capacitors.py`](https://github.com/PNNL-CIM-Tools/CIMHub/blob/develop/cimhub_distopf/src/cimhub_distopf/exporter/capacitors.py)
writes `cap_data`.

1. `export(context, bus_phases)` walks `context.capacitors` (the in-service `LinearShuntCompensator`s, by mRID) and
   groups the results by bus id.
2. `capacitor(shunt, context, bus_phases)` raises on a secondary, then reads
   `get_shunt_reactive_power(shunt, "VAr", sections=context.switch_state, voltage="base")`. No section in service
   returns `None`, so no row. `devices.device_node` finds the bus and checks the phases. A negative Q, a 2-conductor
   delta, another connection and a base voltage other than the bus's raise.
3. `capacitor_record(bus_id, capacitors, context)` sums each phase over the bus's capacitors, divides by `s_base`
   (`power_pu`), and names the row for the bus.
4. `to_model` passes the row ids to `buses.export` for `has_cap`.

The tests are `tests/test_export_capacitor.py`: the goldens, the hand-worked values, each raise, FBS against
OpenDSS and the upstream parity test.

## Adding equipment

1. **Spec first.** Add a section to [EXPORT_MAPPING.md](../EXPORT_MAPPING.md): the CIM classes, every column's
   source, the decisions, and what raises. It is approved before the code.
2. **Getters.** Read through `cimhub_core.getters`. If a value has no getter, the capability belongs in core (I9): ask
   the core owner, and do not write a local stand-in.
3. **The module.** A table of its own gets `exporter/<table>.py` with `export(context, ...)` returning records. A new
   form of an existing table goes in that table's module, or in a helper it calls (`split_phase` for `branches`).
   Raise with `describe(obj)` in the message.
4. **Register it.** Add the class to `MAPPED` in `cim_to_distopf.py` (until then `check_coverage` refuses it), add
   the in-service objects to `ExportContext` if the module walks them, and call the module in `to_model` after what
   it reads.
5. **Tests.** An atom deck in `tests/atoms/<table>/`, regenerated to `.cimtbl`, with reviewed CSV goldens. Add
   hand-worked values, one test per raise, the FBS check against OpenDSS, and the upstream parity test where
   upstream's converter writes the table. See [Testing](testing.md).
