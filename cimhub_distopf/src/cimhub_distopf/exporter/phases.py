"""CIM phases as DistOPF's a/b/c letters."""
from __future__ import annotations

import cimprofiles.cim18.cim18v17 as cim

from cimhub_core.getters import describe

PHASE_LETTER = {cim.SinglePhaseKind.A: "a", cim.SinglePhaseKind.B: "b", cim.SinglePhaseKind.C: "c"}


def phase_letters(phases, equipment) -> list[str]:
    """The a/b/c conductors in conductor order, the neutral left out; s1/s2 raise (split phase is D9)."""
    letters = []
    for phase in phases:
        if phase is cim.SinglePhaseKind.N:
            continue
        if phase not in PHASE_LETTER:
            raise ValueError(f"{describe(equipment)}: conductor {phase.value} is split phase, mapped in D9, not yet")
        letters.append(PHASE_LETTER[phase])
    return letters


def phases_text(letters: list[str]) -> str:
    return "".join(letter for letter in "abc" if letter in letters)
