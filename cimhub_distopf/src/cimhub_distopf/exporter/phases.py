"""CIM phases as DistOPF's phase tokens: ``a``, ``b``, ``c``, and ``s1``, ``s2`` on a split-phase secondary (D9)."""
from __future__ import annotations

import re

import cimprofiles.cim18.cim18v17 as cim

from cimhub_core.getters import describe

PHASE_LETTER = {cim.SinglePhaseKind.A: "a", cim.SinglePhaseKind.B: "b", cim.SinglePhaseKind.C: "c"}
#: the legs of a split-phase secondary
LEG = {cim.SinglePhaseKind.s1: "s1", cim.SinglePhaseKind.s2: "s2"}
TOKEN = {**PHASE_LETTER, **LEG}
#: every token, in the order DistOPF writes a ``phases`` string
TOKENS = ("a", "b", "c", "s1", "s2")


def phase_letters(phases, equipment) -> list[str]:
    """The a/b/c conductors in conductor order, the neutral left out. s1/s2 raise: the equipment is one DistOPF has
    no place for on a secondary (D9-4)."""
    letters = []
    for phase in phases:
        if phase is cim.SinglePhaseKind.N:
            continue
        if phase not in PHASE_LETTER:
            raise ValueError(f"{describe(equipment)}: on split-phase conductor {phase.value}; DistOPF has no "
                             f"{type(equipment).__name__} on a secondary (D9-4)")
        letters.append(PHASE_LETTER[phase])
    return letters


def phase_tokens(phases) -> list[str]:
    """The a/b/c and s1/s2 conductors in conductor order, the neutral left out."""
    return [TOKEN[phase] for phase in phases if phase is not cim.SinglePhaseKind.N]


def is_split(phases) -> bool:
    return any(phase in LEG for phase in phases)


def phases_text(tokens: list[str]) -> str:
    return "".join(token for token in TOKENS if token in tokens)


def tokens_of(text: str) -> list[str]:
    """A ``phases`` string's tokens: ``"s1s2"`` is s1 and s2, ``"ac"`` is a and c."""
    return re.findall(r"s1|s2|[abc]", text)
