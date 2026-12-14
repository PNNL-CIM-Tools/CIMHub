"""cimhub_core.derived.mesh: a three-winding mesh as its star."""

import pytest

from cimhub_core.derived.mesh import mesh_to_star


def test_a_centre_taps_mesh_as_its_star():
    """IEEE13_CDPSM's CT5: XHL 2.04, XHT 2.04, XLT 1.36 % gives the primary 1.36 and each half 0.68 %."""
    star = mesh_to_star(2.04, 2.04, 1.36)
    assert star == pytest.approx((1.36, 0.68, 0.68))


def test_the_star_gives_the_mesh_back():
    z12, z13, z23 = 0.01 + 0.05j, 0.02 + 0.04j, 0.015 + 0.03j
    star = mesh_to_star(z12, z13, z23)
    assert [star.first + star.second, star.first + star.third, star.second + star.third] == pytest.approx(
        [z12, z13, z23])
