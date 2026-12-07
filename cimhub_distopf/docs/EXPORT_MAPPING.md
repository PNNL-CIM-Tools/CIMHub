# CIM to DistOPF export mapping

How `cim_to_distopf` fills each DistOPF case table from a cim18v17 model through the core getters. Each section
is written and approved before its exporter slice is coded. The slices are listed in the wave plan (D2-D7).

## Conventions

- Bus ids are 1..N in the depth-first order of `cimtopology.core.Topology.sort()` from the one swing bus, so
  every branch's `fb` is upstream of its `tb`.
- `s_base` is per phase (default 1 MVA). A branch's `z_base` is `v_ln_base² / s_base` on its to-bus, which is
  `v_ll_base² / (3 · s_base)`: the impedance base of a three-phase system base of `3 · s_base`. Impedances
  therefore come from `get_qty(..., 'pu', base='system', system_base=3 * s_base)`.
- A value CIM doesn't give is left unset and written blank, never 0.

No table is mapped yet.
