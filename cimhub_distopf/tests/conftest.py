"""A small hand-built DistOPF case that uses every table, shared by the writer and conformance tests.

Three buses on one 1 MVA-per-phase base: the swing bus, a line to bus 2, and a regulator (a transformer branch
with a reg_data row) to bus 3. Bus 2 has a load and a battery; bus 3 a load, a generator and a capacitor.
"""
import pytest

from cimhub_core import GraphModel
from cimhub_distopf.schema import distopf_schema as schema

S_BASE = 1e6
V_LN_BASE = 2401.7771198288433
Z_BASE = V_LN_BASE**2 / S_BASE


def bus(id, name, bus_type, **values) -> schema.BusRecord:
    return schema.BusRecord(
        id=id, name=name, bus_type=bus_type, v_a=1.0, v_b=1.0, v_c=1.0, v_ln_base=V_LN_BASE, s_base=S_BASE,
        v_min=0.95, v_max=1.05, phases="abc", **values,
    )


def branch(fb, tb, name, branch_type, **impedance) -> schema.BranchRecord:
    names = {1: "sourcebus", 2: "n2", 3: "n3"}
    return schema.BranchRecord(
        fb=fb, tb=tb, from_name=names[fb], to_name=names[tb], branch_type=branch_type, name=name,
        status="CLOSED", s_base=S_BASE, v_ln_base=V_LN_BASE, z_base=Z_BASE, phases="abc", **impedance,
    )


def small_case_records() -> list:
    line = {"r_aa": 0.003, "r_ab": 0.001, "r_ac": 0.001, "r_bb": 0.003, "r_bc": 0.001, "r_cc": 0.003,
            "x_aa": 0.006, "x_ab": 0.002, "x_ac": 0.002, "x_bb": 0.006, "x_bc": 0.002, "x_cc": 0.006,
            "b_a": 1e-05, "b_b": 1e-05, "b_c": 1e-05}
    regulator = {"r_aa": 1e-05, "r_bb": 1e-05, "r_cc": 1e-05, "x_aa": 1e-04, "x_bb": 1e-04, "x_cc": 1e-04}
    load = {"pl_a": 0.1, "ql_a": 0.05, "pl_b": 0.1, "ql_b": 0.05, "pl_c": 0.1, "ql_c": 0.05, "cvr_p": 0.0,
            "cvr_q": 0.0, "load_shape": "default", "has_load": True}
    return [
        bus(1, "sourcebus", "SWING"),
        bus(2, "n2", "PQ", **load),
        bus(3, "n3", "PQ", **load, has_gen=True, has_cap=True),
        branch(1, 2, "line12", "line", **line),
        branch(2, 3, "reg23", "transformer", **regulator),
        schema.GeneratorRecord(
            id=3, name="n3", p_a=0.01, p_b=0.01, p_c=0.01, q_a=0.0, q_b=0.0, q_c=0.0, s_a_max=0.02, s_b_max=0.02,
            s_c_max=0.02, phases="abc", gen_shape="PV",
        ),
        schema.BatteryRecord(
            id=2, name="n2", s_max=0.05, phases="abc", energy_capacity=0.2, min_soc=0.1, max_soc=0.9,
            start_soc=0.5, charge_efficiency=0.95, discharge_efficiency=0.95, p=0.0, q=0.0,
        ),
        schema.CapacitorRecord(id=3, name="n3", q_a=0.05, q_b=0.05, q_c=0.05, phases="abc"),
        schema.RegulatorRecord(
            fb=2, tb=3, from_name="n2", to_name="n3", tap_a=2, tap_b=2, tap_c=2, phases="abc", ratio_min=0.9,
            ratio_max=1.1, num_taps=32,
        ),
        schema.ScheduleColumn(name="default", values=[1.0, 0.9]),
        schema.ScheduleColumn(name="PV", values=[0.5, 0.6]),
    ]


@pytest.fixture
def small_case() -> GraphModel:
    return GraphModel.from_objects(small_case_records())
