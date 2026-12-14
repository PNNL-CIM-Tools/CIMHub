---
title: CIMHub DistOPF
hide:
  - navigation
  - toc
---

<div class="ct-hero" markdown>

# CIM models <span class="ct-accent">to DistOPF cases</span>

<p class="ct-lede"><code>cimhub-distopf</code> reads an IEC CIM model (<code>cim18v17</code>) and writes the case CSV
files that <a href="https://github.com/GRIDAPPSD/distopf">DistOPF</a> loads with <code>distopf.create_case</code>: buses,
branches, regulators, generators, batteries, capacitors and their schedules, per unit on one power base.</p>

[Quick start](guide/quickstart.ipynb){ .md-button .md-button--primary }
[What converts](guide/coverage.md){ .md-button }
[Developer docs](developer/index.md){ .md-button }

</div>

```python
import cimtables
import distopf

from cimhub_distopf.exporter.cim_to_distopf import cim_to_distopf

network = cimtables.load_model("cimhub_distopf/tests/atoms/feeder/ieee13/ieee13.cimtbl")   # a cim18v17 network
cim_to_distopf(network, "out/ieee13", name_source="name")                                  # CIM -> case CSVs
result = distopf.create_case(data_path="out/ieee13").run_fbs()                             # DistOPF solves it
```

`cim_to_distopf` reads the network through the
[CIMHub core getters](https://pnnl-cim-tools.github.io/CIMHub/core/guide/getters/), which return each value in the unit
asked for. The exporter only turns those values into DistOPF's per-unit columns. The target is DistOPF `develop` at
commit `56d0707` (v1.2.0). The network can come from any CIMHub importer, from a `.cimtbl` file, or from CIM XML
read with cim-graph.

<div class="grid cards" markdown>

-   :material-book-open-variant:{ .lg .middle } __User guide__

    ---

    Install it, export the IEEE 13-node feeder and solve it in DistOPF. Then the export options, schedules,
    checking a case against OpenDSS, and the list of CIM classes that convert.

    [:octicons-arrow-right-24: User guide](guide/index.md)

-   :material-table-search:{ .lg .middle } __Conversion reference__

    ---

    For each group of CIM classes, the DistOPF table and columns it fills, the formula behind each value, and what
    raises.

    [:octicons-arrow-right-24: Conversion reference](reference/index.md)

-   :material-code-braces:{ .lg .middle } __Developer docs__

    ---

    The map of the code: the writer, the exporter, the LinkML schema, the tests and the rules a change keeps.

    [:octicons-arrow-right-24: Developer docs](developer/index.md)

-   :material-file-tree:{ .lg .middle } __Schema reference__

    ---

    Every DistOPF table and column the writer knows, generated from the LinkML schema.

    [:octicons-arrow-right-24: Schema reference](schema/index.md)

</div>

## What the package does

| Step | Call | Result |
|---|---|---|
| Export | `DistopfExporter().to_model(network)` | a `GraphModel` of DistOPF records, one per table row, from the CIM objects |
| Write | `DistopfWriter().write(model, directory)` | `bus_data.csv`, `branch_data.csv` and the other tables the case has rows for |
| Both | `cim_to_distopf(network, directory)` | the two steps above in one call |

Only the writer touches the filesystem. The package exports only: there is no DistOPF reader or importer.

- **Nothing is dropped silently.** Conducting equipment that DistOPF has no place for raises, naming the object and
  the reason. Examples are a loop, a 3-winding transformer, an off-nominal ratio and a capacitor on a secondary. The
  exporter never writes a case with part of the feeder missing.
- **A blank cell is not 0.** A limit or setting the model doesn't hold is left blank, and DistOPF reads a blank as
  "not given". Only the columns DistOPF reads as numbers with no blank check (impedances, loads, generator and
  capacitor powers) are written as 0 when absent.
- **Every case is solved in the tests.** Each test case loads in DistOPF with its warnings turned into errors, and
  solves in FBS. For the loads, DER, capacitors, schedules, split phase and the whole IEEE13 feeder, the FBS
  solution is checked against OpenDSS's solve of the same circuit.

CIMHub DistOPF is one package of CIMHub. The other converters, and the landing page for all of them, are at
[CIMHub](https://pnnl-cim-tools.github.io/CIMHub/). The shared layer under every converter is
[CIMHub core](https://pnnl-cim-tools.github.io/CIMHub/core/).
