"""A transformer's per-unit values moved from a winding's own voltage to its bus's base voltage, at the same power.

``get_transformer_model`` gives a winding's pu on its own voltage (``ratedU``, or a coil's ``baseU``). A bus-branch or
per-phase format (RAW CZ 1 / CM 1, DistOPF) puts it on the bus's BaseVoltage instead. The power base is unchanged,
so only the voltage ratio enters: z_base scales with U², so an impedance moves by (rated / bus)² and an admittance by
(bus / rated)². ``rated`` and ``bus`` are in any one voltage unit. Moved from ``cimhub_raw`` (DistOPF G6). A candidate
for CIM-Tables (UPSTREAM_REQUESTS U4).
"""

from __future__ import annotations


def impedance_on_bus_base(per_unit: float, rated: float, bus: float) -> float:
    """An impedance in pu on the winding's voltage ``rated`` as pu on the bus's ``bus``: pu x (rated / bus)²."""
    return per_unit * (rated / bus) ** 2


def admittance_on_bus_base(per_unit: float, rated: float, bus: float) -> float:
    """An admittance in pu on the winding's voltage ``rated`` as pu on the bus's ``bus``: pu x (bus / rated)²."""
    return per_unit * (bus / rated) ** 2
