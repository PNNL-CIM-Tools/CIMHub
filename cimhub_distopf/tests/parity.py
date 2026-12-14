"""Two DistOPF case directories compared table by table (EXPORT_MAPPING.md D8).

Rows are matched by bus name, not id, because two converters number buses differently: a bus_data row by its
``name``, a gen, bat or cap row by its bus's name (``id``: upstream names a gen row after a device), a branch or
regulator row by its (from, to) bus names. A column is compared only when both cases have it,
and the ids are not compared at all. A blank numeric cell reads as 0, as DistOPF reads the columns where it matters,
and ``phases`` is compared as a set of letters.
"""
from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

#: the tables compared, each by the key its rows are matched on
BUS_TABLES = ("bus_data", "gen_data", "bat_data", "cap_data")
PAIR_TABLES = ("branch_data", "reg_data")
#: bus numbering, not compared (rows are matched by name)
IDS = ("id", "fb", "tb", "from_name", "to_name")


def read_case(directory: Path) -> dict[str, pd.DataFrame]:
    """Table name -> its rows indexed by name or by (from, to) names; a missing or empty table is left out."""
    tables = {name: pd.read_csv(directory / f"{name}.csv") for name in (*BUS_TABLES, *PAIR_TABLES)
              if (directory / f"{name}.csv").exists()}
    tables = {name: table for name, table in tables.items() if len(table)}
    bus_names = dict(zip(tables["bus_data"]["id"], tables["bus_data"]["name"].astype(str)))
    for name, table in tables.items():
        if name in PAIR_TABLES:
            pairs = [(bus_names[fb], bus_names[tb]) for fb, tb in zip(table["fb"], table["tb"])]
            tables[name] = table.set_index(pd.MultiIndex.from_tuples(pairs, names=["from", "to"]))
        elif name == "bus_data":
            tables[name] = table.set_index(table["name"].astype(str))
        else:
            tables[name] = table.set_index(pd.Index([bus_names[bus_id] for bus_id in table["id"]], name="bus"))
    return tables


def same_value(column: str, first, second, rel: float) -> bool:
    if column == "phases":
        return set(str(first)) == set(str(second))
    try:
        first, second = float(first), float(second)
    except ValueError:
        return str(first) == str(second)
    first, second = (0.0 if math.isnan(value) else value for value in (first, second))
    return math.isclose(first, second, rel_tol=rel, abs_tol=1e-12)


def differences(first: dict[str, pd.DataFrame], second: dict[str, pd.DataFrame], rel: float = 1e-9,
                rel_by_column: dict[str, float] | None = None) -> set[tuple]:
    """Every (table, row, column) where the cases differ: ``column`` is ``"row"`` for a row only one case has.
    Numbers match within ``rel``, or the column's own tolerance in ``rel_by_column``."""
    rel_by_column = rel_by_column or {}
    found = set()
    for table in sorted(set(first) | set(second)):
        rows_first, rows_second = first.get(table), second.get(table)
        index_first = set() if rows_first is None else set(rows_first.index)
        index_second = set() if rows_second is None else set(rows_second.index)
        found |= {(table, row, "row") for row in index_first ^ index_second}
        if rows_first is None or rows_second is None:
            continue
        columns = [column for column in rows_first.columns if column in rows_second.columns and column not in IDS]
        for row in index_first & index_second:
            for column in columns:
                tolerance = rel_by_column.get(column, rel)
                if not same_value(column, rows_first.at[row, column], rows_second.at[row, column], tolerance):
                    found.add((table, row, column))
    return found
