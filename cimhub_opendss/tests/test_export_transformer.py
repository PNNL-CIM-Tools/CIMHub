"""Export atoms: Transformer, XfmrCode, regulators and RegControl (EXPORT_MAPPING.md S6c), checked against the
original deck in the engine."""
from __future__ import annotations

from pathlib import Path

import cimprofiles.cim18.cim18v17 as cim
import opendssdirect as dss
import pytest

from cimhub_core.cimtbl_testing import cim_scope
from cimhub_opendss import DssImporter, DssReader
from cimhub_opendss.exporter.cim_to_dss import DssExporter, cim_to_dss
from cimhub_opendss.schema import opendss_schema as schema

from conftest import compile_deck
from engine_compare import assert_same_engine_state
from export_atoms import assert_matches_dss_golden, bus_names, export_atom, export_network

ATOMS = Path(__file__).parent / "atoms"
#: atom -> elements whose YPrim differs: ct_ab's phase-to-phase primary is written delta (a 1-phase coil's wye and
#: delta differ only in the engine's anti-float), and t2's ppm=0 is untranscribed
CASES = {
    "transformer/inline": {"transformer.ct_ab"},
    "xfmrcode/codes": {"transformer.t2"},
    "regcontrol/regulators": set(),
    "transformer/rated_inline": set(),
    "xfmrcode/rated": set(),
}
REGCONTROL_PROPERTIES = ("transformer", "winding", "vreg", "band", "ptratio", "CTprim", "R", "X", "delay",
                         "tapdelay", "reversible", "revvreg", "revband", "revR", "revX", "PTphase", "revThreshold",
                         "revDelay", "revNeutral", "enabled")
TAP_PROPERTIES = ("taps", "MaxTap", "MinTap", "NumTaps")


@pytest.fixture(autouse=True)
def _cim_scope():
    with cim_scope():
        yield


def _network(atom: str):
    path = ATOMS / f"{atom}.dss"
    return DssImporter(path.stem).to_cim(DssReader(path).read_all())


def _model(network):
    return DssExporter().to_model(network, name_source="name")


def _record(model, native_class, name):
    return next(record for record in model.list_by_class(native_class) if str(record.name).lower() == name)


def _object(network, cim_class, mrid):
    return next(obj for obj in network.graph[cim_class].values() if obj.mRID == mrid)


@pytest.mark.parametrize("case", CASES)
def test_export_matches_the_original_in_the_engine(case, tmp_path):
    atom = ATOMS / f"{case}.dss"
    written = export_atom(atom, tmp_path, name_source="name")
    assert_same_engine_state(atom, written, yprim_differs=frozenset(CASES[case]))


@pytest.mark.parametrize("case", CASES)
def test_export_under_mrid_and_uri_solves_the_same(case, tmp_path):
    atom = ATOMS / f"{case}.dss"
    for name_source in ("mrid", "uri"):
        written, network = export_network(atom, tmp_path, name_source=name_source)
        assert_same_engine_state(atom, written, by_element=False, bus_names=bus_names(network, name_source))


@pytest.mark.parametrize("case", CASES)
def test_export_matches_golden(case, tmp_path):
    atom = ATOMS / f"{case}.dss"
    written = export_atom(atom, tmp_path, name_source="mrid")
    assert_matches_dss_golden(written, atom.parent / "export" / f"{atom.stem}.dss")


@pytest.mark.parametrize(("case", "element"), [("transformer/rated_inline", "Transformer.b13552-1a"),
                                               ("xfmrcode/rated", "XfmrCode.sub")])
def test_ratings_and_dc_resistance_match_the_engine(case, element, tmp_path):
    """The exported Seasons, Ratings and each winding's RdcOhms are what the engine read from the original."""
    atom = ATOMS / f"{case}.dss"
    written = export_atom(atom, tmp_path, name_source="name")
    assert _rating_properties(written, element) == _rating_properties(atom, element)


def _rating_properties(path, element: str) -> dict:
    compile_deck(path)
    values = {}
    for prop in ("Seasons", "Ratings"):
        dss.Text.Command(f"? {element}.{prop}")
        values[prop] = dss.Text.Result()
    for winding in (1, 2):
        dss.Text.Command(f"{element}.wdg={winding}")
        dss.Text.Command(f"? {element}.RdcOhms")
        values[f"RdcOhms {winding}"] = float(dss.Text.Result())
    return values


# regulators ----------------------------------------------------------------------------------------------------


def _properties(path: Path, element: str, properties) -> dict[str, object]:
    """The engine's ``properties`` of ``element``, as floats where they are numbers."""
    compile_deck(path)
    dss.Circuit.SetActiveElement(element)
    values = {}
    for name in properties:
        text = dss.Properties.Value(name).strip().lower()
        try:
            values[name] = float(text)
        except ValueError:
            values[name] = text
    return values


@pytest.mark.parametrize("name", ["reg1", "vr_ll", "gang", "coded", "ltc"])
def test_regulator_settings_match_the_engine(name, tmp_path):
    atom = ATOMS / "regcontrol" / "regulators.dss"
    written = export_atom(atom, tmp_path, name_source="name")
    for element, properties in ((f"RegControl.{name}", REGCONTROL_PROPERTIES), (f"Transformer.{name}", TAP_PROPERTIES)):
        expected, actual = _properties(atom, element, properties), _properties(written, element, properties)
        for slot, value in expected.items():
            assert actual[slot] == (value if isinstance(value, str) else pytest.approx(value, rel=1e-9)), \
                f"{element}.{slot}"


def test_regulator_resistance_is_the_mesh_r_halved():
    transformer = _record(_model(_network("regcontrol/regulators")), schema.Transformer, "reg1")
    # %LoadLoss=0.01 in the deck: r = %R1 + %R2 on the mesh (DSS-13)
    assert (transformer.pct_Rs, transformer.taps) == ([0.005, 0.005], [1.0, 1.0625])


def test_auto_transformer_kvas_a_rounding_error_apart_are_one():
    network = _network("regcontrol/regulators")
    _object(network, cim.AutoTransformerEnd, "xf_reg1_2").ratedS = cim.ApparentPower(1666.0 * (1 + 1e-12), "kVA")
    assert _record(_model(network), schema.Transformer, "reg1").pct_Rs == [0.005, 0.005]


def test_regcontrol_without_pt_ratio_raises():
    network = _network("regcontrol/regulators")
    control = _object(network, cim.TapChangerControl, "rc_reg1")
    tap = _object(network, cim.RatioTapChanger, "rc_reg1_tap")
    control.ptRatio = tap.ptRatio = None
    with pytest.raises(ValueError, match="ptRatio is unset"):
        _model(network)


@pytest.mark.parametrize("ratio", [0.0, -20.0])
def test_regcontrol_with_a_pt_ratio_of_zero_or_less_raises(ratio):
    network = _network("regcontrol/regulators")
    control = _object(network, cim.TapChangerControl, "rc_reg1")
    tap = _object(network, cim.RatioTapChanger, "rc_reg1_tap")
    control.ptRatio = tap.ptRatio = ratio
    with pytest.raises(ValueError, match=f"ptRatio {ratio}; vreg is on the PT secondary, through a positive ratio"):
        _model(network)


def test_disabled_regcontrol_without_target_raises():
    """The getter lets a disabled control go without a target, but its RegControl still writes vreg."""
    network = _network("regcontrol/regulators")
    control = _object(network, cim.TapChangerControl, "rc_reg1")
    control.targetValue, control.enabled = None, False
    with pytest.raises(ValueError, match="targetValue is unset; a RegControl needs vreg"):
        _model(network)


@pytest.mark.parametrize("end", [None, cim.TransformerTankEnd(mRID="tank_end")], ids=["none", "tank end"])
def test_tap_on_another_kind_of_end_raises(end):
    network = _network("regcontrol/regulators")
    _object(network, cim.RatioTapChanger, "rc_reg1_tap").TransformerEnd = end
    with pytest.raises(ValueError, match="RatioTapChanger 'rc_reg1_tap': its end .* is not a PowerTransformerEnd or "
                                         "an AutoTransformerEnd"):
        _model(network)


#: A regulator feeding a load 2 km away: a RegControl sensing at ``far`` holds it in band (no deck in the sweep sets
#: ``bus=`` or ``vlimit``, so the importer raises on both and the tests set them on the CIM)
REMOTE_DECK = """Clear
New Circuit.remote basekv=12.47 bus1=sourcebus pu=1.0 MVAsc3=20000 MVAsc1=21000
New Transformer.reg phases=1 buses=[sourcebus.1 rg.1] kVs=[7.2 7.2] kVAs=[1666 1666] XHL=0.01 %LoadLoss=0.01
New RegControl.reg transformer=reg winding=2 vreg=122 band=2 ptratio=60
New Line.feeder phases=1 bus1=rg.1 bus2=far.1 r1=0.5 x1=1.0 r0=1.0 x0=3.0 c1=0 c0=0 length=2 units=km
New Load.far phases=1 bus1=far.1 kV=7.2 kW=1500 kvar=600 model=1
Set voltagebases=[12.47]
Calcvoltagebases
"""


def _remote_network(tmp_path: Path):
    """``(deck, network)``: ``REMOTE_DECK`` imported, before any remote sensing or limit is set."""
    path = tmp_path / "remote.dss"
    path.write_text(REMOTE_DECK, encoding="utf-8")
    return path, DssImporter(path.stem).to_cim(DssReader(path).read_all())


def _sense_at_far(network) -> cim.TapChangerControl:
    """Move the control's Terminal to the line's end at ``far``, as GDM's remote ``controlled_bus`` does."""
    control = _object(network, cim.TapChangerControl, "rc_reg")
    control.Terminal = _object(network, cim.Terminal, "ln_feeder_T2")
    return control


def _solved_state(path: Path, edit: str = "") -> dict[str, float]:
    """The regulator's tap and the node voltages, solved with the controls on."""
    compile_deck(path)
    if edit:
        dss.Text.Command(edit)
    dss.Solution.Solve()
    assert dss.Solution.Converged(), path
    dss.Circuit.SetActiveElement("Transformer.reg")
    state = {"tap": float(dss.Properties.Value("taps").strip("[] ,").split(",")[-1])}
    magnitudes = dss.Circuit.AllBusMagPu()
    state.update(zip((name.lower() for name in dss.Circuit.AllNodeNames()), magnitudes))
    return state


def test_remote_sensing_writes_the_terminals_node_and_phase(tmp_path):
    _, network = _remote_network(tmp_path)
    _sense_at_far(network)
    record = _record(_model(network), schema.Regcontrol, "reg")
    # winding stays the tapped end; PTphase is the engine's "ignored for regulated bus", so it is not written
    assert (record.bus, record.winding, record.PTphase) == ("far.1", 2, None)


def test_remote_sensing_and_vlimit_solve_as_the_deck_with_them(tmp_path):
    """The exported deck taps as the original with ``bus=far.1 vlimit=130`` does: far in band, the regulator's own
    side under its limit (a binding vlimit hunts in the engine until its control iterations run out)."""
    deck, network = _remote_network(tmp_path)
    control = _sense_at_far(network)
    control.maxLimitVoltage = cim.Voltage(130.0 * 60.0, "V")
    written = tmp_path / "written" / "remote.dss"
    cim_to_dss(network, written, name_source="name")
    expected = _solved_state(deck, "Edit RegControl.reg bus=far.1 vlimit=130")
    actual = _solved_state(written)
    assert actual == pytest.approx(expected, rel=1e-9)
    assert expected["tap"] != _solved_state(deck)["tap"]  # sensing at far moves the tap
    assert abs(actual["far.1"] * 7200.0 / 60.0 - 122.0) <= 1.0  # far is in band
    for slot, value in (("bus", "far.1"), ("vlimit", 130.0)):
        compile_deck(written)
        dss.Circuit.SetActiveElement("RegControl.reg")
        found = dss.Properties.Value(slot).strip().lower()
        assert (found if isinstance(value, str) else float(found)) == value, slot


def test_max_limit_voltage_is_vlimit_on_the_pt_secondary():
    network = _network("regcontrol/regulators")
    _object(network, cim.TapChangerControl, "rc_reg1").maxLimitVoltage = cim.Voltage(7800.0, "V")
    assert _record(_model(network), schema.Regcontrol, "reg1").vlimit == pytest.approx(130.0)
    assert _record(_model(network), schema.Regcontrol, "gang").vlimit is None


def test_min_limit_voltage_raises():
    network = _network("regcontrol/regulators")
    _object(network, cim.TapChangerControl, "rc_reg1").minLimitVoltage = cim.Voltage(6600.0, "V")
    with pytest.raises(ValueError, match="minLimitVoltage is not mapped: a RegControl's vlimit is an upper limit "
                                         "only"):
        _model(network)


def test_remote_sensing_with_line_drop_raises():
    """The engine skips line drop compensation on a regulated bus, so R and X would be written and ignored."""
    network = _network("regcontrol/regulators")
    control = _object(network, cim.TapChangerControl, "rc_reg1")
    control.Terminal = _object(network, cim.TapChangerControl, "rc_gang").Terminal
    with pytest.raises(ValueError, match=r"senses at Terminal .* with a line drop \['R', 'X'\]; the engine ignores "
                                         r"it on a regulated bus"):
        _model(network)


@pytest.mark.parametrize("phase, message", [
    (None, "monitoredPhase is unset; a RegControl bus= samples one node"),
    (cim.PhaseCode.B, r"monitoredPhase \['B'\] is not one of its monitored conductors \['A'\]"),
])
def test_remote_sensing_without_one_phase_of_the_terminal_raises(tmp_path, phase, message):
    _, network = _remote_network(tmp_path)
    _sense_at_far(network).monitoredPhase = phase
    with pytest.raises(ValueError, match=message):
        _model(network)


def test_remote_sensing_at_another_voltage_base_raises():
    """CIM holds one ptRatio; the engine's remotePTratio would differ from ptratio across a transformer."""
    network = _network("regcontrol/regulators")
    control = _object(network, cim.TapChangerControl, "rc_gang")
    control.Terminal = _object(network, cim.Terminal, "xf_ltc_T1")  # sourcebus, 115 kV
    control.monitoredPhase = cim.PhaseCode.A
    with pytest.raises(ValueError, match="senses at Terminal 'xf_ltc_T1' on a 115.0 kV base, its tap's end on "
                                         "12.47 kV; RemotePTRatio is not mapped"):
        _model(network)


def test_remote_sensing_on_a_delta_winding_raises():
    network = _network("regcontrol/regulators")
    control = _object(network, cim.TapChangerControl, "rc_vr_ll")
    control.Terminal = _object(network, cim.TapChangerControl, "rc_gang").Terminal
    control.lineDropR = control.lineDropX = None
    with pytest.raises(ValueError, match="senses at Terminal .* from a delta winding"):
        _model(network)


def test_line_drop_without_ct_rating_raises():
    network = _network("regcontrol/regulators")
    _object(network, cim.RatioTapChanger, "rc_reg1_tap").ctRating = None
    with pytest.raises(ValueError, match=r"a line drop \['R', 'X'\] needs the tap's ctRating"):
        _model(network)


def test_zero_line_drop_is_unset_as_the_engine_default():
    """R, X, revR and revX of 0 are their dss_defaults values, so they count as unset (decision 14): no ctRating
    is needed and nothing is written."""
    network = _network("regcontrol/regulators")
    control = _object(network, cim.TapChangerControl, "rc_reg1")
    control.lineDropR, control.lineDropX = cim.Resistance(0.0, "ohm"), cim.Reactance(0.0, "ohm")
    _object(network, cim.RatioTapChanger, "rc_reg1_tap").ctRating = None
    record = _record(_model(network), schema.Regcontrol, "reg1")
    assert (record.R, record.X, record.revR, record.revX) == (None, None, None, None)


def test_regcontrol_in_another_mode_raises():
    network = _network("regcontrol/regulators")
    _object(network, cim.TapChangerControl, "rc_ltc").mode = cim.RegulatingControlModeKind.currentFlow
    with pytest.raises(ValueError, match="mode currentFlow; a RegControl regulates voltage"):
        _model(network)


# transformers --------------------------------------------------------------------------------------------------


def test_neutral_through_an_impedance_is_on_node_4():
    transformer = _record(_model(_network("transformer/inline")), schema.Transformer, "sub3")
    assert transformer.buses[1].endswith(".1.2.3.4")
    assert (transformer.wdg, transformer.Rneut, transformer.Xneut) == (2, 0.0, pytest.approx(0.4))


def test_ungrounded_wye_is_on_node_4_without_rneut():
    transformer = _record(_model(_network("transformer/inline")), schema.Transformer, "ug")
    assert transformer.buses == ["634.1.2.3", "ug.1.2.3.4"] and transformer.Rneut is None


def test_neutral_impedance_on_an_ungrounded_winding_raises():
    """The engine grounds a wye's neutral through Rneut (0.90 pu where it floats at 0 without), so an ungrounded
    winding's rground/xground has no DSS home."""
    network = _network("transformer/inline")
    _object(network, cim.PowerTransformerEnd, "xf_sub3_2").grounded = False
    with pytest.raises(ValueError, match="winding 2 has rground/xground but grounded False; DSS's Rneut grounds"):
        _model(network)


def test_two_neutral_impedances_raise():
    network = _network("transformer/inline")
    end = _object(network, cim.PowerTransformerEnd, "xf_sub3_3")
    end.rground = cim.Resistance(1.0)
    with pytest.raises(ValueError, match=r"a neutral impedance on windings \[2, 3\]"):
        _model(network)


def test_center_tap_half_is_written_at_the_can_kva():
    transformer = _record(_model(_network("transformer/inline")), schema.Transformer, "ct_bn")
    assert (transformer.kVAs, transformer.buses) == ([25.0] * 3, ["650.2.0", "house2.1.0", "house2.0.2"])


@pytest.mark.parametrize("kva", [0.0, -500.0])
def test_winding_rating_of_zero_or_less_raises(kva):
    """%R is on each winding's own kVA over winding 1's: a 0 divides by zero, a negative one flips the sign. The
    transformer getter checks it."""
    network = _network("transformer/inline")
    _object(network, cim.PowerTransformerEnd, "xf_xfm1_1").ratedS = cim.ApparentPower(kva, "kVA")
    with pytest.raises(ValueError, match=r"PowerTransformerEnd 'xf_xfm1_1': ratedS -?[\d.]+ VA; a winding's rating "
                                         r"is positive"):
        _model(network)


def test_mesh_resistance_raises():
    network = _network("transformer/inline")
    [mesh] = _object(network, cim.PowerTransformerEnd, "xf_xfm1_1").FromMeshImpedance
    mesh.r = cim.PerCent(0.1)
    with pytest.raises(ValueError, match=r"a mesh r between windings \[\(1, 2\)\]"):
        _model(network)


def test_several_tanks_are_one_transformer_each_named_by_the_tank():
    network = _network("transformer/inline")
    transformer = _object(network, cim.PowerTransformer, "xf_ct_bn")
    [tank] = transformer.TransformerTanks
    tank.name = "ct_bn_a"  # the importer names no tank: a one-tank transformer goes by its own name
    second = cim.TransformerTank(mRID="tank_b", name="ct_bn_b", PowerTransformer=transformer,
                                 TransformerWindings=list(tank.TransformerWindings))
    transformer.TransformerTanks.append(second)
    names = {str(record.name) for record in _model(network).list_by_class(schema.Transformer)}
    assert {"ct_bn_a", "ct_bn_b"} <= names and "ct_bn" not in names


# XfmrCode ------------------------------------------------------------------------------------------------------


def test_tank_end_coil_keeps_its_direction():
    """T3: yydc's delta tertiary runs C -> A (tert.3.1); the bank's voltages move 1.6 kV if it is reversed."""
    transformer = _record(_model(_network("xfmrcode/codes")), schema.Transformer, "yydc")
    assert (transformer.XfmrCode, transformer.buses) == ("yyd", ["feeder.3.0", "low.3.0", "tert.3.1"])


def test_instances_name_their_code_and_hold_only_buses():
    transformer = _record(_model(_network("xfmrcode/codes")), schema.Transformer, "t1")
    assert (transformer.XfmrCode, transformer.phases, transformer.kVs) == ("ct25", None, [])


def test_unused_configuration_is_skipped_and_logged(caplog):
    """A feeder package carries its utility's whole catalogue (T5): a template no unit uses gets no XfmrCode."""
    network = _network("xfmrcode/codes")
    network.add_to_graph(cim.TransformerTankConfiguration(mRID="xc_spare", name="spare"))
    with caplog.at_level("WARNING"):
        codes = {str(code.name) for code in _model(network).list_by_class(schema.Xfmrcode)}
    assert "spare" not in codes and "ct25" in codes
    assert "TransformerTankConfigurations ['xc_spare']: no unit uses them" in caplog.text


def test_balanced_magnetizing_branch_is_negative_b_in_cim(tmp_path):
    """%imag is DSS's positive magnetizing current; CIM's end b is the imaginary part of g + jb, so an inductive core
    is negative (export-getters semantic rule 5a), and the export writes the positive %imag back."""
    inline = (ATOMS / "transformer" / "inline.dss").read_text()
    xfm1 = "New Transformer.XFM1  Phases=3   Windings=2  XHL=2"
    assert inline.count(xfm1) == 1
    deck = inline.replace(xfm1, xfm1 + " %imag=1 %noloadloss=0.4")
    path = tmp_path / "inline.dss"
    path.write_text(deck)
    network = DssImporter(path.stem).to_cim(DssReader(path).read_all())
    end = _object(network, cim.PowerTransformerEnd, "xf_xfm1_1")
    z_base = 4160**2 / 500e3
    assert float(end.b.to("S")) == pytest.approx(-0.01 / z_base)
    assert float(end.g.to("S")) == pytest.approx(0.004 / z_base)
    record = _record(_model(network), schema.Transformer, "xfm1")
    assert (record.pct_imag, record.pct_noloadloss) == (pytest.approx(1.0), pytest.approx(0.4))
