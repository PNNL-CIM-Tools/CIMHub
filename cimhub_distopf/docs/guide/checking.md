# Checking a case

DistOPF can't be imported back into CIM, so there is no round trip. A case is checked two ways instead. First, DistOPF
must read it cleanly. Second, its power flow (DistOPF's FBS solver) must agree with another solver's power flow of
the same circuit.

## DistOPF reads it

```python
import warnings

import distopf

with warnings.catch_warnings():
    warnings.simplefilter("error")              # a validator warning is a failure
    case = distopf.create_case(data_path="out/ieee13")
result = case.run_fbs()
print(result.voltages.set_index("name").loc["675", ["a", "b", "c"]])
```

`create_case` runs DistOPF's own validators. A warning there (`gen_shape missing`, a phase mismatch) means the case
is not what the exporter meant, and the package's tests treat every warning as an error. `run_fbs()` gives the
voltage magnitude of each bus and phase in pu.

## FBS against OpenDSS

When the CIM came from an OpenDSS deck, OpenDSS's own solve of that deck is the reference. Compare each bus's
voltage on each node:

```python
import tempfile
from pathlib import Path

import cimtables
import distopf
import opendssdirect as dss

from cimhub_distopf.exporter.cim_to_distopf import cim_to_distopf

atoms = Path("cimhub_distopf/tests/atoms/feeder")
case_dir = Path(tempfile.mkdtemp()) / "ieee13"
cim_to_distopf(cimtables.load_model(atoms / "ieee13" / "ieee13.cimtbl"), case_dir, name_source="name")
fbs = distopf.create_case(data_path=case_dir).run_fbs().voltages.set_index("name")

dss.Text.Command(f"redirect {(atoms / 'ieee13.dss').resolve()}")
dss.Text.Command("solve")
worst = 0.0
for bus in dss.Circuit.AllBusNames():
    dss.Circuit.SetActiveBus(bus)
    for node, magnitude in zip(dss.Bus.Nodes(), dss.Bus.puVmagAngle()[0::2]):
        worst = max(worst, abs(fbs.loc[bus, "abc"[node - 1]] - magnitude))
print(f"largest difference {worst:.1e} pu")    # largest difference 3.9e-03 pu
```

`name_source="name"` keeps the deck's bus names, so the two solutions line up by name. On a split-phase secondary
OpenDSS's nodes 1 and 2 are DistOPF's legs `s1` and `s2`. The tests' version of this check is
`cimhub_distopf/tests/fbs_check.py`, which also solves a yearly run step by step for a case with schedules.

### What agreement to expect

On small cases where every load and DER is constant power, FBS matches OpenDSS within 1e-5 pu, usually about 1e-6.
A gap beyond that has a cause in DistOPF's model, not in the export. These are the causes the tests have measured:

| Cause | Size | Seen on |
|---|---|---|
| **Delta loads.** DistOPF has no delta load. Each delta branch becomes two wye injections, exact only at balanced voltages | 4e-4 at about 0.97 pu | `load/delta` |
| **Load voltage limits.** OpenDSS solves a load as constant impedance outside [`Vminpu`, `Vmaxpu`] (default [0.95, 1.05]). DistOPF doesn't | about 1e-3 on IEEE13, whose phase b reaches 1.053 pu | `feeder/ieee13` |
| **The source impedance.** DistOPF holds the swing bus at its voltage. OpenDSS's source has a Thevenin impedance | 1.5e-4 at IEEE13's sourcebus | `feeder/ieee13` |
| **A transformer core.** OpenDSS's magnetizing current flows through the primary's leakage impedance. DistOPF puts `g_sh` and `b_sh` at the from-bus | 1.9e-4 on a 25 kVA centre tap | `split/pv` |
| **An off-nominal ratio.** A transformer rated a little off its buses' base ratio (2.4 kV on a 2.4018 kV base) is within the exporter's 1e-3 tolerance, and DistOPF has no ratio to hold the rest | 6e-4 on the secondary | the published IEEE13 centre tap |

On the whole IEEE13 feeder FBS is 3.9e-3 pu off OpenDSS. Upstream's own converter on the same deck is 3.7e-3 off.
Solving variants of the deck through upstream's converter splits the gap. Making the delta loads wye takes it to
9.2e-4. With upstream's regulator bank also corrected, a stiffer source and the load voltage limits lifted, it
falls to 4.7e-5. The export mapping's
[D8 section](../EXPORT_MAPPING.md#fbs-against-opendss-the-d6-3-gap-explained) has each step.

## Against upstream's converter

DistOPF ships its own OpenDSS-to-CSV converter, `distopf.dss_importer.DSSToCSVConverter`. On the same deck, its case
and this exporter's differ in a handful of cells, each with a known cause. The tests compare the two cell by cell,
matching rows by bus name (`cimhub_distopf/tests/parity.py`):

```python
from distopf.dss_importer import DSSToCSVConverter

DSSToCSVConverter("cimhub_distopf/tests/atoms/feeder/ieee13.dss", s_base=1e6).to_csv("out/upstream")
```

On IEEE13 the differences are:

- **The regulator bank's impedance.** Upstream writes each 1-phase unit on all three phases and sums the bank, which
  gives 3.374 times one unit. This is an upstream bug, recorded for the DistOPF maintainers.
- **The switch's r.** CIM gives a switch no impedance, so it is written as 1 mΩ.
- **Two loads' voltage rescale.** Upstream scales a voltage-dependent load by (bus base / load kV)^cvr. CIM gives a
  load no rated voltage.
- **Names.** These are the CIM names verbatim. Upstream lowercases them.

FBS on the two cases agrees within 3.3e-4 pu. On the split-phase cases the only differences are a 2-phase wye house
load (upstream writes any load on a secondary's hot nodes as 240 V across them; OpenDSS takes it as two legs) and a
generator row's name.
