# cimhub-distopf

CIM (cim18v17) to [DistOPF](https://github.com/GRIDAPPSD/distopf) exporter for CIMHub, in development. It writes
the case CSV files that `distopf.create_case(data_path=...)` reads (`branch_data.csv`, `bus_data.csv`,
`gen_data.csv`, `bat_data.csv`, `cap_data.csv`, `reg_data.csv`, `schedules.csv`), as DistOPF reads them on
`develop` at commit `56d0707` (v1.2.0).

Python 3.11 or later. Version 2.1 is in alpha. Export only: there is no DistOPF reader or importer yet.

## What is here

| part | status |
|---|---|
| LinkML schema of the case CSVs (`schema/`) | done |
| `DistopfWriter` (records → CSV files) | done; written cases load and solve in DistOPF |
| `DistopfExporter` / `cim_to_distopf` (CIM → records, through the core getters) | in progress: buses, lines, switches and series reactors (D2), transformers and regulators with reg_data (D3), loads (D4), DER in gen_data and bat_data (D5), capacitors in cap_data (D6, and the whole IEEE13 feeder), schedules.csv with `load_shape` and `gen_shape` (D7); the IEEE13 export checked cell by cell against upstream's converter and built-in case (D8); split-phase secondaries: centre taps, triplex lines, s1/s2 loads and DER (D9) |

The format, in short:
- Every table is keyed by bus id (1..N, numbered from the one swing bus). The device tables have one row per bus,
  so all devices on a bus are summed.
- Values are per unit on a per-phase `s_base`; impedances are per unit on the branch `z_base`.
- A blank cell is not 0. Limits and control settings are left blank when not given. The values the solver
  reads directly (impedances, loads, generator and capacitor powers) are written as 0 when absent.
- `schedules.csv` needs the network's time points (the Parquet tables beside the CIM, `cimhub_core.time_points`):
  `cim_to_distopf(network, "case_dir", time_points=read_time_points(xml_path, network))`. The step length is not in
  the CSVs, so pass it to DistOPF: `create_case(data_path="case_dir", n_steps=<points>, delta_t=<hours per step>)`.

## Documentation

- [CIMHub DistOPF documentation](https://pnnl-cim-tools.github.io/CIMHub/distopf/): user guide, conversion
  reference and developer docs
- [CIM to DistOPF export spec](https://github.com/PNNL-CIM-Tools/CIMHub/blob/main/cimhub_distopf/docs/EXPORT_MAPPING.md)
- [CIMHub architecture](https://github.com/PNNL-CIM-Tools/CIMHub/blob/main/cimhub_core/docs/developer/architecture.md) and [converter API](https://github.com/PNNL-CIM-Tools/CIMHub/blob/main/cimhub_core/docs/developer/converter-api.md)

## License and attribution

BSD 3-Clause. See [LICENSE](https://github.com/PNNL-CIM-Tools/CIMHub/blob/main/cimhub_distopf/LICENSE). Contributors are listed in [AUTHORS](https://github.com/PNNL-CIM-Tools/CIMHub/blob/main/AUTHORS).

This software was created under a project sponsored by the U.S. Department of Energy's Office of Electricity, an
agency of the United States Government. Neither the United States Government nor the United States Department of
Energy, nor Battelle, nor any of their employees, nor any jurisdiction or organization that has cooperated in the
development of these materials, makes any warranty, express or implied, or assumes any legal liability or
responsibility for the accuracy, completeness, or usefulness or any information, apparatus, product, software, or
process disclosed, or represents that its use would not infringe privately owned rights.

PACIFIC NORTHWEST NATIONAL LABORATORY\
operated by BATTELLE\
for the UNITED STATES DEPARTMENT OF ENERGY\
under Contract DE-AC05-76RL01830
