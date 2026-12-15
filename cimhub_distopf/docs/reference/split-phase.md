# Split-phase secondaries

The 120/240 V service a centre-tap transformer feeds: the transformer, the triplex lines after it, the secondary
buses, and the loads and DER on `s1`, `s2` and across them. CIM marks the two hot legs with the `SinglePhaseKind`s
`s1` and `s2`. How to read the tables is on the [reference landing page](index.md). The code is
`exporter/split_phase.py`.

| CIM | DistOPF | Read through |
|---|---|---|
| a 1-phase `PowerTransformer` with a phase-to-neutral primary and a centre-tapped secondary (`s1` to N, N to `s2`) | `branch_data`, `type=center_tap_xfmr` | `get_transformer_model`, core `mesh_to_star` |
| an `ACLineSegment` on `s1`, `s2` (and N) | `branch_data`, `type=triplex_line` | `get_line_phase_impedance` |
| a `ConnectivityNode` on the secondary | a `bus_data` row on its leg's base, with `primary_phase` | `get_base_voltage(..., form="leg")` |
| an `EnergyConsumer` on the secondary | `pl/ql_s1`, `pl/ql_s2`, `pl/ql_s1s2` | `get_phase_loads` |
| a PV inverter or `SynchronousMachine` on the secondary | `p/q_s1`, `p/q_s2`, `s_s1_max`, `s_s2_max` | `get_der_output` |

## What DistOPF reads on a secondary

FBS finds a centre tap by topology: a secondary bus whose parent bus has a, b or c. It never reads `type`. The model
is the T-equivalent

```
v_s1 = V_p − z_p (I1 − I2) − z_1 I1
v_s2 = V_p − z_p (I1 − I2) + z_2 I2
```

where `V_p` is the parent's pu voltage on the primary phase. There is no ratio: the bases carry it, so the secondary
leg's base over the primary's LN base must equal the rated ratio, as for any [transformer](transformers.md#the-ratio-is-in-the-bases).
Each secondary bus names its `primary_phase`, and FBS raises (KeyError) without it.

## The leg base

A secondary row and bus are in pu of one leg, the 120 V of a 120/240 V service. The leg's impedance base is
`(V_LL / 2)² / s_base`, which is `z_base` of the 240 V `BaseVoltage` on `4 · s_base` (`LEG_BASE_POWER = 4`, as
`3 · s_base` gives the LN base of a 3-phase system). At 1 MVA per phase that is 120² / 1e6 = 0.0144 Ω. A bus's leg
voltage is core's `get_base_voltage(node, "V", form="leg")`, half its line-to-line base.

## Centre taps (`type=center_tap_xfmr`)

`get_transformer_model(unit, "pu", base_power=s_base)` reads the three windings: the primary, s1 to N, and N to s2.
Core's `mesh_to_star` turns the three mesh impedances into the star: `z_i = ½ (z_ij + z_ik − z_jk)`. Each winding's
own r is added to its arm. Every value is on the secondary's rated voltage, since a pu is the same on either side at
the rated ratio, and is then moved to the leg base by `impedance_on_bus_base`.

| column | from |
|---|---|
| `r_s1s1`, `x_s1s1` | `z_p + z_1` |
| `r_s1s2`, `x_s1s2` | `−z_p` |
| `r_s2s2`, `x_s2s2` | `z_p + z_2` |
| `g_sh_<p>`, `b_sh_<p>` | the core on the primary phase's column at the from-bus, `b_sh = −b` (positive when inductive), as a [transformer's](transformers.md#transformer-rows) |
| `phases` | `s1s2` (the secondary's legs) |
| `primary_phase` | the primary's letter |
| `v_ln_base`, `z_base` | the leg (120 V) and the leg base (0.0144 Ω at 1 MVA) |

The from-bus's `phases` count the centre tap on its primary phase, and the to-bus's on its legs.

Worked example, IEEE13_CDPSM's `CT5` code (25 kVA, %Rs 0.6 / 1.2 / 1.2, XHL 2.04, XHT 2.04, XLT 1.36): the star is
1.36 % on the primary and 0.68 % on each half. One percent on 25 kVA at 120 V is 120² / 25e3 / 100 = 0.00576 Ω, so
`z_p + z_1` is (0.6 + 1.2) + j(1.36 + 0.68) percent, which is 0.72 + j0.816 pu on the leg base. Upstream's
`minimal_triplex_corrected` case has the same values for the same impedances.

**Fail fast.** A centre tap whose primary is phase to phase (`its primary is on ab; DistOPF's centre tap takes one phase
to neutral at its from-bus`); a primary not at the from-bus; a tap changer on any winding; halves of unequal voltage;
other than one unit with 3 windings (so a 2-winding or 3-phase transformer to `s1s2` raises); a rated ratio off the
base ratio; a centre tap parallel to another branch.

## Triplex lines (`type=triplex_line`)

`get_line_phase_impedance(line, "pu", base_power=4 * s_base)` reads the line's `PerLengthPhaseImpedance` on `s1`,
`s2` and N, with N folded out (Kron), and gives the 2 × 2 matrix in pu of the leg base.

| column | from |
|---|---|
| `r_s1s1`, `r_s1s2`, `r_s2s2` (and `x_`) | the matrix, `s1s2` being the physical mutual |
| `b_*` | not written. FBS applies no shunt on secondary phases, and upstream writes none. One WARNING names the lines whose charging is dropped |
| `primary_phase` | its from-bus's, carried down from the centre tap |
| `v_ln_base`, `z_base` | the leg and the leg base |

A triplex line needs a phase code. Sequence and lumped values mean nothing on `s1`/`s2`, so they raise in core. A
line with conductance `g`, or across two base voltages, raises as on the primary.

```
WARNING cimhub_distopf.exporter.split_phase: DistOPF: the charging (b) of 1 triplex lines is not exported; FBS
applies no shunt on a secondary: ["ACLineSegment 'ln_drop'"]
```

## Secondary buses

Each secondary bus takes its centre tap's `primary_phase`: the tap's to-bus takes the tap's letter, and every bus
after it takes its from-bus's. That is one pass over the sorted branch rows. A triplex line whose from-bus no centre
tap feeds raises (`its from-bus ... is on no centre tap's secondary`).

| column | from |
|---|---|
| `phases` | `s1`, `s2` or `s1s2`, from the legs of the branches at the bus |
| `v_ln_base` | `get_base_voltage(node, "V", form="leg")`: 120 V for a 240 V secondary |
| `primary_phase` | the centre tap's letter |

## Loads and DER on a secondary

| CIM device | Columns |
|---|---|
| a load on `s1` or `s2` to N, or wye on `s1s2` (two legs to N) | `pl/ql_s1`, `pl/ql_s2`, per phase as `get_phase_loads` gives it |
| a load delta on `s1s2` (240 V across the legs) | `pl/ql_s1s2`: DistOPF has the column, so there is no rotation |
| a PV or machine on `s1`, `s2`, or wye on `s1s2` | `p/q_s1`, `p/q_s2`, with `s_s*_max` and the q limits per leg |
| a PV or machine delta on `s1s2` (a 240 V inverter) | half on each leg: DistOPF has no `s1s2` generator column, and the split is exact at balanced legs |

A load's CVR uses `|v_s1|²`, `|v_s2|²`, and their mean for `s1s2`. A generator row on a secondary also names
`primary_phase`. Schedules work as on the primary.

**Not on a secondary.** A capacitor raises (FBS reads `cap_data`'s `q_a..q_c` only). So does a battery (`bat_data` has
no `s1`/`s2` columns), a switch or any other branch (`DistOPF has centre taps and triplex lines there only`), and a
device connection other than wye or s1–s2 delta.

Excerpt from `cimhub_distopf/tests/atoms/split/export/service/` (some columns). There are two CT5 centre taps on phases
a and b. Under `ta` there are leg loads of 2 and 1.5 kW, a 3 kW load across s1–s2, and a 100 ft triplex drop to a
house with a 4 kW 2-phase wye load:

```
fb,tb,type,name,phases,primary_phase,r_s1s1,r_s1s2,x_s1s1,x_s1s2,v_ln_base,z_base
2,3,center_tap_xfmr,ta,s1s2,a,0.72,-0.24,0.8159999999999998,-0.5439999999999999,120.0,0.0144
3,4,triplex_line,drop,s1s2,a,2.083333333333333,0.6944444444444444,1.3888888888888888,1.0416666666666665,120.0,0.0144
2,5,center_tap_xfmr,tb,s1s2,b,0.72,-0.24,0.8159999999999998,-0.5439999999999999,120.0,0.0144

id,name,phases,primary_phase,v_ln_base,pl_s1,pl_s2,pl_s1s2
3,sa,s1s2,a,120.0,0.002,0.0015,0.003
4,house,s1s2,a,120.0,0.002,0.002,0.0
5,sb,s1s2,b,120.0,0.002,0.0,0.0
```

FBS on this case matches OpenDSS within 1e-6 pu. This is the first check of DistOPF's centre-tap model against
another solver. With CT5's core added (`split/pv`) the gap is 1.9e-4, because OpenDSS's magnetizing current flows
through the primary's leakage impedance while DistOPF's sits at the from-bus.

**Upstream's converter.** On these decks everything matches except the house's load and one name. Upstream writes
any load on a secondary's hot nodes 1 and 2 as `s1s2`, 240 V across the legs. A 2-phase wye load there is two legs to neutral in OpenDSS (FBS on
the export matches OpenDSS within 1e-6). This is recorded as an upstream issue. Upstream also names a generator row
after a device.
