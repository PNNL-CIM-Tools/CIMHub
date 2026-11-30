"""Each bus's voltage base from the model, ``SetkVBase`` after ``CalcVoltageBases`` (EXPORT_MAPPING.md, bus voltage
bases)."""
from __future__ import annotations

from pathlib import Path

import opendssdirect as dss
import pytest
from cimtables import load_model

from cimhub_core.cimtbl_testing import cim_scope
from cimhub_opendss import DssImporter, DssReader
from cimhub_opendss.exporter.cim_to_dss import DssExporter, cim_to_dss
from cimhub_opendss.schema import opendss_schema as schema

from conftest import compile_deck

ATOMS = Path(__file__).parent / "atoms"

#: A four-wire delta secondary from an open-wye primary (synthetic): the lighting can is centre tapped, 120/240 V on
#: nodes 1 and 2; the power can closes the open delta on node 3, the high leg (208 V to neutral). 0.48 kV is in the
#: bases, as on a feeder with 480 V services. CalcVoltageBases alone puts this bus on 0.24 kV (0.139 kV to neutral,
#: legs at 0.86 pu); on a utility feeder it put such a bus on 0.48 kV (legs at 0.44 pu). Either way it guesses.
FOUR_WIRE_DELTA = """Clear
New Circuit.fwd basekV=12.47 bus1=sourcebus pu=1.0
New Transformer.lighting phases=1 windings=3 buses=[sourcebus.1.0 sec.1.0 sec.0.2] kVs=[7.2 0.12 0.12] kVAs=[25 25 25]
~ %Rs=[0.6 1.2 1.2] XHL=2.04 XHT=2.04 XLT=1.36
New Transformer.power phases=1 windings=2 buses=[sourcebus.2.0 sec.3.1] conns=[wye delta] kVs=[7.2 0.24] kVAs=[10 10]
~ %Rs=[0.6 0.6] XHL=1.5
New Load.leg1 phases=1 bus1=sec.1 kV=0.12 kW=2 kvar=0.5 model=1
New Load.leg2 phases=1 bus1=sec.2 kV=0.12 kW=2 kvar=0.5 model=1
Set voltagebases=[12.47 0.24 0.48]
CalcVoltageBases
"""


@pytest.fixture(autouse=True)
def _cim_scope():
    with cim_scope():
        yield


def test_four_wire_delta_secondary_is_on_its_120_v_legs_not_0_48_kv(tmp_path):
    """The bus is on its 0.24 kV BaseVoltage, split phase (the centre tap's s1/s2), so 0.12 kV to neutral: its legs
    read 1 pu, and the high leg, which one base per bus cannot serve, about sqrt(3)."""
    source = tmp_path / "four_wire_delta.dss"
    source.write_text(FOUR_WIRE_DELTA, encoding="utf-8")
    network = DssImporter(source.stem).to_cim(DssReader(source).read_all())
    written = tmp_path / "out" / "four_wire_delta.dss"
    cim_to_dss(network, written, name_source="name")
    commands = written.read_text(encoding="utf-8").splitlines()
    assert commands[commands.index("CalcVoltageBases") + 1:] == [
        "SetkVBase bus=sec kVLN=0.12", "SetkVBase bus=sourcebus kVLN=7.19955785679463"]
    compile_deck(written)
    dss.Text.Command("Solve")
    assert dss.Solution.Converged()
    dss.Circuit.SetActiveBus("sec")
    assert dss.Bus.kVBase() == pytest.approx(0.12)
    assert dss.Bus.puVmagAngle()[::2] == pytest.approx([1.0, 1.0, 1.73], abs=0.01)


def test_a_node_without_base_voltage_keeps_calc_voltage_bases_base():
    """No ConnectivityNode of the substation atom has a BaseVoltage, so none gets a SetkVBase."""
    model = DssExporter().to_model(load_model(ATOMS / "circuit" / "substation.cimtbl"), name_source="mrid")
    assert model.list_by_class(schema.Kvbase) == []
