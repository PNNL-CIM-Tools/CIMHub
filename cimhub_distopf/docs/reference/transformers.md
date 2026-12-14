# Transformers and regulators

Two-winding transformers, banks of single-phase units, voltage regulators and their tap changers: how each becomes a
`branch_data` row of `type=transformer`, and a `reg_data` row when it has a tap that moves. A centre-tap transformer
is a `center_tap_xfmr` row ([split phase](split-phase.md)). How to read the tables is on the
[reference landing page](index.md).

| CIM | DistOPF | Module |
|---|---|---|
| `PowerTransformer`, 2 windings per unit, a 3-phase end or 1-phase phase-to-neutral coils | `branch_data`, `type=transformer` | `exporter/transformers.py` |
| `AutoTransformer`, `VoltageRegulator`, 2 ends | `branch_data`, `type=transformer` | `exporter/transformers.py` |
| `RatioTapChanger` with `lowStep < highStep` | `reg_data` | `exporter/regulators.py` |
| `TapChangerControl` | not written: `reg_data` has no settings | |

A unit is `get_transformer_units(transformer)`: each `TransformerTank`, else the transformer itself. Each is read by
core's `get_transformer_model` (on the core site's
[transformers reference](https://pnnl-cim-tools.github.io/CIMHub/core/reference/transformers/)).

## The ratio is in the bases

DistOPF has no off-nominal ratio. Each bus's `v_ln_base` already carries the transformer's ratio, so a unit's rated
ratio must equal the ratio of its two buses' base voltages. On a 1-phase coil the winding voltage (`base_u`) is
compared with the bus's LN base. On a 3-phase end, `rated_u` is compared with the LL base. A ratio more than
`RATIO_TOLERANCE = 1e-3` off raises, naming both (a sixth of a 0.625 % regulator step):

```
TransformerTank 't1': rated ratio 4160/460 V is not the base-voltage ratio 4160/480 V of ...; DistOPF has no off-nominal ratio
```

A ratio within the tolerance is accepted, and DistOPF solves it at the bases' ratio. That costs about the offset in
voltage: a 2.4 kV coil on a 2.4018 kV base reads its secondary 6e-4 low
([Checking a case](../guide/checking.md#what-agreement-to-expect)). An `AutoTransformer` has both sides on one
`BaseVoltage`.

## Transformer rows

`model = get_transformer_model(unit, "pu", base_power=n * s_base)`, with `n` the unit's phase conductors (1 or 3). Each
value comes out in pu of the winding's own voltage on the power of the phases it carries. Core's
`impedance_on_bus_base(pu, rated, bus) = pu × (rated / bus)²` then moves it to the bus's base.

| column | from |
|---|---|
| `r_<ii>` | `r₁ + r₂ + mesh(1,2).r` (unset terms count 0), on the to-bus's base, on each of the unit's phases. The mesh `r` is where the OpenDSS importer puts a regulator's stand-in `%R` |
| `x_<ii>` | `mesh(1,2).x` on the to-bus's base, on each phase |
| `r_<ij>`, `x_<ij>`, `i ≠ j` | 0: the bank is per phase |
| `b_*` | blank: no line charging |
| `g_sh_<i>`, `b_sh_<i>` | the core admittance (`model.core`) on each phase, moved to the from-bus's base by `admittance_on_bus_base`. CIM's core is `g + j b`, with an inductive `b` negative. DistOPF's is `g − j b_sh` at the from-bus, so `b_sh = −b`, positive when inductive. Unset in CIM: blank, which FBS reads as 0 |
| `v_ln_base` | the to-bus's LN base |
| `z_base` | `z_base(to_end, 3 * s_base, on_system_base=True)`: the to-end's `BaseVoltage` on the system power, not its own rating |
| `status` | `CLOSED` |

The winding connection (D, Y, Yn), its 30° phase shift, and `rground`/`xground` are not written. DistOPF's
transformer is a per-phase series impedance. A D-Yg substation transformer is written as a diagonal per-phase
impedance, as upstream's converter does. That is right for magnitudes in balanced flow.

A regulator (`AutoTransformerEnd`s) reads the same way: its ends' `baseU` is the pu voltage, its mesh gives r and x,
and it has no core.

**Fail fast.** More than 2 windings (`has 3 windings; a DistOPF branch has two ends`); a coil between two phases or a
2-phase unit (`DistOPF's per-phase branch has neither`); a unit whose windings carry different phases (`DistOPF joins
each phase to itself`); a `PhaseTapChanger`; two units of one transformer on one phase; an off-nominal ratio; a
unit with no mesh impedance; a positive core `b` (a capacitive core). A lone 1-phase transformer on its own
secondary system also raises today. The topology walk bases that secondary as a single-phase system at the coil's
nominal voltage, which is off the coil by √3.

## Banks

The IEEE13 regulator is three 1-phase `VoltageRegulator`s between one pair of buses, one per phase. Closed branches
of one `type` between the same pair of buses, whose phases don't overlap, are written as one row. The phases are
the union, each column comes from the unit on that phase, and `name` joins the units' names with `+` in phase order.
Overlapping phases, or different types, raise (`is parallel to ...`).

Excerpt from `cimhub_distopf/tests/atoms/transformer/export/bank/branch_data.csv` (some columns): `t1` on phase a and
`t2` on phase b, one row, and only `t2` has a core:

```
fb,tb,type,name,phases,r_aa,x_aa,r_bb,x_bb,g_sh_b,b_sh_b
2,3,transformer,t1+t2,ab,0.19995940104166668,0.39991880208333336,0.19995940104166668,0.39991880208333336,0.00019999618951416844,0.000999980947570842
```

## reg_data

One row per transformer row that has at least one `RatioTapChanger` that moves (`lowStep < highStep`). A fixed tap is
ratio 1 and gives no row.

| column | from |
|---|---|
| `fb`, `tb`, `from_name`, `to_name` | the transformer row's |
| `tap_<i>` | the position minus `neutralStep`, on each phase the tap changer's unit carries. The position is `step` under `switch_state='actual'` and `normalStep` under `'normal'`. Phases without a tap changer stay blank |
| `phases` | the phases with a `tap_<i>` |
| `ratio_min`, `ratio_max` | `get_tap_ratio(tap, which="low")` and `(which="high")` |
| `num_taps` | `highStep − lowStep` |

DistOPF computes one ratio per position, `1 + tap × (ratio_max − ratio_min) / num_taps`, and FBS multiplies the
from-bus voltage by it toward the to-bus. So the phases of one row must share `ratio_min`, `ratio_max` and
`num_taps`, and the tap changer must be on the to-bus end.

Excerpt from `regulator/export/ieee13/reg_data.csv`: IEEE13's Reg1 to Reg3, a bank of three 1-phase regulators, at
their published taps 10, 8 and 11. FBS on it gives `n2 / n1 = 1 + tap × 0.2 / 32` on each phase within 1e-4:

```
fb,tb,from_name,to_name,tap_a,tap_b,tap_c,phases,ratio_min,ratio_max,num_taps
2,3,n1,n2,10,8,11,abc,0.9,1.1,32
```

A ganged 3-phase regulator (`regulator/ganged`, one tap changer on a 3-phase end) writes its one position on every
phase: `tap_a`, `tap_b` and `tap_c` are all 4.

**Fail fast.** A tap changer on the from-bus end (`DistOPF's ratio is from the from-bus toward the to-bus`); phases of
one row with different ranges; two tap changers on one phase; a position that is not a whole step; the position
`switch_state` reads unset. The OpenDSS importer writes `step` and no `normalStep`, so `switch_state='normal'` on a
regulator imported from OpenDSS raises.

**Upstream's converter.** On IEEE13 the substation transformer, XFM1 and the taps match. The regulator bank differs.
Upstream writes each 1-phase unit as `eye(3)` times its impedance times tap², and sums the bank's three rows. So each
phase carries all three units, at Σ tap² = 3.374 times one unit (2.022e-4 pu against 5.994e-5). This is recorded as an
upstream issue. Names differ too: upstream lowercases them and joins a bank's names without a separator
(`reg1reg2reg3`).
