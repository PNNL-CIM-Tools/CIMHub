"""Cross-format: DSS import -> CIM -> GDM export (cimhub_gdm EXPORT_PLAN.md section 4, X5), on DSS-origin CIM that the
GDM importer never writes. Two checks per deck:

- **Fixed point.** The CIM that ``gdm_to_cim`` makes of the export, exported and imported again, is unchanged
  (``diff_models``): export(import(export(cim))) is export(cim) on everything the GDM import keeps.
- **Engine.** ditto's OpenDSS writer, then the engine, against OpenDSS's own solution of the deck. Both solve one
  frozen state: controls off, every regulator at the tap that OpenDSS's controlled solve of the deck reaches, written
  into CIM's step before the export. Controlled solves would differ: ditto writes a RegControl's ``controlled_bus``
  as ``Bus=``, and with a bus given OpenDSS ignores line drop compensation.

Node voltage magnitudes are compared relative, in volts (ditto writes its own voltage bases). ``ORIGINAL_EDITS``
remove from the oracle what GDM or ditto 0.1.8 can't carry, and each deck's tolerance names what is left.
"""
from __future__ import annotations

from pathlib import Path

import cimprofiles.cim18.cim18v17 as cim
import opendssdirect as dss
import pytest
from cimtables.diff import diff_models
from cimtables.graph_write import get_qty

from cimhub_core.cimtbl_testing import cim_scope
from cimhub_gdm import GdmExporter, gdm_to_cim
from cimhub_opendss import DssImporter, DssReader

writer = pytest.importorskip("ditto.writers.opendss.write")
dss.Basic.AllowChangeDir(False)

DECKS = Path(__file__).parents[2] / "cimhub_opendss" / "tests" / "decks" / "IEEE"

#: deck -> the worst relative node voltage difference allowed, and why (cimhub_gdm EXPORT_MAPPING.md, fills)
TOLERANCE = {
    "IEEE13_original/IEEE13Nodeckt.dss": (5e-4, "the 1 mOhm switch fill on 671692; measured 1.4e-4"),
    "IEEE13_CDPSM/IEEE13_CDPSM.dss": (2e-3, "the 1 mOhm switch fill on the breaker, recloser and fuse that carry the "
                                            "feeder; measured 8e-4"),
    "IEEE123/IEEE123Master.dss": (1e-4, "every regulator frozen at the original's taps, the gang reg1a one unit; "
                                        "measured 3.5e-5"),
}

#: deck -> the oracle's edits after Compile, each a loss the export can't avoid
ORIGINAL_EDITS = {
    "IEEE13_CDPSM/IEEE13_CDPSM.dss": [
        "Transformer.sub3.wdg=2 Xneut=0",  # GDM's WindingEquipment has no neutral impedance: 650.4 is not exported
        "BatchEdit Storage..* enabled=no",  # ditto 0.1.8 has no battery writer
    ],
}
#: deck -> the original's nodes the export does not have
NOT_EXPORTED = {"IEEE13_CDPSM/IEEE13_CDPSM.dss": {"650.4"}}
#: decks the GDM export does not take yet, and why
NOT_YET = {
    "IEEE37/ieee37.dss": "single-phase regulators connected line to line (EXPORT_PLAN.md, regulator forms)",
    "IEEE13_assets/IEEE13_Assets.dss": "a tape-shield cable: GDM has no class for one",
}


def solved_taps(deck: Path) -> dict[tuple[str, int], float]:
    """Each winding's tap after OpenDSS's own controlled solve of the deck: ``{(transformer, winding): tap}``."""
    dss.Text.Command("Clear")
    dss.Text.Command(f"Compile [{deck}]")
    dss.Solution.Solve()
    assert dss.Solution.Converged(), deck
    taps = {}
    for name in dss.Transformers.AllNames():
        dss.Transformers.Name(name)
        for winding in range(1, dss.Transformers.NumWindings() + 1):
            dss.Transformers.Wdg(winding)
            taps[(name.lower(), winding)] = dss.Transformers.Tap()
    return taps


def export(deck: Path, taps: dict[tuple[str, int], float]):
    """The deck's CIM with each regulated winding at ``taps``, and its GDM export."""
    with cim_scope():
        network = DssImporter(deck.stem).to_cim(DssReader(deck).read_all())
        for tap in network.graph.get(cim.RatioTapChanger, {}).values():
            end = tap.TransformerEnd
            owner = end.PowerTransformer if isinstance(end, cim.PowerTransformerEnd) else end.AutoTransformer
            increment = get_qty(tap, "stepVoltageIncrement", "percent")
            tap.step = tap.neutralStep + round((taps[(owner.name.lower(), end.endNumber)] - 1) * 100 / increment)
        return GdmExporter().to_model(network, name_source="name")


def node_volts(commands: list[str], taps: dict[tuple[str, int], float]) -> dict[str, float]:
    """Run ``commands``, freeze controls and taps, solve; each node's voltage magnitude in V."""
    dss.Text.Command("Clear")
    for command in commands:
        dss.Text.Command(command)
    dss.Text.Command("Set controlmode=off")
    for (name, winding), tap in taps.items():
        dss.Text.Command(f"Transformer.{name}.wdg={winding} tap={tap}")
    dss.Solution.Solve()
    assert dss.Solution.Converged(), commands[0]
    return dict(zip((node.lower() for node in dss.Circuit.AllNodeNames()), dss.Circuit.AllBusVMag()))


def renamed_by_design(line: str) -> bool:
    """A difference in an unnamed inverter's identity alone. The DSS importer names no InverterInfo, and the GDM
    importer gives an unnamed object a new mRID rehashed from its uuid on every pass (cimhub_gdm OPEN_DECISIONS 10)."""
    return (line.startswith(("GenerationInverterInfo ", "StorageInverterInfo "))
            or (line.startswith("PowerElectronicsConnection ") and ".AssetDatasheet: expected " in line))


@pytest.mark.parametrize("relative", sorted(TOLERANCE))
def test_the_gdm_import_of_the_export_is_a_fixed_point(relative):
    deck = (DECKS / relative).resolve()
    system = export(deck, solved_taps(deck))
    with cim_scope():
        imported = gdm_to_cim(system)
        again = gdm_to_cim(GdmExporter().to_model(imported, name_source="name", system_name=system.name))
        assert [line for line in diff_models(imported, again) if not renamed_by_design(line)] == []


@pytest.mark.parametrize("relative", sorted(TOLERANCE))
def test_the_gdm_export_solves_as_opendss(relative, tmp_path):
    deck = (DECKS / relative).resolve()
    taps = solved_taps(deck)
    writer.Writer(export(deck, taps)).write(tmp_path, separate_substations=False, separate_feeders=False)
    original = node_volts([f"Compile [{deck}]", *ORIGINAL_EDITS.get(relative, [])], taps)
    exported = node_volts([f'redirect "{tmp_path / "Master.dss"}"'], taps)
    assert original.keys() - exported.keys() == NOT_EXPORTED.get(relative, set())
    assert exported.keys() <= original.keys()
    worst, where = max((abs(exported[node] - volts) / volts, node) for node, volts in original.items()
                       if node in exported)
    tolerance, why = TOLERANCE[relative]
    assert worst < tolerance, f"{relative}: {where} differs by {worst:.2e} (allowed {tolerance:.0e}: {why})"


@pytest.mark.parametrize("relative", sorted(NOT_YET))
def test_the_gdm_export_raises_where_it_has_no_form_yet(relative):
    deck = (DECKS / relative).resolve()
    with cim_scope(), pytest.raises(ValueError):
        GdmExporter().to_model(DssImporter(deck.stem).to_cim(DssReader(deck).read_all()), name_source="name")
