"""cimhub_core.getters.feeder_network on an inline feeder and the voltage regulator shape.

The feeder: source s -> line l1 -> n1; n1 -> transformer t (ends on n1 and n2, ABC to s1s2N) and n1 -> switch sw
(normally open, actually closed) -> n3; out-of-service line l9 n1 -> n4; node n5 on nothing.
"""

from pathlib import Path

import cimprofiles.cim18.cim18v17 as cim
import pytest
from cimtables import load_model
from cimtopology.core import Topology

from cimhub_core.cimtbl_testing import cim_scope
from cimhub_core.getters.feeder_network import get_feeder_network

SHAPES = Path(__file__).parents[1] / "src" / "cimhub_core" / "shapes"

FEEDER = """Profile = cim18v17
Object Feeder: mRID=fdr, name=fdr
Object BaseVoltage: mRID=bv_4p16kv, nominalVoltage (kV)=4.16
Object BaseVoltage: mRID=bv_240v, nominalVoltage (V)=240
Object ConnectivityNode: mRID=n5, name=n5, BaseVoltage=bv_4p16kv, ConnectivityNodeContainer=fdr
Object EnergySource: mRID=src, node=s, nominalVoltage (kV)=4.16, BaseVoltage=bv_4p16kv, EquipmentContainer=fdr
Object ACLineSegment: mRID=l1, node1=s, node2=n1, phases=ABC, r (ohm)=1, x (ohm)=2, BaseVoltage=bv_4p16kv, EquipmentContainer=fdr
Object ACLineSegment: mRID=l9, node1=n1, node2=n4, phases=ABC, r (ohm)=1, x (ohm)=2, inService=false, normallyInService=true, BaseVoltage=bv_4p16kv, EquipmentContainer=fdr
Object LoadBreakSwitch: mRID=sw, node1=n1, node2=n3, open=false, normalOpen=true, BaseVoltage=bv_4p16kv, EquipmentContainer=fdr
Object PowerTransformer: mRID=t, EquipmentContainer=fdr
Table PowerTransformerEnd: mRID, node, phases, endNumber, BaseVoltage, PowerTransformer=t
    t_2, n2, s1s2N, 2, bv_240v
    t_1, n1, ABC, 1, bv_4p16kv
"""


@pytest.fixture(autouse=True)
def _cim_scope():
    with cim_scope():
        yield


@pytest.fixture
def feeder(tmp_path):
    path = tmp_path / "feeder.cimtbl"
    path.write_text(FEEDER)
    return load_model(path)


def test_sources_branches_transformers_and_nodes(feeder):
    network = get_feeder_network(feeder, which="normal")
    assert [source.bus for source in network.sources] == ["s"]
    assert {(branch.name, branch.bus1, branch.bus2) for branch in network.branches} == {
        ("l1", "s", "n1"), ("l9", "n1", "n4"), ("sw", "n1", "n3")}
    [transformer] = network.transformers
    assert transformer.name == "t"
    assert [coil.bus for coil in transformer.coils] == ["n1", "n2"]  # endNumber order
    s1, s2 = cim.SinglePhaseKind.s1, cim.SinglePhaseKind.s2
    assert transformer.coils[1].conductors == frozenset({s1, s2})  # the neutral left out
    assert set(network.nodes) == {"s", "n1", "n2", "n3", "n4", "n5"}


def test_walk_only_fields_are_unset(feeder):
    network = get_feeder_network(feeder, which="normal")
    assert (network.sources[0].kv, network.sources[0].system) == (None, None)
    coil = network.transformers[0].coils[0]
    assert (coil.kv, coil.connection) == (None, None)


def test_switch_state_and_service_follow_which(feeder):
    normal = {branch.name: branch for branch in get_feeder_network(feeder, which="normal").branches}
    assert (normal["sw"].switch, normal["sw"].open) == (True, True)
    assert normal["l1"].switch is False
    actual = {branch.name: branch for branch in get_feeder_network(feeder, which="actual").branches}
    assert actual["sw"].open is False
    assert "l9" not in actual  # inService=false


def test_sort_orients_from_the_source(feeder):
    rows = {row.name: row for row in Topology(get_feeder_network(feeder, which="normal")).sort()}
    assert (rows["l1"].upstream, rows["l1"].downstream, rows["l1"].role) == ("s", ("n1",), "tree")
    assert (rows["t"].upstream, rows["t"].downstream) == ("n1", ("n2",))
    assert rows["sw"].role == "open"


def test_voltage_zones_split_at_the_transformer_and_join_an_open_switch(feeder):
    zones = Topology(get_feeder_network(feeder, which="normal")).voltage_zones()
    assert zones["s"] == zones["n1"] == zones["n3"] == zones["n4"]
    assert zones["n2"] != zones["n1"]


def test_gaps_name_nodes_on_nothing(feeder):
    assert Topology(get_feeder_network(feeder, which="normal")).gaps().isolated_nodes == ("n5",)
    # l9 is out of service now, so n4 is on nothing too
    assert set(Topology(get_feeder_network(feeder, which="actual")).gaps().isolated_nodes) == {"n4", "n5"}


def test_a_regulator_is_a_branch():
    network = get_feeder_network(load_model(SHAPES / "voltage_regulator.cimtbl"), which="normal")
    names = {branch.name for branch in network.branches}
    assert {"xf_reg1", "xf_vr3"} <= names
    assert network.transformers == ()


def test_which_is_required_and_checked(feeder):
    with pytest.raises(ValueError, match="which must be one of"):
        get_feeder_network(feeder, which="nominal")


def test_a_branch_needs_two_connected_terminals(feeder):
    line = next(line for line in feeder.graph[cim.ACLineSegment].values() if line.mRID == "l1")
    line.Terminals[1].ConnectivityNode = None
    with pytest.raises(ValueError, match="has no ConnectivityNode"):
        get_feeder_network(feeder, which="normal")
