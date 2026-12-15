"""A three-winding transformer's mesh impedances as their star (T) equivalent (DistOPF G22).

``get_transformer_model`` gives the mesh: the impedance between each pair of windings with the third open,
z_ij = z_i + z_j. A format that models the unit as a T (DistOPF's centre tap: a primary branch, then one per
secondary half) needs each winding's own share: z_i = (z_ij + z_ik − z_jk) / 2. The values are on one base, and may
be complex. A star share can be negative (a mesh that breaks the triangle inequality); that is the equivalent, not
an error.
"""

from __future__ import annotations

from typing import NamedTuple


class Star(NamedTuple):
    first: complex | float
    second: complex | float
    third: complex | float


def mesh_to_star(z12: complex | float, z13: complex | float, z23: complex | float) -> Star:
    """Each winding's star impedance from the three mesh impedances, on the same base."""
    return Star((z12 + z13 - z23) / 2, (z12 + z23 - z13) / 2, (z13 + z23 - z12) / 2)
