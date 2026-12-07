"""A CIM feeder as a ``cimtopology.core.Network``, for ``cimtopology.core.Topology``: ``sort()`` (a bus-branch
format's bus order and from -> to orientation), ``islands()``, ``voltage_zones()`` and ``gaps()`` (skill
`export-getters`).

Buses are ConnectivityNode mRIDs and equipment is named by its mRID:

- sources: every EnergySource, on its one terminal's node;
- branches: every ACLineSegment, Switch (and subclass), SeriesCompensator and AutoTransformer, between its two
  terminals' nodes in ``sequenceNumber`` order. An AutoTransformer (a regulator) keeps the voltage, so its two
  sides are one voltage zone. A switch is open by ``get_switch_state(which=)``; ``sort()`` gives it role
  ``open`` and leaves it unoriented, and ``voltage_zones()`` still joins its sides;
- transformers: every PowerTransformer, one coil per end in ``endNumber`` order, on its terminal's node and phase
  conductors (the neutral left out).

Equipment that ``get_in_service(which=)`` says is out of service is left out; unset is in service. Every
ConnectivityNode is listed, so ``gaps()`` names the buses no equipment reaches. Equipment comes in graph order.

``Source.kv``/``system`` and ``Coil.kv``/``connection`` are inputs to ``cimtopology.core.walk``, which gives a
native network its voltages before CIM exists. CIM already holds every bus's BaseVoltage
(``getters.base_voltage``), so they are None here and ``walk`` on this network raises (UPSTREAM_REQUESTS U22).
"""

from __future__ import annotations

import cimprofiles.cim18.cim18v17 as cim
from cimtopology.core import Branch, Coil, Network, Source, Transformer

from cimhub_core.getters import describe
from cimhub_core.getters.in_service import SERVICE_ATTRIBUTE, get_in_service
from cimhub_core.getters.switch_state import get_switch_state
from cimhub_core.getters.terminals import get_terminal_nodes, get_terminal_phases

#: equipment that joins two buses and keeps the voltage, with its subclasses
BRANCH_CLASSES = (cim.ACLineSegment, cim.Switch, cim.SeriesCompensator, cim.AutoTransformer)


def get_feeder_network(network, *, which: str) -> Network:
    """The network's sources, branches and transformers (module docstring), with switch state and in-service
    status both read as ``which`` ('actual' or 'normal'; no default, as ``get_switch_state``). Raises when a
    source has other than one terminal, a branch other than two, or a terminal no ConnectivityNode."""
    if which not in SERVICE_ATTRIBUTE:
        raise ValueError(f"which must be one of {sorted(SERVICE_ATTRIBUTE)}, not {which!r}")
    sources, branches, transformers = [], [], []
    for cim_class, objects in network.graph.items():
        if not issubclass(cim_class, (cim.EnergySource, *BRANCH_CLASSES, cim.PowerTransformer)):
            continue
        for equipment in objects.values():
            if get_in_service(equipment, which=which) is False:
                continue
            if isinstance(equipment, cim.EnergySource):
                sources.append(_source(equipment))
            elif isinstance(equipment, BRANCH_CLASSES):
                branches.append(_branch(equipment, which))
            else:
                transformers.append(_transformer(equipment))
    nodes = tuple(node.mRID for node in network.graph.get(cim.ConnectivityNode, {}).values())
    return Network(sources=tuple(sources), branches=tuple(branches), transformers=tuple(transformers), nodes=nodes)


def _source(source: cim.EnergySource) -> Source:
    nodes = get_terminal_nodes(source)
    if len(nodes) != 1:
        raise ValueError(f"{describe(source)}: has {len(nodes)} terminals, not one")
    return Source(bus=nodes[0].mRID, kv=None, system=None)


def _branch(equipment, which: str) -> Branch:
    nodes = get_terminal_nodes(equipment)
    if len(nodes) != 2:
        raise ValueError(f"{describe(equipment)}: has {len(nodes)} terminals, not two")
    is_switch = isinstance(equipment, cim.Switch)
    is_open = get_switch_state(equipment, which=which) if is_switch else False
    return Branch(equipment.mRID, nodes[0].mRID, nodes[1].mRID, switch=is_switch, open=is_open)


def _transformer(transformer: cim.PowerTransformer) -> Transformer:
    ends = sorted(transformer.PowerTransformerEnd, key=lambda end: end.endNumber)
    if not ends:
        raise ValueError(f"{describe(transformer)}: has no PowerTransformerEnds")
    coils = []
    for end in ends:
        terminal = end.Terminal
        if terminal is None or terminal.ConnectivityNode is None:
            raise ValueError(f"{describe(end)} of {describe(transformer)}: has no connected Terminal")
        conductors = frozenset(phase for phase in get_terminal_phases(terminal) if phase is not cim.SinglePhaseKind.N)
        coils.append(Coil(bus=terminal.ConnectivityNode.mRID, kv=None, connection=None, conductors=conductors))
    return Transformer(transformer.mRID, tuple(coils))
