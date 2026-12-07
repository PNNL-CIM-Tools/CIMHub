# Auto generated from main.yaml by pythongen.py version: 0.0.1
# Schema: distopf-schema
#
# id: https://gridappsd.org/cimhub/distopf
# description: LinkML schema for the DistOPF case CSV files that distopf.create_case(data_path=...) reads (GRIDAPPSD/distopf develop @ 56d0707, v1.2.0): branch_data, bus_data, gen_data, bat_data, cap_data, reg_data and schedules. Tables are keyed by bus id; values are per unit on the per-phase s_base, impedances on the branch z_base. A blank cell is not 0: optional columns are left blank, never defaulted.
# license: https://opensource.org/licenses/BSD-3-Clause

import dataclasses
import re
from dataclasses import dataclass
from datetime import (
    date,
    datetime,
    time
)
from typing import (
    Any,
    ClassVar,
    Dict,
    List,
    Optional,
    Union
)

from jsonasobj2 import (
    JsonObj,
    as_dict
)
from linkml_runtime.linkml_model.meta import (
    EnumDefinition,
    PermissibleValue,
    PvFormulaOptions
)
from linkml_runtime.utils.curienamespace import CurieNamespace
from linkml_runtime.utils.enumerations import EnumDefinitionImpl
from linkml_runtime.utils.formatutils import (
    camelcase,
    sfx,
    underscore
)
from linkml_runtime.utils.metamodelcore import (
    bnode,
    empty_dict,
    empty_list
)
from linkml_runtime.utils.slot import Slot
from linkml_runtime.utils.yamlutils import (
    YAMLRoot,
    extended_float,
    extended_int,
    extended_str
)
from rdflib import (
    Namespace,
    URIRef
)

from linkml_runtime.linkml_model.types import Boolean, Float, Integer, String
from linkml_runtime.utils.metamodelcore import Bool

metamodel_version = "1.12.0"
version = "2.0.0"

# Namespaces
CIM = CurieNamespace('cim', 'http://iec.ch/TC57/CIM100#')
DISTOPF = CurieNamespace('distopf', 'https://gridappsd.org/cimhub/distopf')
LINKML = CurieNamespace('linkml', 'https://w3id.org/linkml/')
DEFAULT_ = DISTOPF


# Types

# Class references
class BusRecordId(extended_int):
    pass


class BranchRecordName(extended_str):
    pass


class GeneratorRecordId(extended_int):
    pass


class BatteryRecordId(extended_int):
    pass


class CapacitorRecordId(extended_int):
    pass


class RegulatorRecordTb(extended_int):
    pass


class ScheduleColumnName(extended_str):
    pass


@dataclass(repr=False)
class BusRecord(YAMLRoot):
    """
    One bus_data.csv row: a bus with its loads summed per phase, in pu on s_base.
    """
    _inherited_slots: ClassVar[list[str]] = []

    class_class_uri: ClassVar[URIRef] = DISTOPF["BusRecord"]
    class_class_curie: ClassVar[str] = "distopf:BusRecord"
    class_name: ClassVar[str] = "BusRecord"
    class_model_uri: ClassVar[URIRef] = DISTOPF.BusRecord

    id: Union[int, BusRecordId] = None
    name: str = None
    bus_type: Union[str, "BusType"] = None
    v_a: float = None
    v_b: float = None
    v_c: float = None
    v_min: float = None
    v_max: float = None
    phases: str = None
    pl_a: Optional[float] = None
    ql_a: Optional[float] = None
    pl_b: Optional[float] = None
    ql_b: Optional[float] = None
    pl_c: Optional[float] = None
    ql_c: Optional[float] = None
    pl_s1: Optional[float] = None
    ql_s1: Optional[float] = None
    pl_s2: Optional[float] = None
    ql_s2: Optional[float] = None
    pl_s1s2: Optional[float] = None
    ql_s1s2: Optional[float] = None
    cvr_p: Optional[float] = None
    cvr_q: Optional[float] = None
    load_shape: Optional[str] = None
    v_ln_base: Optional[float] = None
    s_base: Optional[float] = None
    primary_phase: Optional[str] = None
    has_gen: Optional[Union[bool, Bool]] = None
    has_load: Optional[Union[bool, Bool]] = None
    has_cap: Optional[Union[bool, Bool]] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None

    def __post_init__(self, *_: str, **kwargs: Any):
        if self._is_empty(self.id):
            self.MissingRequiredField("id")
        if not isinstance(self.id, BusRecordId):
            self.id = BusRecordId(self.id)

        if self._is_empty(self.name):
            self.MissingRequiredField("name")
        if not isinstance(self.name, str):
            self.name = str(self.name)

        if self._is_empty(self.bus_type):
            self.MissingRequiredField("bus_type")
        if not isinstance(self.bus_type, BusType):
            self.bus_type = BusType(self.bus_type)

        if self._is_empty(self.v_a):
            self.MissingRequiredField("v_a")
        if not isinstance(self.v_a, float):
            self.v_a = float(self.v_a)

        if self._is_empty(self.v_b):
            self.MissingRequiredField("v_b")
        if not isinstance(self.v_b, float):
            self.v_b = float(self.v_b)

        if self._is_empty(self.v_c):
            self.MissingRequiredField("v_c")
        if not isinstance(self.v_c, float):
            self.v_c = float(self.v_c)

        if self._is_empty(self.v_min):
            self.MissingRequiredField("v_min")
        if not isinstance(self.v_min, float):
            self.v_min = float(self.v_min)

        if self._is_empty(self.v_max):
            self.MissingRequiredField("v_max")
        if not isinstance(self.v_max, float):
            self.v_max = float(self.v_max)

        if self._is_empty(self.phases):
            self.MissingRequiredField("phases")
        if not isinstance(self.phases, str):
            self.phases = str(self.phases)

        if self.pl_a is not None and not isinstance(self.pl_a, float):
            self.pl_a = float(self.pl_a)

        if self.ql_a is not None and not isinstance(self.ql_a, float):
            self.ql_a = float(self.ql_a)

        if self.pl_b is not None and not isinstance(self.pl_b, float):
            self.pl_b = float(self.pl_b)

        if self.ql_b is not None and not isinstance(self.ql_b, float):
            self.ql_b = float(self.ql_b)

        if self.pl_c is not None and not isinstance(self.pl_c, float):
            self.pl_c = float(self.pl_c)

        if self.ql_c is not None and not isinstance(self.ql_c, float):
            self.ql_c = float(self.ql_c)

        if self.pl_s1 is not None and not isinstance(self.pl_s1, float):
            self.pl_s1 = float(self.pl_s1)

        if self.ql_s1 is not None and not isinstance(self.ql_s1, float):
            self.ql_s1 = float(self.ql_s1)

        if self.pl_s2 is not None and not isinstance(self.pl_s2, float):
            self.pl_s2 = float(self.pl_s2)

        if self.ql_s2 is not None and not isinstance(self.ql_s2, float):
            self.ql_s2 = float(self.ql_s2)

        if self.pl_s1s2 is not None and not isinstance(self.pl_s1s2, float):
            self.pl_s1s2 = float(self.pl_s1s2)

        if self.ql_s1s2 is not None and not isinstance(self.ql_s1s2, float):
            self.ql_s1s2 = float(self.ql_s1s2)

        if self.cvr_p is not None and not isinstance(self.cvr_p, float):
            self.cvr_p = float(self.cvr_p)

        if self.cvr_q is not None and not isinstance(self.cvr_q, float):
            self.cvr_q = float(self.cvr_q)

        if self.load_shape is not None and not isinstance(self.load_shape, str):
            self.load_shape = str(self.load_shape)

        if self.v_ln_base is not None and not isinstance(self.v_ln_base, float):
            self.v_ln_base = float(self.v_ln_base)

        if self.s_base is not None and not isinstance(self.s_base, float):
            self.s_base = float(self.s_base)

        if self.primary_phase is not None and not isinstance(self.primary_phase, str):
            self.primary_phase = str(self.primary_phase)

        if self.has_gen is not None and not isinstance(self.has_gen, Bool):
            self.has_gen = Bool(self.has_gen)

        if self.has_load is not None and not isinstance(self.has_load, Bool):
            self.has_load = Bool(self.has_load)

        if self.has_cap is not None and not isinstance(self.has_cap, Bool):
            self.has_cap = Bool(self.has_cap)

        if self.latitude is not None and not isinstance(self.latitude, float):
            self.latitude = float(self.latitude)

        if self.longitude is not None and not isinstance(self.longitude, float):
            self.longitude = float(self.longitude)

        super().__post_init__(**kwargs)


@dataclass(repr=False)
class BranchRecord(YAMLRoot):
    """
    One branch_data.csv row: a line, switch, transformer, series reactor, triplex line or centre-tap transformer
    between bus fb and bus tb, with its upper-triangle phase impedance in pu on z_base.
    """
    _inherited_slots: ClassVar[list[str]] = []

    class_class_uri: ClassVar[URIRef] = DISTOPF["BranchRecord"]
    class_class_curie: ClassVar[str] = "distopf:BranchRecord"
    class_name: ClassVar[str] = "BranchRecord"
    class_model_uri: ClassVar[URIRef] = DISTOPF.BranchRecord

    name: Union[str, BranchRecordName] = None
    fb: int = None
    tb: int = None
    branch_type: Union[str, "BranchType"] = None
    status: Union[str, "BranchStatus"] = None
    phases: str = None
    from_name: Optional[str] = None
    to_name: Optional[str] = None
    r_aa: Optional[float] = None
    r_ab: Optional[float] = None
    r_ac: Optional[float] = None
    r_bb: Optional[float] = None
    r_bc: Optional[float] = None
    r_cc: Optional[float] = None
    x_aa: Optional[float] = None
    x_ab: Optional[float] = None
    x_ac: Optional[float] = None
    x_bb: Optional[float] = None
    x_bc: Optional[float] = None
    x_cc: Optional[float] = None
    r_s1s1: Optional[float] = None
    r_s1s2: Optional[float] = None
    r_s2s2: Optional[float] = None
    x_s1s1: Optional[float] = None
    x_s1s2: Optional[float] = None
    x_s2s2: Optional[float] = None
    b_a: Optional[float] = None
    b_b: Optional[float] = None
    b_c: Optional[float] = None
    g_sh_a: Optional[float] = None
    g_sh_b: Optional[float] = None
    g_sh_c: Optional[float] = None
    b_sh_a: Optional[float] = None
    b_sh_b: Optional[float] = None
    b_sh_c: Optional[float] = None
    primary_phase: Optional[str] = None
    s_base: Optional[float] = None
    v_ln_base: Optional[float] = None
    z_base: Optional[float] = None
    s_a_max: Optional[float] = None
    s_b_max: Optional[float] = None
    s_c_max: Optional[float] = None
    s_s1_max: Optional[float] = None
    s_s2_max: Optional[float] = None

    def __post_init__(self, *_: str, **kwargs: Any):
        if self._is_empty(self.name):
            self.MissingRequiredField("name")
        if not isinstance(self.name, BranchRecordName):
            self.name = BranchRecordName(self.name)

        if self._is_empty(self.fb):
            self.MissingRequiredField("fb")
        if not isinstance(self.fb, int):
            self.fb = int(self.fb)

        if self._is_empty(self.tb):
            self.MissingRequiredField("tb")
        if not isinstance(self.tb, int):
            self.tb = int(self.tb)

        if self._is_empty(self.branch_type):
            self.MissingRequiredField("branch_type")
        if not isinstance(self.branch_type, BranchType):
            self.branch_type = BranchType(self.branch_type)

        if self._is_empty(self.status):
            self.MissingRequiredField("status")
        if not isinstance(self.status, BranchStatus):
            self.status = BranchStatus(self.status)

        if self._is_empty(self.phases):
            self.MissingRequiredField("phases")
        if not isinstance(self.phases, str):
            self.phases = str(self.phases)

        if self.from_name is not None and not isinstance(self.from_name, str):
            self.from_name = str(self.from_name)

        if self.to_name is not None and not isinstance(self.to_name, str):
            self.to_name = str(self.to_name)

        if self.r_aa is not None and not isinstance(self.r_aa, float):
            self.r_aa = float(self.r_aa)

        if self.r_ab is not None and not isinstance(self.r_ab, float):
            self.r_ab = float(self.r_ab)

        if self.r_ac is not None and not isinstance(self.r_ac, float):
            self.r_ac = float(self.r_ac)

        if self.r_bb is not None and not isinstance(self.r_bb, float):
            self.r_bb = float(self.r_bb)

        if self.r_bc is not None and not isinstance(self.r_bc, float):
            self.r_bc = float(self.r_bc)

        if self.r_cc is not None and not isinstance(self.r_cc, float):
            self.r_cc = float(self.r_cc)

        if self.x_aa is not None and not isinstance(self.x_aa, float):
            self.x_aa = float(self.x_aa)

        if self.x_ab is not None and not isinstance(self.x_ab, float):
            self.x_ab = float(self.x_ab)

        if self.x_ac is not None and not isinstance(self.x_ac, float):
            self.x_ac = float(self.x_ac)

        if self.x_bb is not None and not isinstance(self.x_bb, float):
            self.x_bb = float(self.x_bb)

        if self.x_bc is not None and not isinstance(self.x_bc, float):
            self.x_bc = float(self.x_bc)

        if self.x_cc is not None and not isinstance(self.x_cc, float):
            self.x_cc = float(self.x_cc)

        if self.r_s1s1 is not None and not isinstance(self.r_s1s1, float):
            self.r_s1s1 = float(self.r_s1s1)

        if self.r_s1s2 is not None and not isinstance(self.r_s1s2, float):
            self.r_s1s2 = float(self.r_s1s2)

        if self.r_s2s2 is not None and not isinstance(self.r_s2s2, float):
            self.r_s2s2 = float(self.r_s2s2)

        if self.x_s1s1 is not None and not isinstance(self.x_s1s1, float):
            self.x_s1s1 = float(self.x_s1s1)

        if self.x_s1s2 is not None and not isinstance(self.x_s1s2, float):
            self.x_s1s2 = float(self.x_s1s2)

        if self.x_s2s2 is not None and not isinstance(self.x_s2s2, float):
            self.x_s2s2 = float(self.x_s2s2)

        if self.b_a is not None and not isinstance(self.b_a, float):
            self.b_a = float(self.b_a)

        if self.b_b is not None and not isinstance(self.b_b, float):
            self.b_b = float(self.b_b)

        if self.b_c is not None and not isinstance(self.b_c, float):
            self.b_c = float(self.b_c)

        if self.g_sh_a is not None and not isinstance(self.g_sh_a, float):
            self.g_sh_a = float(self.g_sh_a)

        if self.g_sh_b is not None and not isinstance(self.g_sh_b, float):
            self.g_sh_b = float(self.g_sh_b)

        if self.g_sh_c is not None and not isinstance(self.g_sh_c, float):
            self.g_sh_c = float(self.g_sh_c)

        if self.b_sh_a is not None and not isinstance(self.b_sh_a, float):
            self.b_sh_a = float(self.b_sh_a)

        if self.b_sh_b is not None and not isinstance(self.b_sh_b, float):
            self.b_sh_b = float(self.b_sh_b)

        if self.b_sh_c is not None and not isinstance(self.b_sh_c, float):
            self.b_sh_c = float(self.b_sh_c)

        if self.primary_phase is not None and not isinstance(self.primary_phase, str):
            self.primary_phase = str(self.primary_phase)

        if self.s_base is not None and not isinstance(self.s_base, float):
            self.s_base = float(self.s_base)

        if self.v_ln_base is not None and not isinstance(self.v_ln_base, float):
            self.v_ln_base = float(self.v_ln_base)

        if self.z_base is not None and not isinstance(self.z_base, float):
            self.z_base = float(self.z_base)

        if self.s_a_max is not None and not isinstance(self.s_a_max, float):
            self.s_a_max = float(self.s_a_max)

        if self.s_b_max is not None and not isinstance(self.s_b_max, float):
            self.s_b_max = float(self.s_b_max)

        if self.s_c_max is not None and not isinstance(self.s_c_max, float):
            self.s_c_max = float(self.s_c_max)

        if self.s_s1_max is not None and not isinstance(self.s_s1_max, float):
            self.s_s1_max = float(self.s_s1_max)

        if self.s_s2_max is not None and not isinstance(self.s_s2_max, float):
            self.s_s2_max = float(self.s_s2_max)

        super().__post_init__(**kwargs)


@dataclass(repr=False)
class GeneratorRecord(YAMLRoot):
    """
    One gen_data.csv row: the generators (inverter-based or synchronous) on one bus, summed per phase.
    """
    _inherited_slots: ClassVar[list[str]] = []

    class_class_uri: ClassVar[URIRef] = DISTOPF["GeneratorRecord"]
    class_class_curie: ClassVar[str] = "distopf:GeneratorRecord"
    class_name: ClassVar[str] = "GeneratorRecord"
    class_model_uri: ClassVar[URIRef] = DISTOPF.GeneratorRecord

    id: Union[int, GeneratorRecordId] = None
    name: str = None
    phases: str = None
    p_a: Optional[float] = None
    p_b: Optional[float] = None
    p_c: Optional[float] = None
    q_a: Optional[float] = None
    q_b: Optional[float] = None
    q_c: Optional[float] = None
    s_a_max: Optional[float] = None
    s_b_max: Optional[float] = None
    s_c_max: Optional[float] = None
    p_s1: Optional[float] = None
    p_s2: Optional[float] = None
    q_s1: Optional[float] = None
    q_s2: Optional[float] = None
    s_s1_max: Optional[float] = None
    s_s2_max: Optional[float] = None
    primary_phase: Optional[str] = None
    q_a_max: Optional[float] = None
    q_b_max: Optional[float] = None
    q_c_max: Optional[float] = None
    q_a_min: Optional[float] = None
    q_b_min: Optional[float] = None
    q_c_min: Optional[float] = None
    q_s1_max: Optional[float] = None
    q_s2_max: Optional[float] = None
    q_s1_min: Optional[float] = None
    q_s2_min: Optional[float] = None
    control_variable: Optional[str] = None
    gen_shape: Optional[str] = None

    def __post_init__(self, *_: str, **kwargs: Any):
        if self._is_empty(self.id):
            self.MissingRequiredField("id")
        if not isinstance(self.id, GeneratorRecordId):
            self.id = GeneratorRecordId(self.id)

        if self._is_empty(self.name):
            self.MissingRequiredField("name")
        if not isinstance(self.name, str):
            self.name = str(self.name)

        if self._is_empty(self.phases):
            self.MissingRequiredField("phases")
        if not isinstance(self.phases, str):
            self.phases = str(self.phases)

        if self.p_a is not None and not isinstance(self.p_a, float):
            self.p_a = float(self.p_a)

        if self.p_b is not None and not isinstance(self.p_b, float):
            self.p_b = float(self.p_b)

        if self.p_c is not None and not isinstance(self.p_c, float):
            self.p_c = float(self.p_c)

        if self.q_a is not None and not isinstance(self.q_a, float):
            self.q_a = float(self.q_a)

        if self.q_b is not None and not isinstance(self.q_b, float):
            self.q_b = float(self.q_b)

        if self.q_c is not None and not isinstance(self.q_c, float):
            self.q_c = float(self.q_c)

        if self.s_a_max is not None and not isinstance(self.s_a_max, float):
            self.s_a_max = float(self.s_a_max)

        if self.s_b_max is not None and not isinstance(self.s_b_max, float):
            self.s_b_max = float(self.s_b_max)

        if self.s_c_max is not None and not isinstance(self.s_c_max, float):
            self.s_c_max = float(self.s_c_max)

        if self.p_s1 is not None and not isinstance(self.p_s1, float):
            self.p_s1 = float(self.p_s1)

        if self.p_s2 is not None and not isinstance(self.p_s2, float):
            self.p_s2 = float(self.p_s2)

        if self.q_s1 is not None and not isinstance(self.q_s1, float):
            self.q_s1 = float(self.q_s1)

        if self.q_s2 is not None and not isinstance(self.q_s2, float):
            self.q_s2 = float(self.q_s2)

        if self.s_s1_max is not None and not isinstance(self.s_s1_max, float):
            self.s_s1_max = float(self.s_s1_max)

        if self.s_s2_max is not None and not isinstance(self.s_s2_max, float):
            self.s_s2_max = float(self.s_s2_max)

        if self.primary_phase is not None and not isinstance(self.primary_phase, str):
            self.primary_phase = str(self.primary_phase)

        if self.q_a_max is not None and not isinstance(self.q_a_max, float):
            self.q_a_max = float(self.q_a_max)

        if self.q_b_max is not None and not isinstance(self.q_b_max, float):
            self.q_b_max = float(self.q_b_max)

        if self.q_c_max is not None and not isinstance(self.q_c_max, float):
            self.q_c_max = float(self.q_c_max)

        if self.q_a_min is not None and not isinstance(self.q_a_min, float):
            self.q_a_min = float(self.q_a_min)

        if self.q_b_min is not None and not isinstance(self.q_b_min, float):
            self.q_b_min = float(self.q_b_min)

        if self.q_c_min is not None and not isinstance(self.q_c_min, float):
            self.q_c_min = float(self.q_c_min)

        if self.q_s1_max is not None and not isinstance(self.q_s1_max, float):
            self.q_s1_max = float(self.q_s1_max)

        if self.q_s2_max is not None and not isinstance(self.q_s2_max, float):
            self.q_s2_max = float(self.q_s2_max)

        if self.q_s1_min is not None and not isinstance(self.q_s1_min, float):
            self.q_s1_min = float(self.q_s1_min)

        if self.q_s2_min is not None and not isinstance(self.q_s2_min, float):
            self.q_s2_min = float(self.q_s2_min)

        if self.control_variable is not None and not isinstance(self.control_variable, str):
            self.control_variable = str(self.control_variable)

        if self.gen_shape is not None and not isinstance(self.gen_shape, str):
            self.gen_shape = str(self.gen_shape)

        super().__post_init__(**kwargs)


@dataclass(repr=False)
class BatteryRecord(YAMLRoot):
    """
    One bat_data.csv row: the batteries on one bus, summed.
    """
    _inherited_slots: ClassVar[list[str]] = []

    class_class_uri: ClassVar[URIRef] = DISTOPF["BatteryRecord"]
    class_class_curie: ClassVar[str] = "distopf:BatteryRecord"
    class_name: ClassVar[str] = "BatteryRecord"
    class_model_uri: ClassVar[URIRef] = DISTOPF.BatteryRecord

    id: Union[int, BatteryRecordId] = None
    name: str = None
    s_max: float = None
    phases: str = None
    energy_capacity: float = None
    min_soc: Optional[float] = None
    max_soc: Optional[float] = None
    start_soc: Optional[float] = None
    charge_efficiency: Optional[float] = None
    discharge_efficiency: Optional[float] = None
    annual_cycle_limit: Optional[int] = None
    control_variable: Optional[str] = None
    p: Optional[float] = None
    q: Optional[float] = None
    q_min: Optional[float] = None
    q_max: Optional[float] = None

    def __post_init__(self, *_: str, **kwargs: Any):
        if self._is_empty(self.id):
            self.MissingRequiredField("id")
        if not isinstance(self.id, BatteryRecordId):
            self.id = BatteryRecordId(self.id)

        if self._is_empty(self.name):
            self.MissingRequiredField("name")
        if not isinstance(self.name, str):
            self.name = str(self.name)

        if self._is_empty(self.s_max):
            self.MissingRequiredField("s_max")
        if not isinstance(self.s_max, float):
            self.s_max = float(self.s_max)

        if self._is_empty(self.phases):
            self.MissingRequiredField("phases")
        if not isinstance(self.phases, str):
            self.phases = str(self.phases)

        if self._is_empty(self.energy_capacity):
            self.MissingRequiredField("energy_capacity")
        if not isinstance(self.energy_capacity, float):
            self.energy_capacity = float(self.energy_capacity)

        if self.min_soc is not None and not isinstance(self.min_soc, float):
            self.min_soc = float(self.min_soc)

        if self.max_soc is not None and not isinstance(self.max_soc, float):
            self.max_soc = float(self.max_soc)

        if self.start_soc is not None and not isinstance(self.start_soc, float):
            self.start_soc = float(self.start_soc)

        if self.charge_efficiency is not None and not isinstance(self.charge_efficiency, float):
            self.charge_efficiency = float(self.charge_efficiency)

        if self.discharge_efficiency is not None and not isinstance(self.discharge_efficiency, float):
            self.discharge_efficiency = float(self.discharge_efficiency)

        if self.annual_cycle_limit is not None and not isinstance(self.annual_cycle_limit, int):
            self.annual_cycle_limit = int(self.annual_cycle_limit)

        if self.control_variable is not None and not isinstance(self.control_variable, str):
            self.control_variable = str(self.control_variable)

        if self.p is not None and not isinstance(self.p, float):
            self.p = float(self.p)

        if self.q is not None and not isinstance(self.q, float):
            self.q = float(self.q)

        if self.q_min is not None and not isinstance(self.q_min, float):
            self.q_min = float(self.q_min)

        if self.q_max is not None and not isinstance(self.q_max, float):
            self.q_max = float(self.q_max)

        super().__post_init__(**kwargs)


@dataclass(repr=False)
class CapacitorRecord(YAMLRoot):
    """
    One cap_data.csv row: the shunt capacitors on one bus, summed per phase.
    """
    _inherited_slots: ClassVar[list[str]] = []

    class_class_uri: ClassVar[URIRef] = DISTOPF["CapacitorRecord"]
    class_class_curie: ClassVar[str] = "distopf:CapacitorRecord"
    class_name: ClassVar[str] = "CapacitorRecord"
    class_model_uri: ClassVar[URIRef] = DISTOPF.CapacitorRecord

    id: Union[int, CapacitorRecordId] = None
    name: str = None
    phases: str = None
    q_a: Optional[float] = None
    q_b: Optional[float] = None
    q_c: Optional[float] = None
    q_s1: Optional[float] = None
    q_s2: Optional[float] = None

    def __post_init__(self, *_: str, **kwargs: Any):
        if self._is_empty(self.id):
            self.MissingRequiredField("id")
        if not isinstance(self.id, CapacitorRecordId):
            self.id = CapacitorRecordId(self.id)

        if self._is_empty(self.name):
            self.MissingRequiredField("name")
        if not isinstance(self.name, str):
            self.name = str(self.name)

        if self._is_empty(self.phases):
            self.MissingRequiredField("phases")
        if not isinstance(self.phases, str):
            self.phases = str(self.phases)

        if self.q_a is not None and not isinstance(self.q_a, float):
            self.q_a = float(self.q_a)

        if self.q_b is not None and not isinstance(self.q_b, float):
            self.q_b = float(self.q_b)

        if self.q_c is not None and not isinstance(self.q_c, float):
            self.q_c = float(self.q_c)

        if self.q_s1 is not None and not isinstance(self.q_s1, float):
            self.q_s1 = float(self.q_s1)

        if self.q_s2 is not None and not isinstance(self.q_s2, float):
            self.q_s2 = float(self.q_s2)

        super().__post_init__(**kwargs)


@dataclass(repr=False)
class RegulatorRecord(YAMLRoot):
    """
    One reg_data.csv row: the tap positions of a regulated branch, per phase. The ratio_a..ratio_c columns are derived
    from the taps on read, so they are not written.
    """
    _inherited_slots: ClassVar[list[str]] = []

    class_class_uri: ClassVar[URIRef] = DISTOPF["RegulatorRecord"]
    class_class_curie: ClassVar[str] = "distopf:RegulatorRecord"
    class_name: ClassVar[str] = "RegulatorRecord"
    class_model_uri: ClassVar[URIRef] = DISTOPF.RegulatorRecord

    tb: Union[int, RegulatorRecordTb] = None
    fb: int = None
    phases: str = None
    from_name: Optional[str] = None
    to_name: Optional[str] = None
    tap_a: Optional[int] = None
    tap_b: Optional[int] = None
    tap_c: Optional[int] = None
    ratio_min: Optional[float] = None
    ratio_max: Optional[float] = None
    num_taps: Optional[int] = None

    def __post_init__(self, *_: str, **kwargs: Any):
        if self._is_empty(self.tb):
            self.MissingRequiredField("tb")
        if not isinstance(self.tb, RegulatorRecordTb):
            self.tb = RegulatorRecordTb(self.tb)

        if self._is_empty(self.fb):
            self.MissingRequiredField("fb")
        if not isinstance(self.fb, int):
            self.fb = int(self.fb)

        if self._is_empty(self.phases):
            self.MissingRequiredField("phases")
        if not isinstance(self.phases, str):
            self.phases = str(self.phases)

        if self.from_name is not None and not isinstance(self.from_name, str):
            self.from_name = str(self.from_name)

        if self.to_name is not None and not isinstance(self.to_name, str):
            self.to_name = str(self.to_name)

        if self.tap_a is not None and not isinstance(self.tap_a, int):
            self.tap_a = int(self.tap_a)

        if self.tap_b is not None and not isinstance(self.tap_b, int):
            self.tap_b = int(self.tap_b)

        if self.tap_c is not None and not isinstance(self.tap_c, int):
            self.tap_c = int(self.tap_c)

        if self.ratio_min is not None and not isinstance(self.ratio_min, float):
            self.ratio_min = float(self.ratio_min)

        if self.ratio_max is not None and not isinstance(self.ratio_max, float):
            self.ratio_max = float(self.ratio_max)

        if self.num_taps is not None and not isinstance(self.num_taps, int):
            self.num_taps = int(self.num_taps)

        super().__post_init__(**kwargs)


@dataclass(repr=False)
class ScheduleColumn(YAMLRoot):
    """
    One column of schedules.csv. The file is open-ended (one column per shape, plus a time column), so it is modelled
    by column: the writer puts the columns side by side under a 0-based time column.
    """
    _inherited_slots: ClassVar[list[str]] = []

    class_class_uri: ClassVar[URIRef] = DISTOPF["ScheduleColumn"]
    class_class_curie: ClassVar[str] = "distopf:ScheduleColumn"
    class_name: ClassVar[str] = "ScheduleColumn"
    class_model_uri: ClassVar[URIRef] = DISTOPF.ScheduleColumn

    name: Union[str, ScheduleColumnName] = None
    values: Union[float, list[float]] = None

    def __post_init__(self, *_: str, **kwargs: Any):
        if self._is_empty(self.name):
            self.MissingRequiredField("name")
        if not isinstance(self.name, ScheduleColumnName):
            self.name = ScheduleColumnName(self.name)

        if self._is_empty(self.values):
            self.MissingRequiredField("values")
        if not isinstance(self.values, list):
            self.values = [self.values] if self.values is not None else []
        self.values = [v if isinstance(v, float) else float(v) for v in self.values]

        super().__post_init__(**kwargs)


# Enumerations
class BusType(EnumDefinitionImpl):
    """
    The bus_type column of bus_data.
    """
    SWING = PermissibleValue(
        text="SWING",
        description="The slack bus; v_a..v_c are its voltage setpoint.")
    SWING_FREE = PermissibleValue(
        text="SWING_FREE",
        description="Accepted by the validators as the swing bus.")
    IN = PermissibleValue(
        text="IN",
        description="Accepted by the validators as the swing bus.")
    PQ = PermissibleValue(
        text="PQ",
        description="Load bus.")

    _defn = EnumDefinition(
        name="BusType",
        description="The bus_type column of bus_data.",
    )

class BranchType(EnumDefinitionImpl):
    """
    The type column of branch_data.
    """
    line = PermissibleValue(
        text="line",
        description="Overhead or underground line (cim:ACLineSegment).")
    switch = PermissibleValue(
        text="switch",
        description="Any switch (cim:Switch and its subclasses).")
    transformer = PermissibleValue(
        text="transformer",
        description="Two-winding transformer or voltage regulator (cim:PowerTransformer).")
    reactor = PermissibleValue(
        text="reactor",
        description="Series reactor (cim:SeriesCompensator).")
    triplex_line = PermissibleValue(
        text="triplex_line",
        description="Split-phase secondary line.")
    center_tap_xfmr = PermissibleValue(
        text="center_tap_xfmr",
        description="Centre-tapped single-phase transformer.")

    _defn = EnumDefinition(
        name="BranchType",
        description="The type column of branch_data.",
    )

class BranchStatus(EnumDefinitionImpl):
    """
    The status column of branch_data.
    """
    OPEN = PermissibleValue(
        text="OPEN",
        description="Open; dropped by handle_branch_input.")
    CLOSED = PermissibleValue(
        text="CLOSED",
        description="Closed (any value other than OPEN reads as closed).")

    _defn = EnumDefinition(
        name="BranchStatus",
        description="The status column of branch_data.",
    )

# Slots
class slots:
    pass

slots.busRecord__id = Slot(uri=DISTOPF.id, name="busRecord__id", curie=DISTOPF.curie('id'),
                   model_uri=DISTOPF.busRecord__id, domain=None, range=URIRef)

slots.busRecord__name = Slot(uri=DISTOPF.name, name="busRecord__name", curie=DISTOPF.curie('name'),
                   model_uri=DISTOPF.busRecord__name, domain=None, range=str)

slots.busRecord__pl_a = Slot(uri=DISTOPF.pl_a, name="busRecord__pl_a", curie=DISTOPF.curie('pl_a'),
                   model_uri=DISTOPF.busRecord__pl_a, domain=None, range=Optional[float])

slots.busRecord__ql_a = Slot(uri=DISTOPF.ql_a, name="busRecord__ql_a", curie=DISTOPF.curie('ql_a'),
                   model_uri=DISTOPF.busRecord__ql_a, domain=None, range=Optional[float])

slots.busRecord__pl_b = Slot(uri=DISTOPF.pl_b, name="busRecord__pl_b", curie=DISTOPF.curie('pl_b'),
                   model_uri=DISTOPF.busRecord__pl_b, domain=None, range=Optional[float])

slots.busRecord__ql_b = Slot(uri=DISTOPF.ql_b, name="busRecord__ql_b", curie=DISTOPF.curie('ql_b'),
                   model_uri=DISTOPF.busRecord__ql_b, domain=None, range=Optional[float])

slots.busRecord__pl_c = Slot(uri=DISTOPF.pl_c, name="busRecord__pl_c", curie=DISTOPF.curie('pl_c'),
                   model_uri=DISTOPF.busRecord__pl_c, domain=None, range=Optional[float])

slots.busRecord__ql_c = Slot(uri=DISTOPF.ql_c, name="busRecord__ql_c", curie=DISTOPF.curie('ql_c'),
                   model_uri=DISTOPF.busRecord__ql_c, domain=None, range=Optional[float])

slots.busRecord__pl_s1 = Slot(uri=DISTOPF.pl_s1, name="busRecord__pl_s1", curie=DISTOPF.curie('pl_s1'),
                   model_uri=DISTOPF.busRecord__pl_s1, domain=None, range=Optional[float])

slots.busRecord__ql_s1 = Slot(uri=DISTOPF.ql_s1, name="busRecord__ql_s1", curie=DISTOPF.curie('ql_s1'),
                   model_uri=DISTOPF.busRecord__ql_s1, domain=None, range=Optional[float])

slots.busRecord__pl_s2 = Slot(uri=DISTOPF.pl_s2, name="busRecord__pl_s2", curie=DISTOPF.curie('pl_s2'),
                   model_uri=DISTOPF.busRecord__pl_s2, domain=None, range=Optional[float])

slots.busRecord__ql_s2 = Slot(uri=DISTOPF.ql_s2, name="busRecord__ql_s2", curie=DISTOPF.curie('ql_s2'),
                   model_uri=DISTOPF.busRecord__ql_s2, domain=None, range=Optional[float])

slots.busRecord__pl_s1s2 = Slot(uri=DISTOPF.pl_s1s2, name="busRecord__pl_s1s2", curie=DISTOPF.curie('pl_s1s2'),
                   model_uri=DISTOPF.busRecord__pl_s1s2, domain=None, range=Optional[float])

slots.busRecord__ql_s1s2 = Slot(uri=DISTOPF.ql_s1s2, name="busRecord__ql_s1s2", curie=DISTOPF.curie('ql_s1s2'),
                   model_uri=DISTOPF.busRecord__ql_s1s2, domain=None, range=Optional[float])

slots.busRecord__cvr_p = Slot(uri=DISTOPF.cvr_p, name="busRecord__cvr_p", curie=DISTOPF.curie('cvr_p'),
                   model_uri=DISTOPF.busRecord__cvr_p, domain=None, range=Optional[float])

slots.busRecord__cvr_q = Slot(uri=DISTOPF.cvr_q, name="busRecord__cvr_q", curie=DISTOPF.curie('cvr_q'),
                   model_uri=DISTOPF.busRecord__cvr_q, domain=None, range=Optional[float])

slots.busRecord__load_shape = Slot(uri=DISTOPF.load_shape, name="busRecord__load_shape", curie=DISTOPF.curie('load_shape'),
                   model_uri=DISTOPF.busRecord__load_shape, domain=None, range=Optional[str])

slots.busRecord__bus_type = Slot(uri=DISTOPF.bus_type, name="busRecord__bus_type", curie=DISTOPF.curie('bus_type'),
                   model_uri=DISTOPF.busRecord__bus_type, domain=None, range=Union[str, "BusType"])

slots.busRecord__v_a = Slot(uri=DISTOPF.v_a, name="busRecord__v_a", curie=DISTOPF.curie('v_a'),
                   model_uri=DISTOPF.busRecord__v_a, domain=None, range=float)

slots.busRecord__v_b = Slot(uri=DISTOPF.v_b, name="busRecord__v_b", curie=DISTOPF.curie('v_b'),
                   model_uri=DISTOPF.busRecord__v_b, domain=None, range=float)

slots.busRecord__v_c = Slot(uri=DISTOPF.v_c, name="busRecord__v_c", curie=DISTOPF.curie('v_c'),
                   model_uri=DISTOPF.busRecord__v_c, domain=None, range=float)

slots.busRecord__v_ln_base = Slot(uri=DISTOPF.v_ln_base, name="busRecord__v_ln_base", curie=DISTOPF.curie('v_ln_base'),
                   model_uri=DISTOPF.busRecord__v_ln_base, domain=None, range=Optional[float])

slots.busRecord__s_base = Slot(uri=DISTOPF.s_base, name="busRecord__s_base", curie=DISTOPF.curie('s_base'),
                   model_uri=DISTOPF.busRecord__s_base, domain=None, range=Optional[float])

slots.busRecord__v_min = Slot(uri=DISTOPF.v_min, name="busRecord__v_min", curie=DISTOPF.curie('v_min'),
                   model_uri=DISTOPF.busRecord__v_min, domain=None, range=float)

slots.busRecord__v_max = Slot(uri=DISTOPF.v_max, name="busRecord__v_max", curie=DISTOPF.curie('v_max'),
                   model_uri=DISTOPF.busRecord__v_max, domain=None, range=float)

slots.busRecord__phases = Slot(uri=DISTOPF.phases, name="busRecord__phases", curie=DISTOPF.curie('phases'),
                   model_uri=DISTOPF.busRecord__phases, domain=None, range=str)

slots.busRecord__primary_phase = Slot(uri=DISTOPF.primary_phase, name="busRecord__primary_phase", curie=DISTOPF.curie('primary_phase'),
                   model_uri=DISTOPF.busRecord__primary_phase, domain=None, range=Optional[str])

slots.busRecord__has_gen = Slot(uri=DISTOPF.has_gen, name="busRecord__has_gen", curie=DISTOPF.curie('has_gen'),
                   model_uri=DISTOPF.busRecord__has_gen, domain=None, range=Optional[Union[bool, Bool]])

slots.busRecord__has_load = Slot(uri=DISTOPF.has_load, name="busRecord__has_load", curie=DISTOPF.curie('has_load'),
                   model_uri=DISTOPF.busRecord__has_load, domain=None, range=Optional[Union[bool, Bool]])

slots.busRecord__has_cap = Slot(uri=DISTOPF.has_cap, name="busRecord__has_cap", curie=DISTOPF.curie('has_cap'),
                   model_uri=DISTOPF.busRecord__has_cap, domain=None, range=Optional[Union[bool, Bool]])

slots.busRecord__latitude = Slot(uri=DISTOPF.latitude, name="busRecord__latitude", curie=DISTOPF.curie('latitude'),
                   model_uri=DISTOPF.busRecord__latitude, domain=None, range=Optional[float])

slots.busRecord__longitude = Slot(uri=DISTOPF.longitude, name="busRecord__longitude", curie=DISTOPF.curie('longitude'),
                   model_uri=DISTOPF.busRecord__longitude, domain=None, range=Optional[float])

slots.branchRecord__fb = Slot(uri=DISTOPF.fb, name="branchRecord__fb", curie=DISTOPF.curie('fb'),
                   model_uri=DISTOPF.branchRecord__fb, domain=None, range=int)

slots.branchRecord__tb = Slot(uri=DISTOPF.tb, name="branchRecord__tb", curie=DISTOPF.curie('tb'),
                   model_uri=DISTOPF.branchRecord__tb, domain=None, range=int)

slots.branchRecord__from_name = Slot(uri=DISTOPF.from_name, name="branchRecord__from_name", curie=DISTOPF.curie('from_name'),
                   model_uri=DISTOPF.branchRecord__from_name, domain=None, range=Optional[str])

slots.branchRecord__to_name = Slot(uri=DISTOPF.to_name, name="branchRecord__to_name", curie=DISTOPF.curie('to_name'),
                   model_uri=DISTOPF.branchRecord__to_name, domain=None, range=Optional[str])

slots.branchRecord__r_aa = Slot(uri=DISTOPF.r_aa, name="branchRecord__r_aa", curie=DISTOPF.curie('r_aa'),
                   model_uri=DISTOPF.branchRecord__r_aa, domain=None, range=Optional[float])

slots.branchRecord__r_ab = Slot(uri=DISTOPF.r_ab, name="branchRecord__r_ab", curie=DISTOPF.curie('r_ab'),
                   model_uri=DISTOPF.branchRecord__r_ab, domain=None, range=Optional[float])

slots.branchRecord__r_ac = Slot(uri=DISTOPF.r_ac, name="branchRecord__r_ac", curie=DISTOPF.curie('r_ac'),
                   model_uri=DISTOPF.branchRecord__r_ac, domain=None, range=Optional[float])

slots.branchRecord__r_bb = Slot(uri=DISTOPF.r_bb, name="branchRecord__r_bb", curie=DISTOPF.curie('r_bb'),
                   model_uri=DISTOPF.branchRecord__r_bb, domain=None, range=Optional[float])

slots.branchRecord__r_bc = Slot(uri=DISTOPF.r_bc, name="branchRecord__r_bc", curie=DISTOPF.curie('r_bc'),
                   model_uri=DISTOPF.branchRecord__r_bc, domain=None, range=Optional[float])

slots.branchRecord__r_cc = Slot(uri=DISTOPF.r_cc, name="branchRecord__r_cc", curie=DISTOPF.curie('r_cc'),
                   model_uri=DISTOPF.branchRecord__r_cc, domain=None, range=Optional[float])

slots.branchRecord__x_aa = Slot(uri=DISTOPF.x_aa, name="branchRecord__x_aa", curie=DISTOPF.curie('x_aa'),
                   model_uri=DISTOPF.branchRecord__x_aa, domain=None, range=Optional[float])

slots.branchRecord__x_ab = Slot(uri=DISTOPF.x_ab, name="branchRecord__x_ab", curie=DISTOPF.curie('x_ab'),
                   model_uri=DISTOPF.branchRecord__x_ab, domain=None, range=Optional[float])

slots.branchRecord__x_ac = Slot(uri=DISTOPF.x_ac, name="branchRecord__x_ac", curie=DISTOPF.curie('x_ac'),
                   model_uri=DISTOPF.branchRecord__x_ac, domain=None, range=Optional[float])

slots.branchRecord__x_bb = Slot(uri=DISTOPF.x_bb, name="branchRecord__x_bb", curie=DISTOPF.curie('x_bb'),
                   model_uri=DISTOPF.branchRecord__x_bb, domain=None, range=Optional[float])

slots.branchRecord__x_bc = Slot(uri=DISTOPF.x_bc, name="branchRecord__x_bc", curie=DISTOPF.curie('x_bc'),
                   model_uri=DISTOPF.branchRecord__x_bc, domain=None, range=Optional[float])

slots.branchRecord__x_cc = Slot(uri=DISTOPF.x_cc, name="branchRecord__x_cc", curie=DISTOPF.curie('x_cc'),
                   model_uri=DISTOPF.branchRecord__x_cc, domain=None, range=Optional[float])

slots.branchRecord__r_s1s1 = Slot(uri=DISTOPF.r_s1s1, name="branchRecord__r_s1s1", curie=DISTOPF.curie('r_s1s1'),
                   model_uri=DISTOPF.branchRecord__r_s1s1, domain=None, range=Optional[float])

slots.branchRecord__r_s1s2 = Slot(uri=DISTOPF.r_s1s2, name="branchRecord__r_s1s2", curie=DISTOPF.curie('r_s1s2'),
                   model_uri=DISTOPF.branchRecord__r_s1s2, domain=None, range=Optional[float])

slots.branchRecord__r_s2s2 = Slot(uri=DISTOPF.r_s2s2, name="branchRecord__r_s2s2", curie=DISTOPF.curie('r_s2s2'),
                   model_uri=DISTOPF.branchRecord__r_s2s2, domain=None, range=Optional[float])

slots.branchRecord__x_s1s1 = Slot(uri=DISTOPF.x_s1s1, name="branchRecord__x_s1s1", curie=DISTOPF.curie('x_s1s1'),
                   model_uri=DISTOPF.branchRecord__x_s1s1, domain=None, range=Optional[float])

slots.branchRecord__x_s1s2 = Slot(uri=DISTOPF.x_s1s2, name="branchRecord__x_s1s2", curie=DISTOPF.curie('x_s1s2'),
                   model_uri=DISTOPF.branchRecord__x_s1s2, domain=None, range=Optional[float])

slots.branchRecord__x_s2s2 = Slot(uri=DISTOPF.x_s2s2, name="branchRecord__x_s2s2", curie=DISTOPF.curie('x_s2s2'),
                   model_uri=DISTOPF.branchRecord__x_s2s2, domain=None, range=Optional[float])

slots.branchRecord__b_a = Slot(uri=DISTOPF.b_a, name="branchRecord__b_a", curie=DISTOPF.curie('b_a'),
                   model_uri=DISTOPF.branchRecord__b_a, domain=None, range=Optional[float])

slots.branchRecord__b_b = Slot(uri=DISTOPF.b_b, name="branchRecord__b_b", curie=DISTOPF.curie('b_b'),
                   model_uri=DISTOPF.branchRecord__b_b, domain=None, range=Optional[float])

slots.branchRecord__b_c = Slot(uri=DISTOPF.b_c, name="branchRecord__b_c", curie=DISTOPF.curie('b_c'),
                   model_uri=DISTOPF.branchRecord__b_c, domain=None, range=Optional[float])

slots.branchRecord__g_sh_a = Slot(uri=DISTOPF.g_sh_a, name="branchRecord__g_sh_a", curie=DISTOPF.curie('g_sh_a'),
                   model_uri=DISTOPF.branchRecord__g_sh_a, domain=None, range=Optional[float])

slots.branchRecord__g_sh_b = Slot(uri=DISTOPF.g_sh_b, name="branchRecord__g_sh_b", curie=DISTOPF.curie('g_sh_b'),
                   model_uri=DISTOPF.branchRecord__g_sh_b, domain=None, range=Optional[float])

slots.branchRecord__g_sh_c = Slot(uri=DISTOPF.g_sh_c, name="branchRecord__g_sh_c", curie=DISTOPF.curie('g_sh_c'),
                   model_uri=DISTOPF.branchRecord__g_sh_c, domain=None, range=Optional[float])

slots.branchRecord__b_sh_a = Slot(uri=DISTOPF.b_sh_a, name="branchRecord__b_sh_a", curie=DISTOPF.curie('b_sh_a'),
                   model_uri=DISTOPF.branchRecord__b_sh_a, domain=None, range=Optional[float])

slots.branchRecord__b_sh_b = Slot(uri=DISTOPF.b_sh_b, name="branchRecord__b_sh_b", curie=DISTOPF.curie('b_sh_b'),
                   model_uri=DISTOPF.branchRecord__b_sh_b, domain=None, range=Optional[float])

slots.branchRecord__b_sh_c = Slot(uri=DISTOPF.b_sh_c, name="branchRecord__b_sh_c", curie=DISTOPF.curie('b_sh_c'),
                   model_uri=DISTOPF.branchRecord__b_sh_c, domain=None, range=Optional[float])

slots.branchRecord__primary_phase = Slot(uri=DISTOPF.primary_phase, name="branchRecord__primary_phase", curie=DISTOPF.curie('primary_phase'),
                   model_uri=DISTOPF.branchRecord__primary_phase, domain=None, range=Optional[str])

slots.branchRecord__branch_type = Slot(uri=DISTOPF.branch_type, name="branchRecord__branch_type", curie=DISTOPF.curie('branch_type'),
                   model_uri=DISTOPF.branchRecord__branch_type, domain=None, range=Union[str, "BranchType"])

slots.branchRecord__name = Slot(uri=DISTOPF.name, name="branchRecord__name", curie=DISTOPF.curie('name'),
                   model_uri=DISTOPF.branchRecord__name, domain=None, range=URIRef)

slots.branchRecord__status = Slot(uri=DISTOPF.status, name="branchRecord__status", curie=DISTOPF.curie('status'),
                   model_uri=DISTOPF.branchRecord__status, domain=None, range=Union[str, "BranchStatus"])

slots.branchRecord__s_base = Slot(uri=DISTOPF.s_base, name="branchRecord__s_base", curie=DISTOPF.curie('s_base'),
                   model_uri=DISTOPF.branchRecord__s_base, domain=None, range=Optional[float])

slots.branchRecord__v_ln_base = Slot(uri=DISTOPF.v_ln_base, name="branchRecord__v_ln_base", curie=DISTOPF.curie('v_ln_base'),
                   model_uri=DISTOPF.branchRecord__v_ln_base, domain=None, range=Optional[float])

slots.branchRecord__z_base = Slot(uri=DISTOPF.z_base, name="branchRecord__z_base", curie=DISTOPF.curie('z_base'),
                   model_uri=DISTOPF.branchRecord__z_base, domain=None, range=Optional[float])

slots.branchRecord__phases = Slot(uri=DISTOPF.phases, name="branchRecord__phases", curie=DISTOPF.curie('phases'),
                   model_uri=DISTOPF.branchRecord__phases, domain=None, range=str)

slots.branchRecord__s_a_max = Slot(uri=DISTOPF.s_a_max, name="branchRecord__s_a_max", curie=DISTOPF.curie('s_a_max'),
                   model_uri=DISTOPF.branchRecord__s_a_max, domain=None, range=Optional[float])

slots.branchRecord__s_b_max = Slot(uri=DISTOPF.s_b_max, name="branchRecord__s_b_max", curie=DISTOPF.curie('s_b_max'),
                   model_uri=DISTOPF.branchRecord__s_b_max, domain=None, range=Optional[float])

slots.branchRecord__s_c_max = Slot(uri=DISTOPF.s_c_max, name="branchRecord__s_c_max", curie=DISTOPF.curie('s_c_max'),
                   model_uri=DISTOPF.branchRecord__s_c_max, domain=None, range=Optional[float])

slots.branchRecord__s_s1_max = Slot(uri=DISTOPF.s_s1_max, name="branchRecord__s_s1_max", curie=DISTOPF.curie('s_s1_max'),
                   model_uri=DISTOPF.branchRecord__s_s1_max, domain=None, range=Optional[float])

slots.branchRecord__s_s2_max = Slot(uri=DISTOPF.s_s2_max, name="branchRecord__s_s2_max", curie=DISTOPF.curie('s_s2_max'),
                   model_uri=DISTOPF.branchRecord__s_s2_max, domain=None, range=Optional[float])

slots.generatorRecord__id = Slot(uri=DISTOPF.id, name="generatorRecord__id", curie=DISTOPF.curie('id'),
                   model_uri=DISTOPF.generatorRecord__id, domain=None, range=URIRef)

slots.generatorRecord__name = Slot(uri=DISTOPF.name, name="generatorRecord__name", curie=DISTOPF.curie('name'),
                   model_uri=DISTOPF.generatorRecord__name, domain=None, range=str)

slots.generatorRecord__p_a = Slot(uri=DISTOPF.p_a, name="generatorRecord__p_a", curie=DISTOPF.curie('p_a'),
                   model_uri=DISTOPF.generatorRecord__p_a, domain=None, range=Optional[float])

slots.generatorRecord__p_b = Slot(uri=DISTOPF.p_b, name="generatorRecord__p_b", curie=DISTOPF.curie('p_b'),
                   model_uri=DISTOPF.generatorRecord__p_b, domain=None, range=Optional[float])

slots.generatorRecord__p_c = Slot(uri=DISTOPF.p_c, name="generatorRecord__p_c", curie=DISTOPF.curie('p_c'),
                   model_uri=DISTOPF.generatorRecord__p_c, domain=None, range=Optional[float])

slots.generatorRecord__q_a = Slot(uri=DISTOPF.q_a, name="generatorRecord__q_a", curie=DISTOPF.curie('q_a'),
                   model_uri=DISTOPF.generatorRecord__q_a, domain=None, range=Optional[float])

slots.generatorRecord__q_b = Slot(uri=DISTOPF.q_b, name="generatorRecord__q_b", curie=DISTOPF.curie('q_b'),
                   model_uri=DISTOPF.generatorRecord__q_b, domain=None, range=Optional[float])

slots.generatorRecord__q_c = Slot(uri=DISTOPF.q_c, name="generatorRecord__q_c", curie=DISTOPF.curie('q_c'),
                   model_uri=DISTOPF.generatorRecord__q_c, domain=None, range=Optional[float])

slots.generatorRecord__s_a_max = Slot(uri=DISTOPF.s_a_max, name="generatorRecord__s_a_max", curie=DISTOPF.curie('s_a_max'),
                   model_uri=DISTOPF.generatorRecord__s_a_max, domain=None, range=Optional[float])

slots.generatorRecord__s_b_max = Slot(uri=DISTOPF.s_b_max, name="generatorRecord__s_b_max", curie=DISTOPF.curie('s_b_max'),
                   model_uri=DISTOPF.generatorRecord__s_b_max, domain=None, range=Optional[float])

slots.generatorRecord__s_c_max = Slot(uri=DISTOPF.s_c_max, name="generatorRecord__s_c_max", curie=DISTOPF.curie('s_c_max'),
                   model_uri=DISTOPF.generatorRecord__s_c_max, domain=None, range=Optional[float])

slots.generatorRecord__p_s1 = Slot(uri=DISTOPF.p_s1, name="generatorRecord__p_s1", curie=DISTOPF.curie('p_s1'),
                   model_uri=DISTOPF.generatorRecord__p_s1, domain=None, range=Optional[float])

slots.generatorRecord__p_s2 = Slot(uri=DISTOPF.p_s2, name="generatorRecord__p_s2", curie=DISTOPF.curie('p_s2'),
                   model_uri=DISTOPF.generatorRecord__p_s2, domain=None, range=Optional[float])

slots.generatorRecord__q_s1 = Slot(uri=DISTOPF.q_s1, name="generatorRecord__q_s1", curie=DISTOPF.curie('q_s1'),
                   model_uri=DISTOPF.generatorRecord__q_s1, domain=None, range=Optional[float])

slots.generatorRecord__q_s2 = Slot(uri=DISTOPF.q_s2, name="generatorRecord__q_s2", curie=DISTOPF.curie('q_s2'),
                   model_uri=DISTOPF.generatorRecord__q_s2, domain=None, range=Optional[float])

slots.generatorRecord__s_s1_max = Slot(uri=DISTOPF.s_s1_max, name="generatorRecord__s_s1_max", curie=DISTOPF.curie('s_s1_max'),
                   model_uri=DISTOPF.generatorRecord__s_s1_max, domain=None, range=Optional[float])

slots.generatorRecord__s_s2_max = Slot(uri=DISTOPF.s_s2_max, name="generatorRecord__s_s2_max", curie=DISTOPF.curie('s_s2_max'),
                   model_uri=DISTOPF.generatorRecord__s_s2_max, domain=None, range=Optional[float])

slots.generatorRecord__primary_phase = Slot(uri=DISTOPF.primary_phase, name="generatorRecord__primary_phase", curie=DISTOPF.curie('primary_phase'),
                   model_uri=DISTOPF.generatorRecord__primary_phase, domain=None, range=Optional[str])

slots.generatorRecord__phases = Slot(uri=DISTOPF.phases, name="generatorRecord__phases", curie=DISTOPF.curie('phases'),
                   model_uri=DISTOPF.generatorRecord__phases, domain=None, range=str)

slots.generatorRecord__q_a_max = Slot(uri=DISTOPF.q_a_max, name="generatorRecord__q_a_max", curie=DISTOPF.curie('q_a_max'),
                   model_uri=DISTOPF.generatorRecord__q_a_max, domain=None, range=Optional[float])

slots.generatorRecord__q_b_max = Slot(uri=DISTOPF.q_b_max, name="generatorRecord__q_b_max", curie=DISTOPF.curie('q_b_max'),
                   model_uri=DISTOPF.generatorRecord__q_b_max, domain=None, range=Optional[float])

slots.generatorRecord__q_c_max = Slot(uri=DISTOPF.q_c_max, name="generatorRecord__q_c_max", curie=DISTOPF.curie('q_c_max'),
                   model_uri=DISTOPF.generatorRecord__q_c_max, domain=None, range=Optional[float])

slots.generatorRecord__q_a_min = Slot(uri=DISTOPF.q_a_min, name="generatorRecord__q_a_min", curie=DISTOPF.curie('q_a_min'),
                   model_uri=DISTOPF.generatorRecord__q_a_min, domain=None, range=Optional[float])

slots.generatorRecord__q_b_min = Slot(uri=DISTOPF.q_b_min, name="generatorRecord__q_b_min", curie=DISTOPF.curie('q_b_min'),
                   model_uri=DISTOPF.generatorRecord__q_b_min, domain=None, range=Optional[float])

slots.generatorRecord__q_c_min = Slot(uri=DISTOPF.q_c_min, name="generatorRecord__q_c_min", curie=DISTOPF.curie('q_c_min'),
                   model_uri=DISTOPF.generatorRecord__q_c_min, domain=None, range=Optional[float])

slots.generatorRecord__q_s1_max = Slot(uri=DISTOPF.q_s1_max, name="generatorRecord__q_s1_max", curie=DISTOPF.curie('q_s1_max'),
                   model_uri=DISTOPF.generatorRecord__q_s1_max, domain=None, range=Optional[float])

slots.generatorRecord__q_s2_max = Slot(uri=DISTOPF.q_s2_max, name="generatorRecord__q_s2_max", curie=DISTOPF.curie('q_s2_max'),
                   model_uri=DISTOPF.generatorRecord__q_s2_max, domain=None, range=Optional[float])

slots.generatorRecord__q_s1_min = Slot(uri=DISTOPF.q_s1_min, name="generatorRecord__q_s1_min", curie=DISTOPF.curie('q_s1_min'),
                   model_uri=DISTOPF.generatorRecord__q_s1_min, domain=None, range=Optional[float])

slots.generatorRecord__q_s2_min = Slot(uri=DISTOPF.q_s2_min, name="generatorRecord__q_s2_min", curie=DISTOPF.curie('q_s2_min'),
                   model_uri=DISTOPF.generatorRecord__q_s2_min, domain=None, range=Optional[float])

slots.generatorRecord__control_variable = Slot(uri=DISTOPF.control_variable, name="generatorRecord__control_variable", curie=DISTOPF.curie('control_variable'),
                   model_uri=DISTOPF.generatorRecord__control_variable, domain=None, range=Optional[str])

slots.generatorRecord__gen_shape = Slot(uri=DISTOPF.gen_shape, name="generatorRecord__gen_shape", curie=DISTOPF.curie('gen_shape'),
                   model_uri=DISTOPF.generatorRecord__gen_shape, domain=None, range=Optional[str])

slots.batteryRecord__id = Slot(uri=DISTOPF.id, name="batteryRecord__id", curie=DISTOPF.curie('id'),
                   model_uri=DISTOPF.batteryRecord__id, domain=None, range=URIRef)

slots.batteryRecord__name = Slot(uri=DISTOPF.name, name="batteryRecord__name", curie=DISTOPF.curie('name'),
                   model_uri=DISTOPF.batteryRecord__name, domain=None, range=str)

slots.batteryRecord__s_max = Slot(uri=DISTOPF.s_max, name="batteryRecord__s_max", curie=DISTOPF.curie('s_max'),
                   model_uri=DISTOPF.batteryRecord__s_max, domain=None, range=float)

slots.batteryRecord__phases = Slot(uri=DISTOPF.phases, name="batteryRecord__phases", curie=DISTOPF.curie('phases'),
                   model_uri=DISTOPF.batteryRecord__phases, domain=None, range=str)

slots.batteryRecord__energy_capacity = Slot(uri=DISTOPF.energy_capacity, name="batteryRecord__energy_capacity", curie=DISTOPF.curie('energy_capacity'),
                   model_uri=DISTOPF.batteryRecord__energy_capacity, domain=None, range=float)

slots.batteryRecord__min_soc = Slot(uri=DISTOPF.min_soc, name="batteryRecord__min_soc", curie=DISTOPF.curie('min_soc'),
                   model_uri=DISTOPF.batteryRecord__min_soc, domain=None, range=Optional[float])

slots.batteryRecord__max_soc = Slot(uri=DISTOPF.max_soc, name="batteryRecord__max_soc", curie=DISTOPF.curie('max_soc'),
                   model_uri=DISTOPF.batteryRecord__max_soc, domain=None, range=Optional[float])

slots.batteryRecord__start_soc = Slot(uri=DISTOPF.start_soc, name="batteryRecord__start_soc", curie=DISTOPF.curie('start_soc'),
                   model_uri=DISTOPF.batteryRecord__start_soc, domain=None, range=Optional[float])

slots.batteryRecord__charge_efficiency = Slot(uri=DISTOPF.charge_efficiency, name="batteryRecord__charge_efficiency", curie=DISTOPF.curie('charge_efficiency'),
                   model_uri=DISTOPF.batteryRecord__charge_efficiency, domain=None, range=Optional[float])

slots.batteryRecord__discharge_efficiency = Slot(uri=DISTOPF.discharge_efficiency, name="batteryRecord__discharge_efficiency", curie=DISTOPF.curie('discharge_efficiency'),
                   model_uri=DISTOPF.batteryRecord__discharge_efficiency, domain=None, range=Optional[float])

slots.batteryRecord__annual_cycle_limit = Slot(uri=DISTOPF.annual_cycle_limit, name="batteryRecord__annual_cycle_limit", curie=DISTOPF.curie('annual_cycle_limit'),
                   model_uri=DISTOPF.batteryRecord__annual_cycle_limit, domain=None, range=Optional[int])

slots.batteryRecord__control_variable = Slot(uri=DISTOPF.control_variable, name="batteryRecord__control_variable", curie=DISTOPF.curie('control_variable'),
                   model_uri=DISTOPF.batteryRecord__control_variable, domain=None, range=Optional[str])

slots.batteryRecord__p = Slot(uri=DISTOPF.p, name="batteryRecord__p", curie=DISTOPF.curie('p'),
                   model_uri=DISTOPF.batteryRecord__p, domain=None, range=Optional[float])

slots.batteryRecord__q = Slot(uri=DISTOPF.q, name="batteryRecord__q", curie=DISTOPF.curie('q'),
                   model_uri=DISTOPF.batteryRecord__q, domain=None, range=Optional[float])

slots.batteryRecord__q_min = Slot(uri=DISTOPF.q_min, name="batteryRecord__q_min", curie=DISTOPF.curie('q_min'),
                   model_uri=DISTOPF.batteryRecord__q_min, domain=None, range=Optional[float])

slots.batteryRecord__q_max = Slot(uri=DISTOPF.q_max, name="batteryRecord__q_max", curie=DISTOPF.curie('q_max'),
                   model_uri=DISTOPF.batteryRecord__q_max, domain=None, range=Optional[float])

slots.capacitorRecord__id = Slot(uri=DISTOPF.id, name="capacitorRecord__id", curie=DISTOPF.curie('id'),
                   model_uri=DISTOPF.capacitorRecord__id, domain=None, range=URIRef)

slots.capacitorRecord__name = Slot(uri=DISTOPF.name, name="capacitorRecord__name", curie=DISTOPF.curie('name'),
                   model_uri=DISTOPF.capacitorRecord__name, domain=None, range=str)

slots.capacitorRecord__q_a = Slot(uri=DISTOPF.q_a, name="capacitorRecord__q_a", curie=DISTOPF.curie('q_a'),
                   model_uri=DISTOPF.capacitorRecord__q_a, domain=None, range=Optional[float])

slots.capacitorRecord__q_b = Slot(uri=DISTOPF.q_b, name="capacitorRecord__q_b", curie=DISTOPF.curie('q_b'),
                   model_uri=DISTOPF.capacitorRecord__q_b, domain=None, range=Optional[float])

slots.capacitorRecord__q_c = Slot(uri=DISTOPF.q_c, name="capacitorRecord__q_c", curie=DISTOPF.curie('q_c'),
                   model_uri=DISTOPF.capacitorRecord__q_c, domain=None, range=Optional[float])

slots.capacitorRecord__phases = Slot(uri=DISTOPF.phases, name="capacitorRecord__phases", curie=DISTOPF.curie('phases'),
                   model_uri=DISTOPF.capacitorRecord__phases, domain=None, range=str)

slots.capacitorRecord__q_s1 = Slot(uri=DISTOPF.q_s1, name="capacitorRecord__q_s1", curie=DISTOPF.curie('q_s1'),
                   model_uri=DISTOPF.capacitorRecord__q_s1, domain=None, range=Optional[float])

slots.capacitorRecord__q_s2 = Slot(uri=DISTOPF.q_s2, name="capacitorRecord__q_s2", curie=DISTOPF.curie('q_s2'),
                   model_uri=DISTOPF.capacitorRecord__q_s2, domain=None, range=Optional[float])

slots.regulatorRecord__fb = Slot(uri=DISTOPF.fb, name="regulatorRecord__fb", curie=DISTOPF.curie('fb'),
                   model_uri=DISTOPF.regulatorRecord__fb, domain=None, range=int)

slots.regulatorRecord__tb = Slot(uri=DISTOPF.tb, name="regulatorRecord__tb", curie=DISTOPF.curie('tb'),
                   model_uri=DISTOPF.regulatorRecord__tb, domain=None, range=URIRef)

slots.regulatorRecord__from_name = Slot(uri=DISTOPF.from_name, name="regulatorRecord__from_name", curie=DISTOPF.curie('from_name'),
                   model_uri=DISTOPF.regulatorRecord__from_name, domain=None, range=Optional[str])

slots.regulatorRecord__to_name = Slot(uri=DISTOPF.to_name, name="regulatorRecord__to_name", curie=DISTOPF.curie('to_name'),
                   model_uri=DISTOPF.regulatorRecord__to_name, domain=None, range=Optional[str])

slots.regulatorRecord__tap_a = Slot(uri=DISTOPF.tap_a, name="regulatorRecord__tap_a", curie=DISTOPF.curie('tap_a'),
                   model_uri=DISTOPF.regulatorRecord__tap_a, domain=None, range=Optional[int])

slots.regulatorRecord__tap_b = Slot(uri=DISTOPF.tap_b, name="regulatorRecord__tap_b", curie=DISTOPF.curie('tap_b'),
                   model_uri=DISTOPF.regulatorRecord__tap_b, domain=None, range=Optional[int])

slots.regulatorRecord__tap_c = Slot(uri=DISTOPF.tap_c, name="regulatorRecord__tap_c", curie=DISTOPF.curie('tap_c'),
                   model_uri=DISTOPF.regulatorRecord__tap_c, domain=None, range=Optional[int])

slots.regulatorRecord__phases = Slot(uri=DISTOPF.phases, name="regulatorRecord__phases", curie=DISTOPF.curie('phases'),
                   model_uri=DISTOPF.regulatorRecord__phases, domain=None, range=str)

slots.regulatorRecord__ratio_min = Slot(uri=DISTOPF.ratio_min, name="regulatorRecord__ratio_min", curie=DISTOPF.curie('ratio_min'),
                   model_uri=DISTOPF.regulatorRecord__ratio_min, domain=None, range=Optional[float])

slots.regulatorRecord__ratio_max = Slot(uri=DISTOPF.ratio_max, name="regulatorRecord__ratio_max", curie=DISTOPF.curie('ratio_max'),
                   model_uri=DISTOPF.regulatorRecord__ratio_max, domain=None, range=Optional[float])

slots.regulatorRecord__num_taps = Slot(uri=DISTOPF.num_taps, name="regulatorRecord__num_taps", curie=DISTOPF.curie('num_taps'),
                   model_uri=DISTOPF.regulatorRecord__num_taps, domain=None, range=Optional[int])

slots.scheduleColumn__name = Slot(uri=DISTOPF.name, name="scheduleColumn__name", curie=DISTOPF.curie('name'),
                   model_uri=DISTOPF.scheduleColumn__name, domain=None, range=URIRef)

slots.scheduleColumn__values = Slot(uri=DISTOPF.values, name="scheduleColumn__values", curie=DISTOPF.curie('values'),
                   model_uri=DISTOPF.scheduleColumn__values, domain=None, range=Union[float, list[float]])

