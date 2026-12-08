"""cimhub_core.derived.per_unit: hand-computed values, checked against ohms on both bases."""

import pytest

from cimhub_core.derived.per_unit import admittance_on_bus_base, impedance_on_bus_base


def test_impedance_keeps_its_ohms():
    # 0.08 pu on 13.8 kV and 100 MVA is 0.08 x 13.8^2 / 100 ohm; on a 13.2 kV bus that is pu x 13.2^2 / 100
    ohms = 0.08 * 13.8**2 / 100
    assert impedance_on_bus_base(0.08, 13.8, 13.2) == pytest.approx(ohms / (13.2**2 / 100))


def test_admittance_keeps_its_siemens():
    siemens = 0.002 / (13.8**2 / 100)
    assert admittance_on_bus_base(0.002, 13.8, 13.2) == pytest.approx(siemens * (13.2**2 / 100))


def test_equal_voltages_leave_the_value_alone():
    assert impedance_on_bus_base(0.05, 7.2, 7.2) == 0.05
    assert admittance_on_bus_base(0.05, 7.2, 7.2) == 0.05


def test_any_one_voltage_unit():
    assert impedance_on_bus_base(0.05, 13800, 13200) == pytest.approx(impedance_on_bus_base(0.05, 13.8, 13.2))
