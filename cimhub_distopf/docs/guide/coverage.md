# What converts

Which CIM classes the exporter writes, and to which DistOPF table. The source of truth is the code: `MAPPED` in
`exporter/cim_to_distopf.py` lists the conducting equipment classes, and `check_coverage` raises on any other one. So
a case never comes out with part of the feeder missing. Column-level detail is in the
[conversion reference](../reference/index.md) and the [export mapping](../EXPORT_MAPPING.md).

## Classes that convert

| CIM class (cim18v17) | DistOPF | Reference |
|---|---|---|
| `EnergySource` (exactly one in service) | the swing bus: `bus_type=SWING`, `v_a..v_c` | [buses](../reference/buses.md) |
| `ConnectivityNode` | a `bus_data` row | [buses](../reference/buses.md) |
| `ACLineSegment` | `branch_data`, `type=line` | [lines](../reference/lines.md) |
| `Switch` and every subclass (`LoadBreakSwitch`, `Breaker`, `Fuse`, `Recloser`, ...) | `branch_data`, `type=switch` (open: `status=OPEN`) | [lines](../reference/lines.md) |
| `SeriesCompensator` | `branch_data`, `type=reactor` | [lines](../reference/lines.md) |
| `PowerTransformer`, 2 windings per unit | `branch_data`, `type=transformer` | [transformers](../reference/transformers.md) |
| `AutoTransformer`, `VoltageRegulator` | `branch_data`, `type=transformer` | [transformers](../reference/transformers.md) |
| `RatioTapChanger` that moves (`lowStep < highStep`) | a `reg_data` row | [transformers](../reference/transformers.md) |
| `EnergyConsumer`, `ConformLoad`, `NonConformLoad` | `bus_data` `pl_*`, `ql_*`, `cvr_p`, `cvr_q` | [loads](../reference/loads.md) |
| `LoadResponseCharacteristic` | `cvr_p`, `cvr_q` | [loads](../reference/loads.md) |
| `LinearShuntCompensator` | `cap_data` | [loads](../reference/loads.md) |
| `PowerElectronicsConnection` with a `PhotoVoltaicUnit` | `gen_data` | [DER](../reference/der.md) |
| `SynchronousMachine` | `gen_data` | [DER](../reference/der.md) |
| `PowerElectronicsConnection` with a `BatteryUnit` | `bat_data` | [DER](../reference/der.md) |
| 1-phase `PowerTransformer` with a centre-tapped secondary | `branch_data`, `type=center_tap_xfmr` | [split phase](../reference/split-phase.md) |
| `ACLineSegment` on `s1`, `s2` | `branch_data`, `type=triplex_line` | [split phase](../reference/split-phase.md) |
| `ConformLoadGroup` with a schedule; a device's `EnergyConnectionSchedule` | `schedules.csv`, `load_shape`, `gen_shape` | [Schedules](schedules.md) |

## Classes that raise

Conducting equipment of any other class raises `<Class> [<mRIDs>]: not mapped`. Examples are
`NonlinearShuntCompensator`, `AsynchronousMachine`, `EquivalentBranch`, `ExternalNetworkInjection` and
`StaticVarCompensator`. A `PowerElectronicsConnection` with a wind unit, with no unit or with several units raises
too (`its unit is a ...; DistOPF has PV, machine and battery tables only`). An out-of-service object
(`get_in_service` false under `switch_state`) is left out, not refused.

Within a class that converts, some forms raise because DistOPF has no place for them:

| Equipment | Form that raises |
|---|---|
| network | a loop, an island, an isolated node, not exactly one source, parallel branches that share a phase |
| lines and switches | across two base voltages; a line with conductance `g`; a switch that joins different phases |
| transformers | 3 windings (other than a centre tap); a coil between two phases; a unit that joins different phases; an off-nominal ratio; a `PhaseTapChanger`; a capacitive core |
| tap changers | on the from-bus end; phases of one row with different ranges; a position that is not a whole step |
| loads and DER | a phase the bus doesn't carry; a delta on one conductor; a connection other than wye or delta; a generator absorbing P |
| capacitors | negative Q; a 2-conductor delta; a base voltage other than its bus's |
| batteries | `ratedE` or `storedE` unset; batteries on one bus with different efficiencies |
| on a split-phase secondary | a capacitor, battery, switch or other branch; a centre tap with a phase-to-phase primary, a tap changer or unequal halves |

## Not written

These CIM objects convert with their equipment but have no column, so their values are not in the case:

| CIM | Why |
|---|---|
| `TapChangerControl` | `reg_data` holds positions only: the OPF picks taps, FBS holds them |
| a capacitor's `RegulatingControl` | `cap_data` has no control settings: the OPF switches capacitors, FBS holds them on |
| winding connections, phase shift, `rground`, `xground` | DistOPF's transformer is a per-phase impedance |
| `Location` | `latitude` and `longitude` are blank (a node has no location of its own) |
| a triplex line's `b` | FBS applies no shunt on a secondary; one WARNING names the lines |
| a battery's schedule | `bat_data` has no shape; one WARNING names it |
| the source angle | DistOPF has no swing angle |
