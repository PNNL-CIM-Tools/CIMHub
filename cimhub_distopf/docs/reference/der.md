# Generators and batteries

PV inverters and synchronous machines become `gen_data`. Battery inverters become `bat_data`. Each table has one
row per bus, with the bus's devices summed. A DER on `s1`/`s2` is on [split phase](split-phase.md). How to read the
tables is on the [reference landing page](index.md).

| CIM | DistOPF | Read through | Module |
|---|---|---|---|
| `PowerElectronicsConnection` with one `PhotoVoltaicUnit` | `gen_data` | `get_der_output`, `get_inverter_rating` | `exporter/generators.py` |
| `SynchronousMachine` | `gen_data` | `get_der_output`, `get_machine_rating` | `exporter/generators.py` |
| `PowerElectronicsConnection` with one `BatteryUnit` | `bat_data` | `get_der_output`, `get_inverter_rating`, `get_battery_unit` | `exporter/batteries.py` |
| a connection with no unit, several units, or a wind unit; an `AsynchronousMachine` | raises | | `exporter/cim_to_distopf.py` |
| a device's `EnergyConnectionSchedule` | `gen_shape` and its column ([Schedules](../guide/schedules.md)) | `get_device_schedule` | `exporter/generators.py` |

Values are read in the generation sign (`sign="generation"`): a positive `p` is power into the network, and a
battery's positive `p` is discharge. A DER reaches its bus as a load does. A phase its bus doesn't carry raises, and so
does a delta DER on one conductor. A wye DER and a machine (CIM gives a machine no connection) are taken per phase as
`get_der_output` gives them. A delta DER's power is rotated by core's `delta_to_wye`, as a delta load's is
([loads](loads.md#loads)).

## gen_data

| column | from |
|---|---|
| `id`, `name` | the bus's |
| `p_<ph>`, `q_<ph>` | the sum over the bus's generators of `get_der_output(eq, "W", "VAr", sign="generation").per_phase`, divided by `s_base`. This is CIM's snapshot output, so FBS matches OpenDSS. With a schedule, `p_<ph>` is the row's peak ([Schedules](../guide/schedules.md#generator-curves)) |
| `s_<ph>_max` | the sum of each generator's `rated_s / conductors`. `ratedS` is required, so an unset one raises |
| `q_<ph>_min`, `q_<ph>_max` | the sum of each generator's `min_q / conductors` and `max_q / conductors`, in the generation sign; blank when any generator on that phase has no limit |
| `phases` | the union of the generators' phases |
| `control_variable` | blank: fixed P and Q, the snapshot CIM holds |
| `gen_shape` | blank, or `<bus name>_gen` when a generator on the bus is scheduled |
| `primary_phase` | blank, except on a secondary |

DistOPF's generators can't absorb active power (its OPF checks `p_<ph> >= 0`), so a generator whose `p` on a phase is
negative raises: `absorbs active power (W by phase {...}); DistOPF's generators can't`.

Excerpt from `cimhub_distopf/tests/atoms/der/export/pv/gen_data.csv` (some columns): a 3-phase PV of 500 kW, 100 kvar
and 600 kVA on n1, and two 1-phase PVs on n2's phases a and b in one row:

```
id,name,phases,p_a,q_a,s_a_max,q_a_max,q_a_min,control_variable,gen_shape
2,n1,abc,0.16666666666666666,0.03333333333333333,0.2,0.2,-0.2,,
3,n2,ab,0.05,0.01,0.06,0.06,-0.06,,
```

**Upstream's converter.** On the PV, machine and battery decks every value the export writes matches (abs 1e-12).
Two things differ. Upstream writes ±s for a machine's q limits, which CIM leaves unset. It also names a row after
its first device, while the exporter names it after its bus. Upstream takes a PV's Pmpp as `p`, which equals CIM's
`p` at irradiance 1, as on these decks.

## bat_data

`bat_data` holds bus totals, and DistOPF splits `p`, `q` and the ratings evenly over `phases`. So two 1-phase
batteries of different sizes on one bus come out balanced.

| column | from |
|---|---|
| `id`, `name` | the bus's |
| `s_max` | the sum of `get_inverter_rating(...).rated_s` |
| `energy_capacity` | the sum of `get_battery_unit(...).rated_e`, in pu·h: Wh / (`s_base` · 1 h). Unset raises: DistOPF needs it above 0 |
| `start_soc` | Σ `storedE` / Σ `ratedE`. An unset `storedE` raises |
| `min_soc` | Σ `minimumE` / Σ `ratedE`; blank when any is unset (DistOPF reads 0) |
| `max_soc` | blank: CIM has no maximum (DistOPF reads 1) |
| `charge_efficiency`, `discharge_efficiency` | `get_battery_unit(..., efficiency_unit="pu")`; blank when unset (DistOPF reads 1). Batteries on one bus with different efficiencies raise |
| `annual_cycle_limit` | blank: CIM has no home for it (DistOPF reads 365) |
| `control_variable` | blank: fixed `p` and `q` (upstream's converter writes `P`) |
| `p`, `q` | the sum of `get_der_output(eq, "W", "VAr", sign="generation").total` (discharge positive), divided by `s_base` |
| `q_min`, `q_max` | the sum of `get_inverter_rating(...).min_q`, `max_q`, in the generation sign; blank when any battery has no limit |
| `phases` | the union of the batteries' phases |

A battery's schedule is not exported: `bat_data` has no shape column, the OPF dispatches the battery, and FBS holds
its `p`. One WARNING names the schedule.

Excerpt from `cimhub_distopf/tests/atoms/der/export/battery/bat_data.csv` (some columns): a Storage discharging
200 kW at 60 % (1000 kWh, 20 % reserve, efficiencies 95 / 90 %) on n1, and one charging 80 kW on n2:

```
id,name,phases,s_max,energy_capacity,start_soc,min_soc,max_soc,charge_efficiency,discharge_efficiency,p,q
2,n1,abc,0.25,1.0,0.6,0.2,,0.95,0.9,0.2,0.0
3,n2,abc,0.1,0.4,0.5,0.1,,0.95,0.9,-0.08,0.0
```

**Fail fast.** `ratedE` or `storedE` unset; batteries on one bus with different efficiencies; a battery on a
secondary (`bat_data` has no `s1`/`s2` columns).
