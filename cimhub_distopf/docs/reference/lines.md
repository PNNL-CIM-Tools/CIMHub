# Lines, switches and reactors

`ACLineSegment`, `Switch` and `SeriesCompensator`: how each becomes a `branch_data` row. A line on `s1`/`s2` is a
`triplex_line` ([split phase](split-phase.md)). How to read the tables is on the [reference landing page](index.md).

| CIM | DistOPF `type` | Read through |
|---|---|---|
| `ACLineSegment` | `line` | `get_line_phase_impedance` |
| `Switch` and every subclass (`LoadBreakSwitch`, `Breaker`, `Disconnector`, `Fuse`, `Recloser`, `Jumper`, ...) | `switch` | `get_switch_sides` |
| `SeriesCompensator` | `reactor` | `get_series_compensator` |

The code is `exporter/branches.py`. The getters are on the core site's
[reference](https://pnnl-cim-tools.github.io/CIMHub/core/reference/).

## Columns every branch has

| column | from |
|---|---|
| `fb`, `tb`, `from_name`, `to_name` | the [bus order](buses.md#bus-numbering) |
| `type` | the table above |
| `name` | `export_name(equipment, name_source)`; a merged bank's names joined by `+` |
| `status` | `CLOSED`, or `OPEN` for an open switch |
| `phases` | the equipment's a/b/c conductors in `abc` order, the neutral left out |
| `s_base` | the `s_base` argument |
| `v_ln_base` | the to-bus's `get_base_voltage(node, "V", form="LN")` |
| `z_base` | `cimtables.impedance.z_base(equipment, 3 * s_base)`: the equipment's `BaseVoltage` on the 3-phase system power, which is `v_ln_base² / s_base` |
| `r_<ij>`, `x_<ij>` | per type, below; a pair the branch doesn't carry is 0 |
| `g_sh_*`, `b_sh_*` | blank: only a transformer has a core |
| `s_*_max` | blank: no rating is read yet |
| `primary_phase` | blank: only a split-phase row has one |

A line, switch or reactor must join buses on one base voltage, since only a transformer changes it (`joins buses on
different base voltages ...`). Two closed branches between one pair of buses raise (`is parallel to ...`), except
transformers on phases that don't overlap ([transformers](transformers.md#banks)).

## ACLineSegment (`type=line`)

`get_line_phase_impedance(line, "pu", base_power=3 * s_base)` gives the whole line's phase matrix, in pu of the
system base, over its length. Its source is the line's phase code, its sequence code expanded to a matrix, or its
lumped values expanded, in that order of what the line has. A neutral conductor is Kron-reduced into the phases.

| column | from |
|---|---|
| `r_aa`, `r_ab`, `r_ac`, `r_bb`, `r_bc`, `r_cc` (and `x_`) | the matrix's lower triangle, each entry on its two conductors' letters. A 2-phase line on C and B fills `bb`, `bc`, `cc` |
| `b_a`, `b_b`, `b_c` | each phase's total charging under balanced voltages: `B_ii − ½ Σ_{j≠i} B_ij` on the nodal matrix, as upstream's converter reduces it (FBS puts half at each end). No `b` in CIM: blank |

**Fail fast.** A line with nonzero conductance `g` (`DistOPF has no line conductance`); a line with geometry and no
impedance (core raises); a line across two base voltages.

## Switch (`type=switch`)

CIM gives a switch no impedance, and DistOPF needs one. The exporter writes a small invented resistance,
`SWITCH_RESISTANCE_OHM = 1e-3` ohm, on each phase: `r_ii = 1e-3 / z_base`, and `x` 0. The OpenDSS exporter uses the
same 1 mΩ. Upstream's CIM importer uses 1e-4 Ω on both r and x.

The state is `Switch.open` under `switch_state='actual'` and `normalOpen` under `'normal'`. A closed switch is a tree
branch. An open one is written `status=OPEN`, between the buses the closed tree numbered, and DistOPF drops it on
read. An open tie that would close a loop is still written, as `OPEN`.

**Fail fast.** A switch whose two sides are on different phases (`DistOPF has no cross-phase tie`); an open switch to
a bus the closed tree doesn't reach; a switch on a secondary ([split phase](split-phase.md)).

## SeriesCompensator (`type=reactor`)

`get_series_compensator(compensator, "pu", base_power=3 * s_base)`. A 1-phase reactor is `r`, `x` on its phase. A
multi-phase one is the coupled matrix of a transposed element, core's `balanced_matrix`: self `(2 Z1 + Z0) / 3`,
mutual `(Z0 − Z1) / 3`. With `r0`/`x0` unset, `Z0 = Z1`, which leaves only the diagonal.

Excerpt from `cimhub_distopf/tests/atoms/line/export/codes/branch_data.csv` (some columns): `l1` on IEEE13's
`mtx601` with charging, `l2` on the 2-phase `mtx603` (conductors C, B), `l3` on a sequence code and `l4` on a 1-phase
code with `C1=0`:

```
fb,tb,type,name,phases,r_aa,r_ab,r_bb,r_bc,r_cc,b_a,b_b,b_c
1,2,line,l1,abc,0.022752750554733723,0.010243662587412584,0.022161770020844535,0.010079501327998923,0.02241786158552985,6.530194396636884e-06,6.036771361034579e-06,5.469005372238439e-06
2,3,line,l2,bc,0.0,0.0,0.02173166752118074,0.003391571619486282,0.021823597826452386,,1.0625584998520176e-06,1.0535179024968667e-06
2,4,line,l3,abc,0.03467085798816568,0.00866771449704142,0.03467085798816568,0.00866771449704142,0.03467085798816568,1.0873429165192705e-05,1.0873429165192705e-05,1.0873429165192705e-05
4,5,line,l4,a,0.026003143491124262,0.0,0.0,0.0,0.0,0.0,,
```

And from `switch/export/tie/branch_data.csv`, a fuse, a closed switch and an open tie at 1 mΩ on a 5.77 Ω base:

```
fb,tb,type,name,status,phases,r_aa,z_base
2,3,switch,fuse1,CLOSED,abc,0.00017335428994082842,5.768533333333333
6,4,switch,tie,OPEN,abc,0.00017335428994082842,5.768533333333333
2,5,switch,sw1,CLOSED,abc,0.00017335428994082842,5.768533333333333
```

**Upstream's converter.** On IEEE13 every line's r, x and b match. The switch's r differs: upstream writes the deck's
own switch line (1.73e-8 pu), and CIM gives a switch none, so the export writes 1 mΩ (1.73e-4 pu).
