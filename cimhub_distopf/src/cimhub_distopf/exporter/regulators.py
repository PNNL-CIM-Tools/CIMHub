"""reg_data rows (EXPORT_MAPPING.md D3, DO-7): the tap positions of a transformer row's RatioTapChangers.

DistOPF takes one ratio per tap position, ``1 + tap * (ratio_max - ratio_min) / num_taps``, and FBS multiplies the
from-bus voltage by it toward the to-bus. So every tap changer of a row sits on the to-bus end and agrees on its
range. The TapChangerControl is untranscribed: reg_data has no settings.
"""
from __future__ import annotations

import math

from cimhub_core.getters import describe
from cimhub_core.getters.tap_changer import get_tap_ratio, get_tap_steps
from cimhub_core.getters.transformer import get_transformer_model, get_transformer_units
from cimhub_distopf.exporter.phases import phase_letters, phases_text
from cimhub_distopf.schema import distopf_schema as schema

#: switch_state -> the TapChanger attribute holding the tap position (D3-5)
POSITION = {"actual": "step", "normal": "normalStep"}


def export(context, branch_records: list[schema.BranchRecord]) -> list[schema.RegulatorRecord]:
    """One row per transformer row with a tap changer that moves; ``branch_records`` are in ``context.groups``'
    order."""
    records = []
    for group, branch in zip(context.groups, branch_records, strict=True):
        if str(branch.branch_type) != "transformer":
            continue
        taps = phase_taps(group, branch, context)
        if not taps:
            continue
        letters = sorted(taps)
        ratio_min, ratio_max, num_taps = taps[letters[0]][1]
        for letter in letters[1:]:
            other_min, other_max, other_taps = taps[letter][1]
            if not (math.isclose(other_min, ratio_min) and math.isclose(other_max, ratio_max)
                    and other_taps == num_taps):
                raise ValueError(f"branch {branch.name}: phase {letter}'s tap range ({other_min:g}-{other_max:g}, "
                                 f"{other_taps} taps) differs from phase {letters[0]}'s ({ratio_min:g}-"
                                 f"{ratio_max:g}, {num_taps} taps); DistOPF takes one range per regulator")
        records.append(schema.RegulatorRecord(
            fb=branch.fb, tb=branch.tb, from_name=branch.from_name, to_name=branch.to_name,
            phases=phases_text(letters), ratio_min=ratio_min, ratio_max=ratio_max, num_taps=num_taps,
            **{f"tap_{letter}": position for letter, (position, _) in taps.items()},
        ))
    return records


def phase_taps(group, branch, context) -> dict[str, tuple[int, tuple[float, float, int]]]:
    """Phase letter -> (tap position about neutral, (ratio_min, ratio_max, num_taps)) of each tap changer that moves.
    A tap changer at the from-bus end (D3-3) and two on one phase raise."""
    to_bus = group[0].downstream[0]
    taps = {}
    for row in group:
        transformer = context.equipment[row.name]
        for unit in get_transformer_units(transformer):
            for winding in get_transformer_model(unit, "pu").windings:
                tap = winding.end.RatioTapChanger
                if tap is None:
                    continue
                steps = get_tap_steps(tap)
                if steps.low == steps.high:  # a fixed tap is ratio 1
                    continue
                if winding.end.Terminal.ConnectivityNode.mRID != to_bus:
                    raise ValueError(f"{describe(tap)}: is on the end at the from-bus of branch {branch.name}; "
                                     f"DistOPF's ratio is from the from-bus toward the to-bus")
                position = steps.step if context.switch_state == "actual" else steps.normal
                if position is None:
                    raise ValueError(f"{describe(tap)}: {POSITION[context.switch_state]} is unset, the tap position "
                                     f"switch_state={context.switch_state!r} reads")
                if position != int(position):
                    raise ValueError(f"{describe(tap)}: tap position {position:g} is not a whole step")
                tap_range = (get_tap_ratio(tap, which="low"), get_tap_ratio(tap, which="high"), steps.high - steps.low)
                value = (int(position) - steps.neutral, tap_range)
                for letter in phase_letters(winding.phases, unit):
                    if letter in taps:
                        raise ValueError(f"{describe(tap)}: phase {letter} of branch {branch.name} already has a "
                                         f"tap changer; DistOPF takes one per phase")
                    taps[letter] = value
    return taps
