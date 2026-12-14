# Buses and the swing bus

How the network's nodes become `bus_data` rows: their ids, the swing bus, each bus's base voltage and phases. The
load columns of `bus_data` are on [loads](loads.md), and a secondary bus's are on [split phase](split-phase.md). How
to read the tables is on the [reference landing page](index.md).

| CIM | DistOPF | Module |
|---|---|---|
| `ConnectivityNode` reached by the closed tree | one `bus_data` row | `exporter/buses.py` |
| the one in-service `EnergySource` | bus 1, `bus_type=SWING` | `exporter/buses.py` |
| `BaseVoltage` of the node | `v_ln_base` | `exporter/buses.py` |
| the topology (`get_feeder_network`, `cimtopology.core.Topology`) | every `id`, `fb` and `tb` | `exporter/cim_to_distopf.py` |

## Bus numbering

`export_context` builds `Topology(get_feeder_network(network, which=switch_state))` and sorts it. The source's node
is bus 1. Every further bus takes the next id when it first appears as a tree row's downstream bus. So ids are 1..N
in depth-first order, and every closed branch runs from a lower id to a higher one, which is how DistOPF's FBS walks
the feeder.

| Row role | Written as |
|---|---|
| `tree` | a branch, `fb` = upstream, `tb` = downstream |
| `open` (an open switch) | `status=OPEN` between two buses the closed tree already numbered; DistOPF drops it on read |
| `link` (a closed branch that closes a loop) | raises, unless it is a second branch on a pair the tree already joins (a bank, merged into one row) |

The walk visits children in the network's graph order, so the numbering is fixed for a given model. Upstream's
converter sorts neighbours by name, so its ids differ. Compare cases by bus name.

**Fail fast.** Not exactly one in-service `EnergySource` (`a DistOPF case has one swing bus`); a node no equipment
reaches (`ConnectivityNodes no equipment reaches`); a branch in an island no source reaches; a closed loop; an open
switch to a bus the closed tree doesn't reach.

## bus_data

| column | from |
|---|---|
| `id`, `name` | the bus order above; `export_name(node, name_source)` |
| `bus_type` | `SWING` on the source's node, `PQ` elsewhere |
| `v_a`, `v_b`, `v_c` | the swing bus: `get_source(source).magnitude` / `get_base_voltage(node, "V", form="LL")`, the source's magnitude in pu of its bus's base, on all three phases. Every other bus: 1.0, the flat start upstream writes |
| `v_ln_base` | `get_base_voltage(node, "V", form="LN")`, in V: the bus's `BaseVoltage` over √3 on a 3-phase system. A node with no `BaseVoltage` raises. A secondary bus: its leg (`form="leg"`, half its 240 V base) |
| `s_base` | the `s_base` argument, VA per phase |
| `v_min`, `v_max` | the arguments, on every bus |
| `phases` | the phases of the closed branches at the bus, in `abc` order, plus the source's on bus 1. A phase only an open switch carries is not counted, as upstream's converter drops it |
| `primary_phase` | blank, except on a secondary bus ([split phase](split-phase.md)) |
| `has_gen`, `has_cap` | `True` on each bus with a `gen_data` or `cap_data` row |
| `has_load` and the load columns | [loads](loads.md) |
| `latitude`, `longitude` | blank. A CIM node has no `Location` of its own; the equipment does |

The source's angle is not written: DistOPF has no swing angle. A source's Thevenin impedance has no column either.
DistOPF holds the swing bus at `v_a..v_c`, while OpenDSS solves its source behind its impedance, which is part of the
gap described in [Checking a case](../guide/checking.md#what-agreement-to-expect).

Excerpt from `cimhub_distopf/tests/atoms/line/export/codes/bus_data.csv`, a 4.16 kV circuit with its source at
1.02 pu and laterals on phases `bc` and `a` (some columns):

```
id,name,bus_type,v_a,v_b,v_c,v_ln_base,s_base,v_min,v_max,phases
1,sourcebus,SWING,1.02,1.02,1.02,2401.7771198288433,1000000.0,0.95,1.05,abc
2,n1,PQ,1.0,1.0,1.0,2401.7771198288433,1000000.0,0.95,1.05,abc
3,n2,PQ,1.0,1.0,1.0,2401.7771198288433,1000000.0,0.95,1.05,bc
4,n3,PQ,1.0,1.0,1.0,2401.7771198288433,1000000.0,0.95,1.05,abc
5,n4,PQ,1.0,1.0,1.0,2401.7771198288433,1000000.0,0.95,1.05,a
```

**Upstream's converter.** On the whole IEEE13 feeder, compared cell by cell, the bus names, phases, bases, swing
voltages and bus types match. Upstream fills `latitude` and `longitude` from a deck's bus coordinates, which the
test deck doesn't have.
