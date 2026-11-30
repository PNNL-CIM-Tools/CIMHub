"""RATE1..RATE12 of a rated device, and whether a case's ratings are currents (``EXPORT_MAPPING.md#ratings``).

RATEn is the limit whose type has the importer's mRID ``olt_rate<n>`` (RAW-9), or, when the caller passes
``rating_sets`` (OperationalLimitType mRID -> n), the type it maps to n; a type outside it raises. The ratings are in MVA
(``ApparentPowerLimit``) or "current expressed as MVA" (``CurrentLimit``: NXFRAT / XFRRAT 1, RATEn = sqrt(3) x kV x
kA on the device's BaseVoltage). One device or one case holding both kinds raises. A transformer's ratings are per
winding, on its terminals (``terminal``).
"""

from __future__ import annotations

import re

import cimprofiles.cim18.cim18v17 as cim

from cimhub_core.getters import describe
from cimhub_core.getters.base_voltage import get_base_voltage
from cimhub_core.getters.limits_by_type import get_limits_by_type
from cimhub_raw.importer.cimtbl.derived import rating_from_ka
from cimhub_raw.importer.cimtbl.ratings import RATING_SETS

RATING_TYPE = re.compile(r"olt_rate(\d+)")  # the importer's rating-set OperationalLimitTypes (RAW-9)


def rating_set_number(limit_type: cim.OperationalLimitType, rating_sets: dict[str, int] | None) -> int | None:
    """n of a rating-set type: ``rating_sets[mRID]`` when the caller names the sets, else the n of the importer's
    ``olt_rate<n>``; None for another type."""
    if rating_sets is not None:
        return rating_sets.get(limit_type.mRID)
    match = RATING_TYPE.fullmatch(limit_type.mRID)
    return None if match is None else int(match.group(1))


def check_rating_sets(rating_sets: dict[str, int] | None) -> None:
    """A caller's ``rating_sets`` maps OperationalLimitType mRIDs to distinct sets 1..12."""
    if rating_sets is None:
        return
    numbers = list(rating_sets.values())
    if any(not 1 <= number <= RATING_SETS for number in numbers) or len(set(numbers)) != len(numbers):
        raise ValueError(f"rating_sets {rating_sets}: each type needs its own set 1..{RATING_SETS}")


def device_limits(device, terminal=None) -> tuple[type | None, dict]:
    """The device's rating kind (``ApparentPowerLimit``, ``CurrentLimit`` or None) and its limits by type, in MVA or
    kA: all of them, or those on ``terminal``."""
    power = get_limits_by_type(device, cim.ApparentPowerLimit, "MVA", terminal=terminal)
    current = get_limits_by_type(device, cim.CurrentLimit, "kA", terminal=terminal)
    if power and current:
        raise ValueError(f"{describe(device)}: holds both ApparentPowerLimits and CurrentLimits; RAW's ratings are "
                         "one or the other")
    if current:
        return cim.CurrentLimit, current
    return (cim.ApparentPowerLimit if power else None), power


def ratings_in_current(devices, *, per_terminal: bool = False) -> bool:
    """True when the devices' ratings are CurrentLimits (NXFRAT / XFRRAT 1); False for ApparentPowerLimits or none.
    Both kinds among the devices raise. ``per_terminal``: each terminal's ratings are its own (a transformer's
    windings)."""
    first_of_kind: dict[type, object] = {}
    rated = [(device, terminal) for device in devices
             for terminal in (device.Terminals if per_terminal else [None])]
    for device, terminal in rated:
        kind, _ = device_limits(device, terminal)
        if kind is not None:
            first_of_kind.setdefault(kind, device)
    if len(first_of_kind) > 1:
        raise ValueError(f"ratings in MVA ({describe(first_of_kind[cim.ApparentPowerLimit])}) and in current "
                         f"({describe(first_of_kind[cim.CurrentLimit])}) in one case; RAW's units flag is one or "
                         "the other")
    return cim.CurrentLimit in first_of_kind


def device_ratings(device, rating_sets: dict[str, int] | None, terminal=None) -> list[float]:
    """RATE1..RATE12, 0 where the device (or its ``terminal``) has no limit of that set; a current is on the
    device's, or the terminal's node's, BaseVoltage. A limit of a type that is no rating set raises."""
    kind, limits = device_limits(device, terminal)
    ratings = [0.0] * RATING_SETS
    base = device if terminal is None else terminal.TopologicalNode
    base_kv = get_base_voltage(base, "kV", form="LL") if kind is cim.CurrentLimit else None
    for limit_type, value in limits.items():
        number = rating_set_number(limit_type, rating_sets)
        if number is None or not 1 <= number <= RATING_SETS:
            sets = f"olt_rate1..olt_rate{RATING_SETS}" if rating_sets is None else f"in rating_sets {rating_sets}"
            raise ValueError(f"{describe(device)}: limit type {describe(limit_type)} is not a rating set {sets}")
        ratings[number - 1] = rating_from_ka(value, base_kv) if kind is cim.CurrentLimit else value
    return ratings
