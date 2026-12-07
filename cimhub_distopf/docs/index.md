# CIMHub DistOPF

`cimhub-distopf` exports a CIM model (`cim18v17`) as the case CSV files that
[DistOPF](https://github.com/GRIDAPPSD/distopf) reads with `distopf.create_case(data_path=...)`. The target is
DistOPF `develop` at commit `56d0707` (v1.2.0).

The package is in development. The [schema reference](schema/index.md) describes every table and column. The
[export mapping](EXPORT_MAPPING.md) gains one section per exporter slice, each approved before its code is
written.
