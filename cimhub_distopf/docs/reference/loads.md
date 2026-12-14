# Loads and capacitors

`EnergyConsumer` and its load response become `bus_data`'s load columns. `LinearShuntCompensator` becomes `cap_data`.
Both are summed per phase over the devices on each bus, because DistOPF has one row per bus. A load on `s1`/`s2` is on
[split phase](split-phase.md). How to read the tables is on the [reference landing page](index.md).

| CIM | DistOPF | Read through | Module |
|---|---|---|---|
| `EnergyConsumer`, `ConformLoad`, `NonConformLoad` | `bus_data` `pl_*`, `ql_*`, `has_load` | `get_phase_loads` | `exporter/loads.py` |
| `LoadResponseCharacteristic` | `cvr_p`, `cvr_q` | `get_load_response`, core `cvr_factors` | `exporter/loads.py` |
| a `ConformLoad`'s `ConformLoadGroup` | `load_shape` | `get_load_schedule` | `exporter/loads.py` |
| `LinearShuntCompensator` | `cap_data` | `get_shunt_reactive_power` | `exporter/capacitors.py` |
| a capacitor's `RegulatingControl` | not written: `cap_data` has no control settings | | |

A device reaches its bus through its terminal's `ConnectivityNode`, and must sit on phases the bus carries. DistOPF
would drop the rest, so the exporter raises instead: `on phase c, which its bus (phases 'ab') doesn't have`. An
out-of-service device is left out.

## Loads

| column | from |
|---|---|
| `pl_a..c`, `ql_a..c` | the sum over the bus's loads of each load's power on the phase, divided by `s_base`. A wye load (`Y`, `Yn`): `get_phase_loads(consumer, "W", "VAr").per_phase`. A delta load: each branch as wye injections (below) |
| `has_load` | `True` on a bus with an in-service load, even one of zero power |
| `cvr_p`, `cvr_q` | each load's CVR factor (below), weighted over the bus's loads by `|p|` (`cvr_q` by `|q|`); 0 on a bus with no load |
| `load_shape` | the export name of the bus's loads' one `ConformLoadGroup`; blank when none has one. Its column is in `schedules.csv` ([Schedules](../guide/schedules.md)) |

`get_phase_loads` uses each `EnergyConsumerPhase`'s values when every child has them, else the total split evenly over
the phase conductors. CIM gives a load no rated voltage: `p` and `q` are at the `BaseVoltage`, so there is no
rated-to-base rescale. An ungrounded wye is written as wye. Its phase currents equal a grounded wye's at balanced
voltages, and DistOPF has no neutral to tell them apart.

**Delta loads.** DistOPF has no delta load. Core's `delta_to_wye` turns each delta branch from phase i to phase j
(AB, BC, CA) with power S into `S / √3 ∠ −30°` at i and `S / √3 ∠ +30°` at j. That is exact at balanced voltages, and
upstream's converter writes the same. The two injections sum to S, and a balanced 3-phase delta comes out as S/3 per
phase. A 2-conductor delta is one branch carrying the total.

**CVR.** DistOPF models a load as `P = P0 (1 + cvr_p / 2 · (V² − 1))`, and Q the same with `cvr_q`. Its slope at
V = 1 is `cvr`, so core's `cvr_factors` gives:

| Load response | `cvr` | Exact for |
|---|---|---|
| ZIP (`exponential` false) | `2·Z + I`, from the impedance and current fractions | constant power (0) and constant impedance (2). Constant current (1) is off by (V − 1)² / 2, 0.125 % of P0 at 0.95 pu |
| exponential | the voltage exponent | exponents 0 and 2 |
| none | 0 (constant power) | |

**Fail fast.** A delta on one conductor; `phaseConnection` I or G; a load on a phase its bus doesn't carry; loads on
one bus with different groups (`a DistOPF bus has one load_shape`); a `NonConformLoad` with a group (its schedule is in
value units, and `load_shape` names a multiplier).

Excerpt from `cimhub_distopf/tests/atoms/load/export/delta/bus_data.csv` (some columns): IEEE13's 671, a balanced
3-phase delta of 1155 kW and 660 kVAr, and 646, a constant-impedance delta on b–c of 230 kW and 132 kVAr, rotated:

```
id,name,phases,pl_a,ql_a,pl_b,ql_b,pl_c,ql_c,cvr_p,cvr_q,has_load
2,n1,abc,0.38500000000000006,0.22000000000000006,0.38500000000000006,0.22000000000000006,0.38500000000000006,0.22000000000000006,0.0,0.0,True
3,n2,bc,0.0,0.0,0.15310511776651534,-0.00039528095680694967,0.07689488223348473,0.13239528095680697,2.0,2.0,True
```

On `load/mixed`, a 100 kW constant-power load and a 300 kW constant-impedance one on one bus give
`cvr_p = (0 · 100 + 2 · 300) / 400 = 1.5`.

**Upstream's converter.** On the load decks, and on IEEE13, `pl_*`, `ql_*` and `cvr_*` match by bus name, except
for a voltage-dependent load whose kV is not its bus's base. Upstream scales that load by
`(bus base / load kV) ** cvr`. On IEEE13 that is 611 and 652, rated 2.4 kV on a 2.40178 kV base.

## Capacitors

DistOPF's `q_<ph>` is a nominal Q in pu that both solvers scale by the bus voltage squared. So it is the Q at 1 pu of
the bus's base, and it must be at least 0. A row has no on/off column: FBS takes every row as on, and the OPF's
mixed-integer mode switches each phase of a row as one step.

| column | from |
|---|---|
| `id`, `name` | the bus's |
| `q_<ph>` | the sum over the bus's capacitors of `get_shunt_reactive_power(shunt, "VAr", sections=switch_state, voltage="base").per_phase`, divided by `s_base`. `voltage="base"` gives `b · V_base²`, the Q at the bus's base, which is upstream's rated-to-base rescale with no unit math in the spoke |
| `phases` | the union of the capacitors' phases |

`sections=switch_state` counts the sections in service: `sections` under `'actual'`, `normalSections` under
`'normal'`. A capacitor with no section in service writes no row, as upstream skips one with every step off. A wye
bank is split evenly over its phase conductors. So is a 3-phase delta bank, which is exact at balanced voltages.

**Fail fast.** A negative Q (a shunt reactor, `DistOPF's cap_data q is >= 0`); a delta capacitor on 2 conductors (its
wye equivalent puts P on each phase, which `cap_data` can't hold); a connection other than wye or delta; a
`BaseVoltage` other than its bus's; `gPerSection` or a per-phase `bPerSection` (core raises); a capacitor on a
secondary.

Excerpt from `cimhub_distopf/tests/atoms/capacitor/export/wye/cap_data.csv`: IEEE13's Cap1 (600 kvar at 4.16 kV) on
n1, and on n2 Cap2 (100 kvar on c) with a 50 kvar one on a, both rated 2.4 kV on the 4.16 kV bus, so scaled by
(2401.78 / 2400)²:

```
id,name,phases,q_a,q_b,q_c
2,n1,abc,0.2,0.2,0.2
3,n2,ac,0.05007407407407408,0.0,0.10014814814814817
```

**Upstream's converter.** `q_*` match by bus on every capacitor deck and on IEEE13. Upstream joins a row's phases in
device order (`ca`), while the exporter writes `abc` order (`ac`).
