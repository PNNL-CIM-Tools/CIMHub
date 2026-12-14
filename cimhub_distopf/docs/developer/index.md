# Developer docs

How `cimhub_distopf` is built: the exporter that reads CIM through the core getters, and the writer that turns its
records into case CSV files. These pages are the map of the code. The per-table design record is the
[export mapping](../EXPORT_MAPPING.md), whose sections D2 to D9 were each approved before their code was written.

## The pipeline

```mermaid
flowchart LR
    cim["cim18v17 network"] -->|"DistopfExporter.to_model<br/><small>core getters</small>"| model["GraphModel<br/><small>LinkML dataclasses</small>"]
    model -->|"DistopfWriter.write"| csv["case directory<br/><small>*.csv</small>"]
    csv -.->|"distopf.create_case<br/><small>(DistOPF, in the tests)</small>"| case["DistOPF case"]
```

Only the writer touches the filesystem. The exporter returns a `GraphModel` of the schema's records, so the records
can be inspected before anything is written: a wrong value shows up in the model, not only in a CSV. There is no
reader or importer. The package's `__init__` exports nothing, so callers import from the modules.

## Pages

| Page | Covers |
|---|---|
| [Architecture](architecture.md) | One row per module in `src/cimhub_distopf`, what it does and what it depends on; how the core ABCs are implemented. |
| [The writer](writer.md) | `DistopfWriter`: files, column order, blank cells, sorting, `schedules.csv`. |
| [The exporter](exporter.md) | `DistopfExporter`, `ExportContext`, the order the tables are built in, bus numbering, one module end to end, adding equipment. |
| [The LinkML schema](schema.md) | The schema YAML, regenerating `distopf_schema.py`, the defaults, the annotations the code reads, the schema reference. |
| [Testing](testing.md) | Atoms, goldens, the FBS check against OpenDSS, the upstream parity tests, skips. |
| [Export mapping](../EXPORT_MAPPING.md) | The approved design record: for each slice, the CIM classes, every column's source, the decisions with their reasons, and what was measured as built. |

The export mapping says what each module must do; these pages say where the code is. Where the two disagree, the code
wins, and the spec should be corrected.

For what core provides, see the core site: the
[converter API](https://pnnl-cim-tools.github.io/CIMHub/core/developer/converter-api/), the
[getters](https://pnnl-cim-tools.github.io/CIMHub/core/guide/getters/) and the
[test helpers](https://pnnl-cim-tools.github.io/CIMHub/core/developer/testing/).

## Rules that keep it simple

These are the invariants from the repository's
[`CLAUDE.md`](https://github.com/PNNL-CIM-Tools/CIMHub/blob/develop/CLAUDE.md) that apply to an export-only spoke,
as they show up in this package. A change that breaks one needs a reason in the pull request.

| # | Rule | In this package |
|---|---|---|
| I7 | Converters are pure; only readers and writers touch files. | `DistopfExporter.to_model` takes a network and returns records. `DistopfWriter.write` is the only code that writes. |
| I8 | Fail fast. | Unmapped equipment, a value DistOPF can't hold and a value CIM leaves unset that DistOPF needs all raise `ValueError`, naming the object through core's `describe`. Nothing defaults silently: a blank cell means "not given". |
| I9 | Upstream first. | Every CIM value comes from a `cimhub_core.getters` function; topology is `cimtopology.core`; formulas two spokes share (`delta_to_wye`, `cvr_factors`, `mesh_to_star`, `impedance_on_bus_base`) are in `cimhub_core.derived`. A missing getter is a request to the core owner, not a local stand-in. |
| units | No unit math in spoke code. | The getters return values in the unit asked for, and impedances in pu of the system base. The one exception is `exporter/per_unit.py`: W, VAr, VA and Wh to pu of `s_base`, because CIM defines pu only for impedance. |

## Working on it

```bash
uv sync                                    # the ../CIM-* path sources are editable sibling checkouts
scripts/test-all.sh distopf                # this package's tests, in one pytest process
scripts/test-all.sh distopf -- -x -q       # arguments after -- go to pytest
CIMHUB_UPDATE_GOLDENS=1 scripts/test-all.sh distopf   # rewrite goldens; review the diff before committing
uv run python cimhub_distopf/tests/atoms/regenerate.py  # rebuild the atoms' CIM from their decks
scripts/gen-schema.sh distopf              # regenerate distopf_schema.py after a YAML change
scripts/leak-gate.sh                       # must print "leak-gate: clean" before every commit
scripts/build-docs.sh distopf --serve      # preview this site at http://127.0.0.1:8000
```

Never run one pytest over the whole repository: cimtables sets the CIM profile and the model scope process-wide, so
each package needs its own interpreter.
