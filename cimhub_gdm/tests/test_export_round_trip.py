"""Export every importer golden and import it again: the same golden (EXPORT_PLAN.md §4, the CIM fixed point).

The golden is loaded from its ``.cimtbl``, not built, so the exporter can only see what CIM holds. Names come from
the CIM ``name``, so the reimport compiles the same mRIDs. Every family is exported (X4 done); a golden that cannot
come back whole lists its differences.
"""

import re

import cimtables
import gdm_atoms
import pytest
from cimtables.diff import diff_models

from cimhub_gdm import GdmExporter, gdm_to_cim

#: The regulator catalogs' TransformerTankConfigurations, which no VoltageRegulator links (cim18v17 has no
#: AutoTransformer configuration), are rebuilt from the exported per-unit equipment: its rating per unit (reg3's
#: 5000 kVA bank is 1666.67 kVA a unit; the gang regg keeps its 5000 kVA) and its loss: the export writes
#: pct_full_load_loss as the unit's mesh r, the windings' r in series, where the catalogs have 0
#: (EXPORT_MAPPING.md#regulators).
CIM_DIFFERENCES = {
    #: house's InverterInfo has no name, so the importer names it by its GDM uuid rehashed (B18); the export's
    #: InverterEquipment has the InverterInfo's uri() as uuid, whose rehash is another mRID.
    "der/der": [
        "GenerationInverterInfo 53cd40e1-4a74-56af-8ddb-273b080b75b3: missing",
        "GenerationInverterInfo 71c3a9b8-51fb-5fbf-8113-b9accca6acce: extra",
        "PowerElectronicsConnection pv_house.AssetDatasheet: expected '53cd40e1-4a74-56af-8ddb-273b080b75b3', got "
        "'71c3a9b8-51fb-5fbf-8113-b9accca6acce'",
    ],
    #: GDM has no load group: the import makes each load an EnergyConsumer, its series its own schedule (T1,
    #: TIMESERIES_NEEDS.md §8); with no time points (here) the loads come back static.
    "load/scheduled": [
        *(f"ConformLoad ld_{name}: missing" for name in "abc"),
        "ConformLoadGroup lg_res: missing", "ConformLoadGroup lg_unknown: missing", "ConformLoadSchedule ls_res: missing",
        *(f"EnergyConsumer ld_{name}: extra" for name in "abcp"),
        "NonConformLoad ld_p: missing", "NonConformLoadGroup lg_plant: missing", "NonConformLoadSchedule ls_plant: missing",
    ],
    #: The GDM export writes no bus coordinates yet (EXPORT_MAPPING.md#buses): placing buses from equipment Locations
    #: is the DSS exporter's bus-point solver, which belongs in core before a second exporter uses it.
    "location/locations": [
        *(f"ACLineSegment {line}.Location: expected '{line}_loc', got None" for line in ("ln_geo", "ln_mtx3", "ln_ug")),
        "LoadBreakSwitch sw_gsw.Location: expected 'sw_gsw_loc', got None",
        "CoordinateSystem crs_gdm: missing",
        *(f"Location {item}_loc: missing" for item in ("ln_geo", "ln_mtx3", "ln_ug", "sw_gsw")),
        *(f"PositionPoint {uuid}: missing" for uuid in (
            "0e05c9c6-f4f8-5cce-8793-d3c9f5b93c10", "326d864d-32e5-5ded-a701-652a2f13dc1b",
            "43f02182-2d98-5189-8363-8212559d8d67", "79d0c6b2-3d6f-5391-af03-73797be40aa6",
            "87f2b85e-10db-52c0-814f-8877e087c6fe", "9167f78f-8ce5-528a-93c9-8708b3211c09",
            "a5ee8e9f-243a-563d-a34a-947eeac6fed7")),
    ],
    #: The reference system's reg1666 as the regulator atom's (below): the impedance fill.
    "e2e/reference": ["TransformerTankConfiguration xc_reg1666.loadLoss: expected 0.0 watt, got 166.6 watt"],
    "regulator/regulators": [
        "TransformerTankConfiguration xc_reg1666.loadLoss: expected 0.0 watt, got 166.6 watt",
        "TransformerTankConfiguration xc_reg3.loadLoss: expected 0.0 watt, got 33.33333333333334 watt",
        "TransformerTankConfiguration xc_regg.loadLoss: expected 0.0 watt, got 100.0 watt",
        "TransformerWinding xc_reg3_wdg_1.ratedS: expected 5000000.0 volt_ampere, got 1666666.6666666667 volt_ampere",
        "TransformerWinding xc_reg3_wdg_2.ratedS: expected 5000000.0 volt_ampere, got 1666666.6666666667 volt_ampere",
    ],
}

GOLDENS = sorted(path for path in gdm_atoms.ATOMS.rglob("*.cimtbl") if path.parent.name != "prereqs")


def export_golden(golden):
    network = cimtables.load_model(golden)
    return GdmExporter().to_model(network, name_source="name", system_name=model_name(golden))


def model_name(golden) -> str:
    """The golden's ``Model =`` header: the reimport seeds its hashed identifiers (PhaseImpedanceData) with it."""
    [name] = re.findall(r"^Model = (\S+)$", golden.read_text(), flags=re.MULTILINE)
    return name


def golden_id(path) -> str:
    return f"{path.parent.name}/{path.stem}"


def golden_param(path):
    return pytest.param(path, id=golden_id(path))


@pytest.mark.parametrize("golden", [golden_param(path) for path in GOLDENS])
def test_golden_survives_export_and_reimport(golden):
    reimported = gdm_to_cim(export_golden(golden))
    differences = sorted(str(difference) for difference in diff_models(cimtables.load_model(golden), reimported))
    assert differences == sorted(CIM_DIFFERENCES.get(golden_id(golden), []))
