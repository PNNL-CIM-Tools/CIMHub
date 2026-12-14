# User guide

You have a CIM model of a distribution feeder and want a DistOPF case. This guide exports the IEEE 13-node feeder
that ships in the repository's tests, then solves it in DistOPF.

<div class="grid cards" markdown>

-   __Getting started__

    ---

    [Installation](installation.md), then a [quick start](quickstart.ipynb) notebook that loads the feeder's CIM,
    exports it, reads the CSVs and solves the case in FBS.

-   __Converting__

    ---

    [Export](export.md) (CIM to DistOPF): options, bus numbering, names, blank cells, what raises.
    [Schedules](schedules.md): load and generator curves in `schedules.csv`.
    [Checking a case](checking.md): solving it in DistOPF and comparing with OpenDSS.

-   __What converts__

    ---

    [What converts](coverage.md) lists every CIM class the exporter handles and the ones it refuses. The
    [conversion reference](../reference/index.md) gives each class's columns.

</div>

## The pipeline

```mermaid
flowchart LR
    src["a native model<br/><small>.dss, .glm, ...</small>"] -->|"a CIMHub importer"| cim["CIM network"]
    tbl[".cimtbl text"] -->|cimtables| cim
    xml["CIM XML"] -->|cim-graph| cim
    cim -->|DistopfExporter| model["GraphModel<br/><small>DistOPF records</small>"]
    model -->|DistopfWriter| csv["case directory<br/><small>bus_data.csv, branch_data.csv, ...</small>"]
    csv -->|"distopf.create_case"| case["DistOPF case"]
```

`cim_to_distopf` runs the last two arrows, the export and the write. How the network is built is up to you: the
exporter takes any cim18v17 network. The shared parts of the pipeline (the getters that read CIM, the units and the
time points) are documented in [CIMHub core](https://pnnl-cim-tools.github.io/CIMHub/core/).
