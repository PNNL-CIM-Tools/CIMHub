# Installation

`cimhub-distopf` is not on PyPI yet. It is an alpha (version 2.1.0) and installs from a checkout of the repository:

```bash
git clone https://github.com/PNNL-CIM-Tools/CIMHub.git
cd CIMHub
uv sync                      # the workspace: every CIMHub package, DistOPF and OpenDSS for the tests
```

The package is imported as `cimhub_distopf`. It needs Python 3.11 or newer. `uv sync` installs it as part of the
workspace, with the [uv](https://docs.astral.sh/uv/) lock file's versions.

## What it installs

| Dependency | Why |
|---|---|
| `cimhub-core` | the export getters, the names and the time-point tables |
| `cim-tables` | `z_base` and `get_qty`, and loading `.cimtbl` text into a CIM network |
| `cim-topology` | the topology walk that numbers the buses and gives every bus its voltage |

`cimhub-core` brings in the CIM profile and graph packages. DistOPF itself is not a dependency, because the package
only writes files. The repository's root `dev` group installs DistOPF (pinned to the `develop` commit the schema
follows) and OpenDSSDirect.py, so the tests can solve what they write.

## Schedules need pyarrow

A network's schedules keep their points in Parquet files beside the CIM, which `cimhub_core.time_points` reads with
`pyarrow` (the `cimhub-core[time-points]` extra). `cimhub-distopf` has no `time-points` extra of its own yet, so it
doesn't pull `pyarrow` in. The workspace has it through the other spokes. An export that passes no `time_points`
needs no `pyarrow` and writes no `schedules.csv`. An export that passes them does need it. See
[Schedules](schedules.md).

## Check it works

```python
import cimtables

from cimhub_distopf.exporter.cim_to_distopf import DistopfExporter

network = cimtables.load_model("cimhub_distopf/tests/atoms/feeder/ieee13/ieee13.cimtbl")
model = DistopfExporter().to_model(network, name_source="name")
print({cls.__name__: len(records) for cls, records in model.graph.items()})
# {'BusRecord': 16, 'BranchRecord': 15, 'RegulatorRecord': 1, 'CapacitorRecord': 2}
```

Run it from the repository root. `cimhub_distopf/tests/atoms/` holds the CIM of every test case as `.cimtbl` text,
generated from small public OpenDSS decks (origins in its
[README](https://github.com/PNNL-CIM-Tools/CIMHub/blob/develop/cimhub_distopf/tests/atoms/README.md)).

## DistOPF (to solve a case)

To solve what you export, install DistOPF from its
[repository](https://github.com/GRIDAPPSD/distopf). The CSV layout follows `develop` at commit `56d0707`
(v1.2.0); another version may read some columns differently. The workspace's `uv sync` already installs that commit.
