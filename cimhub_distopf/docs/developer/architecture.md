# Architecture

The package is `cimhub_distopf`, under
[`cimhub_distopf/src/cimhub_distopf/`](https://github.com/PNNL-CIM-Tools/CIMHub/tree/develop/cimhub_distopf/src/cimhub_distopf).
It has two parts, one per core ABC it implements, plus the schema they share. The hub and spoke layout, and what
core holds, are on the core site's
[converter API](https://pnnl-cim-tools.github.io/CIMHub/core/developer/converter-api/) page.

```mermaid
flowchart TB
    schema["schema/<br/>distopf_schema.py + main.yaml, classes/, case/"]
    writer["distopf_writer.py"] --> schema
    exporter["exporter/<br/>cim_to_distopf.py + one module per table or family"] --> schema
    exporter --> writer
    core["cimhub_core<br/>base, getters, derived, names, time_points"]
    topo["cimtopology.core"]
    exporter --> core
    exporter --> topo
    writer --> core
```

## How the core ABCs are implemented

| Core class | Here | Entry point |
|---|---|---|
| `FormatExporter` | `DistopfExporter(time_points=None).to_model(network, *, s_base, v_min, v_max, switch_state, name_source)` returns a `GraphModel` of the schema's records. | `cim_to_distopf(network, "case_dir")` |
| `FormatWriter` | `DistopfWriter`: `write(model, destination)` writes the case directory; `serialize(obj)` renders one CSV row. | `DistopfWriter().write(model, "case_dir")` |

`FormatReader` and `CimtblImporter` are not implemented: the package exports only. `cim_to_distopf` builds the
exporter, makes the one call, and hands the model to `DistopfWriter`.

## Module map

### Top level

| Module | What it does | Depends on |
|---|---|---|
| `__init__.py` | Empty: import from the modules below. | |
| `distopf_writer.py` | `DistopfWriter`, `TABLES`, `SCHEDULES_FILE`, `columns`, `format_value`: a `GraphModel` to one directory of CSVs, column order and headers from the schema annotations. | `schema`, `cimhub_core` (`base`, `get_schema_annotations`) |
| `schema/distopf_schema.py` | The generated dataclasses, one per table, plus `ScheduleColumn`. Never edited by hand. | `linkml_runtime` |
| `schema/main.yaml`, `classes/`, `case/` | The LinkML YAML the module is generated from, and the annotations the writer reads. | |

### Exporter

| Module | What it does | Depends on |
|---|---|---|
| `exporter/cim_to_distopf.py` | `DistopfExporter`, `cim_to_distopf`, `ExportContext`, `MAPPED`: checks coverage, numbers the buses, builds the context, runs the table modules in order. | every module below, `cimtopology.core`, `getters.feeder_network`, `getters.in_service`; `cimhub_core.time_points` only when `time_points` is given |
| `exporter/branches.py` | `branch_data` rows of lines, switches and series reactors; merges a group of parallel branches; hands transformers and split-phase branches on. | `transformers`, `split_phase`, `phases`, `getters.line_impedance`, `getters.terminals`, `getters.series_compensator`, `derived.sequence` |
| `exporter/transformers.py` | A transformer unit's r, x and core on the bus bases; the ratio check; `core_values`, shared with the centre tap. | `getters.transformer`, `derived.per_unit` |
| `exporter/regulators.py` | `reg_data` rows from a transformer row's tap changers. | `getters.tap_changer`, `getters.transformer` |
| `exporter/split_phase.py` | `center_tap_xfmr` and `triplex_line` rows; each secondary bus's `primary_phase`; the triplex charging WARNING. | `transformers`, `derived.mesh`, `derived.per_unit`, `getters.base_voltage`, `getters.line_impedance` |
| `exporter/buses.py` | `bus_data` rows: base, swing voltage, phases, flags, and the load columns from `loads`. | `loads`, `getters.base_voltage`, `getters.source` |
| `exporter/loads.py` | A bus's load columns: power per phase, CVR, `load_shape`. | `devices`, `per_unit`, `getters.load`, `getters.load_schedule`, `derived.load` |
| `exporter/generators.py` | `gen_data` rows, and each scheduled row's multiplier curve. | `devices`, `schedules`, `per_unit`, `getters.der` |
| `exporter/batteries.py` | `bat_data` rows. | `devices`, `per_unit`, `getters.der` |
| `exporter/capacitors.py` | `cap_data` rows. | `devices`, `per_unit`, `getters.shunt` |
| `exporter/schedules.py` | `schedules.csv` columns from the load groups' schedules; the timing check; reserved names; the dropped-schedules WARNING. | `getters.load_schedule`, `getters.device_schedule` |
| `exporter/devices.py` | Not a table: a one-terminal device's bus (`device_node`) and its power per phase (`phase_power`, delta through `delta_to_wye`, the split-phase rules), shared by loads and DER. | `phases`, `derived.load` |
| `exporter/phases.py` | Not a table: CIM phases as DistOPF's tokens `a`, `b`, `c`, `s1`, `s2` (`phase_letters`, `phase_tokens`, `phases_text`, `tokens_of`). | |
| `exporter/per_unit.py` | Not a table: `power_pu` and `energy_pu`, the one place watts and watt-hours become pu. | |

## Boundaries

- No module in `exporter/` opens a file. `cim_to_distopf` writes through `DistopfWriter`, and reading time points is
  the caller's job (`read_time_points`).
- `cimhub_core.time_points` is imported only when `time_points` is passed (`cim_to_distopf.points`), so the package
  needs no `pyarrow` for a static case.
- The tests' atoms are generated by `cimhub_opendss`, but only `tests/atoms/regenerate.py` imports it. The package and
  its tests read the generated `.cimtbl` with cimtables alone, so `cimhub_distopf` does not depend on another spoke.
