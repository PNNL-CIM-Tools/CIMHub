# CIM → GDM exporter: plan

**Status:** plan approved by the user 2026-11-09 (X4, X5 and X11 as the user decided them). Built 2026-11-09, for
review ([`EXPORT_MAPPING.md`](EXPORT_MAPPING.md)):
- X1;
- X2, built at the user's request so that ditto gets what it needs, without the geometry lines (X4);
- X3, at the user's "continue to next phase";
- X4 part one (geometry lines, solar, batteries), at the user's next "continue to next phase";
- X4 part two (reactors; one GDM DER per unit of a connection, by `get_inverter_units`), at the user's "go for the
  next phase", after rc_1 was merged again at S6e (2026-11-09, user). X4 is complete.
- X5 (2026-11-29, on rc_4, for review):
  - the reference system's GDM-level losses, second export and JSON round trip;
  - the consolidated loss list ([`EXPORT_MAPPING.md#losses`](EXPORT_MAPPING.md#losses));
  - the root `tests/cross_format/test_dss_to_gdm.py` on the IEEE13 decks;
  - the 400 A fill for unrated lines and switches (§3.1, user);
  - CIM-Builder B22 b (`durationKind`) and B27 (a regulator end's `grounded`) used, which drops
    `type_limit_durations`.

  Still open: the line-to-line regulator form (§5, R1, for approval), and with it IEEE37. The gang (R2a) is built
  (2026-12-07), for gang-operated field regulators, so IEEE123 now exports and solves. IEEE13_assets waits on a
  tape-shield class: GDM has none, upstream or in ditto, where a commented-out `TapeShieldCableEqupment` branch is all
  there is.

ditto changed two decisions in X2: X6 (buses line to ground) and the §3.1 switch matrices (OpenDSS's 1 mΩ switch).
In X3 it set four rules:
- a transformer's taps go on its catalog;
- a 1-phase wye coil lists no N;
- each regulator unit is its own GDM regulator;
- unset line drop is 0 V.

In X4 it set one more: a PV's irradiance is the output's share of the panel's rating (OpenDSS makes
Pmpp × Irradiance, and ditto writes no `active_power`), so it moved from §3.1's fills to a rule.

rc_1 was merged in at S6d (2026-11-09, user): its transformer getter agrees template Y with instance Yn (S6c), and
`get_wire_info` is there (S6b). It was merged again at S6e (2026-11-09, user) for `get_series_compensator` and
`get_inverter_units` (X11). Branch
`gdm-exporter`, made from `rc_1` at `7cbcf0c`, in the `~/CIMHub-gdm` worktree.

`GdmExporter(FormatExporter).to_model(network) -> DistributionSystem` is written fresh in `cimhub_gdm/exporter/`,
with one module per GDM component family. It reads every value through the core getters (`export-getters` skill)
and builds GDM pydantic objects. GDM has no file format of its own: `write_gdm(system, path)` calls
`DistributionSystem.to_json`, so `read_gdm` reads the file back. The old exporter (CIMHub_2_0, 2,374 lines,
cimhub_2026) is only the oracle. The importer's mapping (`GDM_MAPPING.md`) is the spec this inverts, and its
`FIELDS` tables say which GDM fields CIM holds.

## 1. Shape

- **Order and dispatch.** `EXPORT_ORDER` lists the modules in GDM reference order:
  1. substations and feeders;
  2. buses;
  3. catalogs (wire, geometry, matrix and sequence codes, transformer equipment);
  4. the source;
  5. switches, lines, transformers, regulators and reactors;
  6. loads and capacitors;
  7. DER.

  Each module has `CIM_CLASSES` and `export(obj, context)`, and returns GDM components. Shared catalogs are made once
  through a context cache keyed by the CIM object, plus the instance values the GDM equipment carries (§3, X3).
- **Coverage, both ways.**
  - Conducting equipment of a class no module exports raises, as DSS `_check_exported` does.
  - Every field of every GDM class the exporter writes has a slot entry. The slot says whether the field is written
    from a getter, set by a rule (with the rule), or left unset. A test fails on a GDM field with no entry, so a new
    GDM release can't add one silently.
- **Writer.** `write_gdm` sits in `gdm_writer.py`. With `gdm_reader.py`, it is the only module that touches the
  filesystem. `cim_to_gdm(network, destination, **opts)` is the convenience function.
- **Deprecation.** GDM 2.4 deprecates `gdm.distribution` in favour of `gdm.systems.distribution`. The exporter
  imports the new path. The importer moves to it in the same branch, as a mechanical change.

## 2. Phases

Each phase adds its own section to `EXPORT_MAPPING.md`, approved before its code (as the importer did): the slot
table, the rules, and the fail-fast list.

| # | content | getters (new in **bold**) |
|---|---|---|
| X0 | this plan, decisions X1-X11 (docs only) | none |
| X1 | framework: `GdmExporter`, `EXPORT_ORDER`, naming (X2), slot coverage; substations and feeders; buses (X6); the source; `write_gdm` and the JSON round trip; the test harness (§4) | `get_source`, `get_terminal_nodes`, `get_terminal_phases`, `get_base_voltage` |
| X2 | switches (X5); matrix and sequence lines; loads; capacitors and their controllers | `get_switch_state`, `get_current_limits`, `get_line_phase_impedance_matrix`, `get_line_sequence_impedance_per_length`, `get_phase_loads`, `get_load_response`, `get_shunt_reactive_power`, `get_regulating_control` |
| X3 | transformers (catalog and balanced), center taps, regulators and their controllers | `get_transformer_units`, `get_transformer_model`, `get_tap_steps`, `get_tap_ratio`, `get_tap_changer_control` |
| X4 | solar, battery, inverters; geometry lines with bare and concentric wire; reactors | `get_der_output`, `get_inverter_rating`, `get_photovoltaic_unit`, `get_battery_unit`, `get_spacing_xy`, `get_line_conductor_xy`, **`get_wire_info`**, **`get_series_compensator`** |
| X5 | the reference system round trip, the GDM-level loss list, docs, and the hand-off to `tests/cross_format/` (§4) | none |

X4's two new getters are also on DSS S6's list (`get_wire_info` in S6b, `get_series_compensator` in S6e). Who writes
them is X11.

## 3. Decisions (for approval)

| # | question | recommendation |
|---|---|---|
| X1 | API and system name | `to_model(network, *, name_source=None, system_name=None) -> DistributionSystem`, created with `auto_add_composed_components=True`. The system's name is `system_name`, else the one Feeder's export name (as DSS's circuit name, E1), else it raises, naming the feeders. The importer's `Model` header has no CIM object in the graph to read it from. |
| X2 | Names | The shared switch (`cimhub_core.names.export_name`, `name`/`mrid`/`uri`, default `mrid`, DSS E1), unchanged. There is no GDM sanitizer, since a GDM name is free text. ~~Two objects of one GDM class on one name raise~~ **Revised (user, 2026-11-09):** names may repeat (GDM allows it; IEEE13_CDPSM's PVSystem and Storage are both `House`), and the identity is the uuid: the CIM object's `uri()` (Identity.identifier), or for a part with no CIM object of its own a uuid5 of its owner's, on its GDM class and suffix (`exporter/naming.py`). Inline GDM equipment (load, capacitor, source, switch, solar, inverter and battery equipment) is named after its instance, or after its AssetInfo (`inv_`, `batt_`) when it has one. Each per-phase child is named `<parent>_<phase>`. Round-trip tests run with `name_source="name"`, so a reimport gives the same mRIDs. |
| X3 | Catalogs | Keep CIM's sharing. PerLengthPhaseImpedance → MatrixImpedanceBranchEquipment. PerLengthSequenceImpedance → SequenceImpedanceBranchEquipment. WireInfo → BareConductorEquipment or ConcentricCableEquipment. WireConfiguration → GeometryBranchEquipment. TransformerTankConfiguration → DistributionTransformerEquipment. GDM puts some instance values on the shared equipment (a line's `ampacity`; GDM geometry heights carry the line's `ySpacingOffset`). So one GDM equipment is made per (catalog, those values). The first values seen are named `<catalog>`, and later ones `<catalog>_2`, `_3` in export order (X2 as built: no pre-pass). X3 as built keys on all of the equipment's values (`shared.shared_equipment`), so a transformer's taps, which go on its catalog for ditto, split it too. A regulator's equipment is its tap changer's TapChangerInfo (B17). A balanced transformer (PowerTransformerEnd + mesh, no TankConfiguration; DSS-origin) gets its own DistributionTransformerEquipment, named after it. |
| X4 | Required GDM fields CIM cannot hold (§3.1) | **Decided (user, 2026-11-09):** one named constant per field in `exporter/fills.py`, each with a comment saying why it is neutral. They are written only when the field is required, and each export logs one WARNING naming each filled field and its count (the importer's I8 pattern). A getter value never goes through a fill, and a fill never replaces a getter's `None` for a value CIM can hold: that raises, or follows the slot's written rule. |
| X5 | Switch class, fuses and reclosers | The importer's decision 14, inverted: LoadBreakSwitch, Breaker, Disconnector and GroundDisconnector → MatrixImpedanceSwitch with Matrix / CircuitBreaker / Disconnector / EarthingSwitch equipment. Fuse → MatrixImpedanceFuse, Recloser → MatrixImpedanceRecloser. Sectionaliser and Jumper raise until a sample needs them. **Decided (user, 2026-11-09): placeholder protection.** A fuse needs a `TimeCurrentCurve` and a recloser a full `DistributionRecloserController` (four curves, shots, intervals, reset time); CIM 18 holds none of it (`GDM_MAPPING.md` §10). They are X4 fills (§3.1): GDM's own `TimeCurrentCurve.example()` and `DistributionRecloserController.example()` values, so the numbers are GDM's and not ours. The curve is named `<fuse>_tcc_placeholder`; the controller and its equipment are named `<recloser>_ctrl_placeholder` (not the example's vendor model name). They are not scaled to the device's rating, and the X4 WARNING says the protection is a placeholder. |
| X6 | Bus phases and voltage | A bus's `phases` are the union of the phase conductors on its terminals, in A, B, C, S1, S2, N order. A balanced terminal (`phases=None`, G3) counts as ABC. **Revised in X2 for ditto:** `rated_voltage` is line to ground, with `voltage_type = line-to-ground`: the BaseVoltage / √3 (`get_base_voltage(form="LN")`), or / 2 on a split-phase bus. ditto's DSS reader writes buses this way, and its capacitor and solar writers read every bus rating as line to ground. With line-to-line buses, a 3-phase capacitor on 4.16 kV was written at 7.2 kV. A GDM line-to-line rating therefore comes back as its line-to-ground equivalent: equal in value, listed as a GDM-level difference. |
| X7 | Per-phase values | GDM is per phase everywhere (`phase_loads`, `phase_capacitors`, `sources`). Loads and DER come from `get_phase_loads` / `get_der_output` (per-phase CIM values, else the total split evenly over the phase conductors: getter rule 3). The source's equal phases come from `get_source`. A capacitor's come from `get_shunt_reactive_power` per phase. |
| X8 | Controllers | RegulatingControl → the capacitor controller class picked by mode, the exact inverse of the importer's (on and off = target ∓ deadband / 2, ÷ pt/ct ratio). TapChangerControl → RegulatorController. Inverter controllers are not in CIM (`PENDING` on import), so the DER get `controller=None`. |
| X9 | Units | Every GDM quantity is built from a getter float in the unit that getter was asked for, e.g. `Voltage(v, "kilovolt")`. There is no `* 1e3` (cim-units skill). GDM matrices are per length; the exporter asks the getter for `ohm/mi` or `ohm/m`, never scales them itself. |
| X10 | Time series and coordinates | **Time series since 2026-11-11:** each EnergyConnectionSchedule becomes its load's actual-value series, from the `time_points` tables (`GdmExporter(time_points)`, `exporter/time_series.py`; TIMESERIES_NEEDS.md §5). Bus coordinates locate the equipment on import (GDM_MAPPING.md §22); the export does not place buses back yet (a core getter first). Equipment `Location` coordinates are not GDM fields. |
| X11 | Scope | **Decided (user, 2026-11-09): wait for DSS S6.** This branch edits `cimhub_gdm/` only. The two getters both exporters need (`get_wire_info`, `get_series_compensator`) are written by whichever wave reaches them first, in core with their tests, and the other one consumes them. Phase X4 goes after DSS S6b and S6e have landed them on rc_1; X1-X3 don't need them. |

### 3.1 The X4 list

Required in GDM 2.4.1, untranscribed on import (found by walking the importer's `FIELDS` against
`model_fields`):

| GDM field | fill | why it is neutral |
|---|---|---|
| switch, fuse and recloser equipment `r_matrix`, `x_matrix`, `c_matrix` | r and x 1 Ω/km on the diagonal, c zero, n×n (n = conductor count; revised in X2, was zero) | a CIM switch is ideal. A zero matrix is singular, so OpenDSS (through ditto) aborts; this is OpenDSS's own switch impedance (`Switch=yes`), 1 mΩ across the 1 m length |
| `length` on MatrixImpedanceSwitch | 1 m | `length > 0` is enforced; with the switch matrices it gives 1 mΩ |
| DistributionReactor `length` | 1 m | ReactorEquipment `resistance` / `reactance` are totals, so the length scales nothing (importer 17b) |
| DistributionSwitchController `delay`, `is_locked` | 0 s, False | no CIM home |
| ~~DistributionSolar `irradiance`~~ | **now PhotoVoltaicUnit.irradiance (B16b), else a rule (X4 as built):** p / maxP × 1 kW/m² | not neutral: ditto writes no `active_power`, and OpenDSS makes Pmpp × Irradiance, so a constant would change the PV's output |
| SolarEquipment `resistance`, `reactance` | 0 %, 0 % | no CIM home |
| InverterEquipment `cutin_percent`, `cutout_percent`, `dc_to_ac_efficiency`; `rise_limit`, `fall_limit` | 0 %, 0 %, 100 %; None, None (the field is required but takes None) | no CIM home |
| BatteryEquipment `idling_efficiency` | 100 % | no CIM home |
| regulator `winding_reactances`, winding `resistance` (no mesh: the importer has no AutoTransformer configuration to put them on) | x 0.01 %, r 0.01 % (r / 2 a winding) | the near-ideal step regulator of the IEEE test feeders (IEEE13: XHL=0.01, %LoadLoss=0.01); a zero impedance is singular in OpenDSS |
| RegulatorController `max_step` (steps per control iteration) | `highStep − lowStep` from `get_tap_steps` | a rule, not a constant: the full range means no limit per iteration, which is what CIM's silence says (DSS `MaxTapChange` defaults to 16) |
| line, conductor and switch `ampacity` when CIM gives no normal limit and no `ratedCurrent` (not a fuse) | 400 A (`UNRATED_AMPACITY`) | **decided (user, 2026-11-29)**, the one fill for a value CIM can hold: DSS-origin CIM seldom rates its lines (the IEEE decks set no normamps), so OpenDSS's own normamps default is used. An unrated fuse still raises |
| MatrixImpedanceFuseEquipment `tcc_curve`, `delay`; `length` on MatrixImpedanceFuse | GDM's `TimeCurrentCurve.example()`; 0 s; 1 m | placeholder protection (X5); `ampacity` comes from the fuse's `ratedCurrent` |
| MatrixImpedanceRecloser `controller` (+ its RecloserControllerEquipment); `length` | GDM's `DistributionRecloserController.example()` values; 1 m | placeholder protection (X5) |
| inline equipment `name` (load, capacitor, source and their phase children, reactor, solar, switch equipment) | X2 | naming |
| PhaseLoadEquipment `z_real` … `p_imag` when CIM gives voltage exponents | constant power (0, 0, 1, 0, 0, 1) | GDM requires the fractions; with exponents set they are not used (ditto writes `Model=4`) |

These GDM classes are never written: SequenceImpedanceSwitch and its equipment (a CIM switch has no impedance),
and GeometrySwitch (the same).

## 4. Tests

- **Per atom, CIM fixed point (the export test, every phase).** For every importer atom system and its committed golden, the
  test runs `load_model(golden.cimtbl) → to_model(name_source="name") → gdm_to_cim`. It then calls the existing
  `assert_import_matches(..., golden)`: the importer's goldens are the exporter's expectations too, so no new golden
  files are needed. Exporting from the loaded golden rather than the built model proves the exporter reads only what
  CIM holds.
- **Per atom, GDM level.** `to_model` output is compared with the original atom system on every field the importer's
  `FIELDS` marks `copied`, `mapped` or `derived`, with quantities at rel 1e-9. Fields marked `untranscribed` must
  equal their X4 fill. The X6 line-to-line rating and the X3 equipment split are the listed differences.
- **JSON.** `write_gdm` → `read_gdm` → the same system, by the GDM-level comparison above.
- **Reference system (X5).** Both checks above, on the IEEE13-like `reference_system()`.
- **Cross-format (X5, built on rc_4 in root `tests/cross_format/test_dss_to_gdm.py`):**
  - DSS-origin CIM (the DSS importer on the vendored IEEE decks) → `to_model`.
  - Idempotence at the CIM level: the GDM import of the export, exported and imported again, is unchanged
    (`diff_models`), apart from the identity of unnamed InverterInfos (OPEN_DECISIONS 10).
  - ditto's OpenDSS writer → engine node voltages against the original deck, both frozen at OpenDSS's solved taps
    with controls off, because ditto's RegControl `Bus=` turns off line drop compensation.
  - IEEE13_original, IEEE13_CDPSM and IEEE123 pass. IEEE37 (§5) and IEEE13_assets (tape shield) must raise.

## 5. Regulator forms (X5, for approval)

The exporter takes only a single-phase regulator unit of two ends. DSS-origin CIM has two more forms:

| deck | CIM | |
|---|---|---|
| IEEE123 `reg1a` | one VoltageRegulator, AutoTransformerEnds on ABCN (grounded), one RatioTapChanger, one control (monitoredPhase A, line drop on) | a **gang**: one tap moves all three phases |
| IEEE37 `reg1a`, `reg1c` | a single-phase VoltageRegulator on AB, and one on BC, ungrounded, each with its own tap and control | an **open-delta bank** of units connected **line to line** |

GDM's validators shape both:
- `WindingEquipment` requires `len(tap_positions) == num_phases`.
- `DistributionRegulator` requires `len(winding.tap_positions) == len(controllers)`.

So a 3-phase GDM regulator has three taps and three controllers, and a gang can't be one controller on a 3-phase
regulator, as first proposed.

- **R1, line-to-line unit (proposed).** One GDM regulator per unit, as today. Its windings are 1-phase delta
  (`num_phases` 1, `winding_phases` [A, B] on both buses, line-to-line `rated_voltage`), as the transformer
  exporter writes a phase-to-phase coil (`t_ll`). It has one controller on `monitoredPhase`. The importer gains the
  inverse: AutoTransformerEnds on `AB`, no N, with `grounded` from the winding. Today the importer raises on it
  ("a phase-to-phase regulator is not mapped yet").
- **R2, gang (choose one).**
  - **R2a (built 2026-12-07, for the field data's gang-operated regulators; pending the user's review):** one
    3-phase GDM regulator with its one controller listed three times, on the monitored phase, and one tap repeated
    per phase (the shape field GDM data already has). ditto should write one 3-phase Transformer with three RegControls on the same winding,
    all sensing the same node, so they act as one. This is not yet checked: ditto's `Tap_wdg`/`Taps_wdg` keys are
    not in altdss's Transformer (only a per-winding `Tap`), so the catalog's per-phase taps must be the ones it
    writes. The importer reads three identical controllers on one phase as a
    gang: one VoltageRegulator on ABCN with one tap changer. That is a convention, and it round-trips.
  - **R2b:** three 1-phase GDM regulators, one per phase, each sensing its own phase. This is simple, but each phase
    then regulates on its own, which is not what a gang does.
  - **R2c:** keep raising.

ditto also writes a RegControl's `controlled_bus` as `Bus=<bus>.<node>`. OpenDSS then senses that node to ground,
not the line-to-line winding, so an IEEE37 delta unit would regulate the wrong voltage under ditto. The engine test
freezes taps, so this does not affect it; it is listed as a ditto loss.

