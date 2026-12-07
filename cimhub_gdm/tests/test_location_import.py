"""Bus coordinates → equipment Locations (tests/atoms/location)."""

import gdm_atoms
import pytest
from cimhub_core.cimtbl import check_fields
from cimhub_gdm.importer import location
from infrasys import Location

from cimhub_gdm import gdm_to_cim


def _system(crs=gdm_atoms.CRS84):
    system = gdm_atoms.shell_system()
    gdm_atoms.add_lines(system)
    gdm_atoms.add_bus_coordinates(system, crs)
    return system


def test_locations_match_golden():
    gdm_atoms.assert_import_matches(_system(), gdm_atoms.ATOMS / "location" / "locations.cimtbl")


def test_fields_are_classified():
    check_fields(location.FIELDS_Location, Location)


def test_points_are_verbatim_in_terminal_order():
    network = gdm_to_cim(_system())
    points = sorted(network.find_by_mRID("ln_mtx3").Location.PositionPoints, key=lambda p: p.sequenceNumber)
    assert [(float(p.xPosition), float(p.yPosition)) for p in points] == [(-100.0, 40.0), (-100.01, 40.0)]


def test_no_crs_leaves_crs_urn_unset():
    network = gdm_to_cim(_system(crs=None))
    assert network.find_by_mRID(location.CRS_MRID).crsUrn is None


def test_no_coordinates_make_no_locations():
    system = gdm_atoms.shell_system()
    gdm_atoms.add_lines(system)
    network = gdm_to_cim(system)
    assert not network.graph.get(network.cim.Location) and not network.graph.get(network.cim.CoordinateSystem)


def test_two_coordinate_systems_raise():
    system = _system()
    gdm_atoms.bus(system, "b7").coordinate = Location(x=1.0, y=2.0, crs="EPSG:3857")
    with pytest.raises(ValueError, match="one crs per model is mapped"):
        gdm_to_cim(system)


def test_wkt_is_a_line_string_for_a_line_and_a_centroid_otherwise():
    network = gdm_to_cim(_system())
    cim = network.cim
    line, switch = network.find_by_mRID("ln_mtx3"), network.find_by_mRID("sw_gsw")
    assert location.wkt_geometry(line, [(0.0, 0.0), (2.0, 4.0)], cim) == "LINESTRING (0.0 0.0, 2.0 4.0)"
    assert location.wkt_geometry(switch, [(0.0, 0.0), (2.0, 4.0)], cim) == "POINT (1.0 2.0)"
