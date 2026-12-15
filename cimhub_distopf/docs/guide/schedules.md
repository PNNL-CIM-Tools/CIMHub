# Schedules

A DistOPF case solves over time steps when it has a `schedules.csv`: one row per step, and one column per curve
that a bus's `load_shape` or a generator row's `gen_shape` names. The exporter writes it from the network's load
group schedules and device schedules. CIM keeps the points of those schedules outside the network, in Parquet tables
beside the model ([time points](https://pnnl-cim-tools.github.io/CIMHub/core/guide/time-points/) on the core site),
so you pass them in.

```python
import tempfile
from pathlib import Path

import cimtables
import distopf

from cimhub_core.time_points import read_time_points
from cimhub_distopf.exporter.cim_to_distopf import cim_to_distopf

master = Path("cimhub_distopf/tests/atoms/schedule/der/der.cimtbl")
network = cimtables.load_model(master)
time_points = read_time_points(master, network)          # {'EnergyConnectionTimePoint': ..., 'RegularTimePoint': ...}

case_dir = Path(tempfile.mkdtemp()) / "der"
cim_to_distopf(network, case_dir, time_points=time_points, name_source="name")
print((case_dir / "schedules.csv").read_text())
```

```
time,n1_gen,n2_gen,residential
0,0.11111111111111112,1.0,0.5
1,0.6666666666666666,0.5833333333333334,0.8
2,1.0,0.8333333333333334,1.0
3,0.3333333333333333,0.3333333333333333,0.7
```

`read_time_points` reads the tables beside a CIM XML file or a `.cimtbl` master. An importer that fills a
`time_points` dict (`dss_to_cim(..., time_points=...)`) gives the same dict. This needs `pyarrow`
([installation](installation.md#schedules-need-pyarrow)).

## The step length is yours to give

The CSVs don't hold the step length or the number of steps. `create_case` takes them:

```python
case = distopf.create_case(data_path=case_dir, n_steps=4, delta_t=1)    # 4 steps of 1 hour
voltages = case.run_fbs().voltages                                       # one row per (step, bus)
```

Every schedule in a case must cover the same steps: the same start, the same step and the same number of points.
Two that differ raise (`schedules cover different steps ...`). The exporter doesn't resample or truncate.

## Load curves

A bus's loads name one `ConformLoadGroup`. The group's name is the bus's `load_shape`, and its one schedule becomes a
column of that name.

| The group's schedule | Columns |
|---|---|
| `value1` only, or `value2` equal to `value1` at every point | `<group>`: p and q both follow it |
| `value2` differs | `<group>.p` and `<group>.q` |
| no schedule, or no points | none: DistOPF reads a missing column as 1, and the WARNING below names the group |

A schedule's values must be multipliers (no unit, or `none`). A group whose schedules are days by `Season` or
`DayType` raises, because `schedules.csv` is one time series. Loads on one bus with different groups raise: a bus has
one `load_shape`. A `NonConformLoad`'s group raises too, since its schedule is in value units.

## Generator curves

A `gen_data` row is a bus's generators summed, and DistOPF scales every phase of the row by one multiplier, the
column `gen_shape` names. When any generator on the bus has an `EnergyConnectionSchedule` with points, the row gets
its own column, `<bus name>_gen`:

- The row's output at step t is the sum of each generator's share: a scheduled one's points, an unscheduled one's
  snapshot, held.
- `p_<ph>` is the row's peak over the steps, and the column is the output over that peak, in [0, 1]. DistOPF's `p` is
  the power available before `gen_shape`, so a PV that is 0 in the snapshot (at night) still works.
- The multiplier must be the same on every phase of the row, else it raises: one column can't scale phases
  differently.
- DistOPF holds a generator's `q` at every step. So a scheduled generator's q points must be constant (a PV at
  pf 0.9 raises), and that constant is its `q_<ph>`.

On `schedule/der` above, n1's PV peaks at 450 kW over the steps (its snapshot is 500 kW), so `p_a` is 0.15 pu and its
multipliers are 1/9, 2/3, 1 and 1/3. n2 has a scheduled machine and an unscheduled PV, blended into one `n2_gen`
column.

## Batteries, and what is not exported

`bat_data` has no shape column: the OPF dispatches a battery, and FBS holds its `p`. A battery's schedule is not
exported. Neither is a schedule with no points. One WARNING names every schedule dropped either way. On
`schedule/battery`, a Storage that follows a yearly shape:

```
WARNING cimhub_distopf.exporter.schedules: DistOPF: the schedules of 1 load groups and devices are not exported
(no points, or a battery's): ["PowerElectronicsConnection 'storage_b1'"]
```

When `time_points` is not passed at all, every schedule has no points, so the WARNING names them all. Then no
`schedules.csv` is written, `gen_shape` is blank, and the snapshot values stand.

## Reserved names

DistOPF reads some column names with their own meaning: `time`, `default` (a blank `load_shape`), `PV` (a blank
`gen_shape`), `price` and the swing voltages `v_a`, `v_b`, `v_c`. A group named one of these, or two curves with one
name (a group named `n2_gen`), raise. CIM has no source for `price` or the swing-voltage columns, so they are never
written.
