"""DistributionRegulator → VoltageRegulator per phase + RatioTapChanger + TapChangerControl (tests/atoms/regulator)."""

import gdm_atoms
import pytest
from cimhub_core.cimtbl import check_fields
from cimhub_core.getters.terminals import get_terminal_phases
from cimhub_gdm.importer import regulator
from gdm.systems.distribution.components import DistributionRegulator, MatrixImpedanceBranch
from gdm.systems.distribution.controllers import RegulatorController
from gdm.systems.distribution.enums import Phase
from gdm.quantities import Distance, Voltage

from cimhub_gdm import gdm_to_cim


def test_regulators_match_golden():
    system = gdm_atoms.shell_system()
    gdm_atoms.add_regulators(system)
    gdm_atoms.assert_import_matches(system, gdm_atoms.ATOMS / "regulator" / "regulators.cimtbl")


@pytest.mark.parametrize("fields, cls", [
    (regulator.FIELDS_DistributionRegulator, DistributionRegulator),
    (regulator.FIELDS_RegulatorController, RegulatorController),
])
def test_fields_are_classified(fields, cls):
    check_fields(fields, cls)


def test_targets_are_on_the_primary_side():
    system = gdm_atoms.shell_system()
    controller = gdm_atoms.regulator_controller(Phase.A, ldc=True, system=system)
    assert regulator.regulator_targets(controller) == (2440.0, 40.0, 2200.0, 2600.0)
    assert regulator.line_drop_ohm(controller.ldc_R, controller).value == pytest.approx(3 * 20 / 700)


def test_line_drop_without_ldc_is_none():
    system = gdm_atoms.shell_system()
    controller = gdm_atoms.regulator_controller(Phase.A, system=system)
    assert regulator.line_drop_ohm(Voltage(3, "volt"), controller) is None


def _regulators(change, name="r1"):
    system = gdm_atoms.shell_system()
    gdm_atoms.add_regulators(system)
    change(system.get_component(DistributionRegulator, name), system)
    return system


def test_swapped_voltage_limits_raise():
    def change(r1, system):
        r1.controllers[0].min_v_limit = Voltage(132, "volt")
        r1.controllers[0].max_v_limit = Voltage(102, "volt")

    with pytest.raises(ValueError, match="min_v_limit .* is above max_v_limit"):
        gdm_to_cim(_regulators(change))


def test_remote_controlled_bus_with_nothing_on_it_raises():
    def change(r1, system):
        r1.controllers[0].controlled_bus = gdm_atoms.bus(system, "b2")

    with pytest.raises(ValueError, match="controlled_bus 'b2' has no line, switch or transformer Terminal on "
                                         "phase A"):
        gdm_to_cim(_regulators(change))


def _remote_b2(regulators, extra=None):
    """The line atoms (b2 holds ABC lines and the phase-C-only mtx1) and ``regulators``, each controlled at b2."""
    system = gdm_atoms.shell_system()
    gdm_atoms.add_lines(system)
    gdm_atoms.add_regulators(system, names=regulators)
    for name in regulators:
        for controller in system.get_component(DistributionRegulator, name).controllers:
            controller.controlled_bus = gdm_atoms.bus(system, "b2")
    return system


@pytest.mark.parametrize("unit, phase", [("vr_r1", "A"), ("vr_rb_a", "A"), ("vr_rb_b", "B"), ("vr_rb_c", "C"),
                                         ("vr_rg", "A")])
def test_remote_controlled_bus_monitors_the_first_terminal_on_its_phase(unit, phase):
    network = gdm_to_cim(_remote_b2(("r1", "rb", "rg")))
    terminal = network.find_by_mRID(f"{unit}_ctrl").Terminal
    carrying = sorted(t.mRID for t in network.find_by_mRID("b2").Terminals
                      if network.cim.SinglePhaseKind(phase) in get_terminal_phases(t))
    assert terminal.ConnectivityNode.mRID == "b2"
    assert terminal.mRID == carrying[0]
    assert network.cim.SinglePhaseKind(phase) in get_terminal_phases(terminal)


def test_remote_controlled_bus_without_the_phase_raises():
    """b2 reached only by a phase-C line: the A controller has nothing there to monitor."""
    system = gdm_atoms.shell_system()
    gdm_atoms.add_regulators(system, names=("r1",))
    catalog = gdm_atoms.matrix_catalog("c1", [[0.3]], [[0.6]], [[3.0]], "kilometer", 100)
    system.add_component(MatrixImpedanceBranch(
        name="c_only", buses=[gdm_atoms.bus(system, "b3"), gdm_atoms.bus(system, "b2")], phases=[Phase.C],
        length=Distance(0.1, "kilometer"), equipment=catalog, feeder=gdm_atoms.feeder(system, "atom")))
    system.get_component(DistributionRegulator, "r1").controllers[0].controlled_bus = gdm_atoms.bus(system, "b2")
    with pytest.raises(ValueError, match="controlled_bus 'b2' has no line, switch or transformer Terminal on phase A"):
        gdm_to_cim(system)


def test_gang_taps_that_differ_raise():
    def change(rg, system):
        rg.tap_positions = [[1.0] * 3, [1.0125, 1.0, 1.0]]

    with pytest.raises(ValueError, match="gang taps \\[1.0, 1.0125\\] on winding 2 differ"):
        gdm_to_cim(_regulators(change, "rg"))


def test_gang_on_two_phases_raises():
    system = gdm_atoms.shell_system()
    catalog = gdm_atoms.transformer_catalog(
        "reg2", [gdm_atoms.winding(2.4018, gdm_atoms.LG, 3333, 0.001, phases=2) for _ in range(2)], [(0, 1)], [0.01])
    controller = gdm_atoms.regulator_controller(Phase.A, system=system)
    system.add_component(DistributionRegulator(
        name="r2", buses=[gdm_atoms.bus(system, "b1"), gdm_atoms.bus(system, "b3")],
        winding_phases=[[Phase.A, Phase.B]] * 2, tap_positions=[[1.0, 1.0]] * 2, equipment=catalog,
        controllers=[controller] * 2, feeder=gdm_atoms.feeder(system, "atom")))
    with pytest.raises(ValueError, match="one controller on \\['A', 'B'\\]; a gang unit is mapped on A, B and C"):
        gdm_to_cim(system)


def test_controller_on_an_unregulated_phase_raises():
    def change(r1, system):
        r1.controllers[0].controlled_phase = Phase.B

    with pytest.raises(ValueError, match="controllers on \\['B'\\] for regulated phases \\['A'\\]"):
        gdm_to_cim(_regulators(change))


@pytest.mark.parametrize("unit, coil_volts, rated_va, r_percent", [
    ("vr_r1", 2401.8, 1666e3, 0.01),             # one phase: the coil and the through rating per phase
    ("vr_rg", 2401.8 * 3 ** 0.5, 5000e3, 0.002),  # a gang: line to line and the three phases' rating
])
def test_mesh_impedance_is_percent_on_end_1(unit, coil_volts, rated_va, r_percent):
    system = gdm_atoms.shell_system()
    gdm_atoms.add_regulators(system)
    mesh = gdm_to_cim(system).find_by_mRID(f"{unit}_mesh_12")
    z_base = coil_volts ** 2 / rated_va
    assert float(mesh.r.to("ohm")) == pytest.approx(r_percent / 100 * z_base)
    assert float(mesh.x.to("ohm")) == pytest.approx(0.01 / 100 * z_base)


def test_unequal_winding_ratings_raise():
    def change(r1, system):
        r1.equipment.windings[1].rated_power = r1.equipment.windings[1].rated_power * 2

    with pytest.raises(ValueError, match="winding ratings .* differ"):
        gdm_to_cim(_regulators(change))
