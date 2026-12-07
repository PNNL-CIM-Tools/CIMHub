"""Regenerate the CIM of every export atom from its DSS deck: ``uv run python cimhub_distopf/tests/atoms/regenerate.py``.

Each ``<table>/<case>.dss`` goes through the OpenDSS reader and importer, and the ``.cimtbl`` artifact is written to
``<table>/<case>/`` (master ``<case>.cimtbl`` plus its parts). The tests load that artifact with cimtables alone, so
cimhub_distopf does not depend on cimhub_opendss; this script is the one place the two meet. Review the diff.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from cimhub_core.cimtbl_testing import cim_scope
from cimhub_opendss import DssImporter, DssReader

ATOMS = Path(__file__).parent


def regenerate(deck: Path) -> Path:
    """Write ``deck``'s artifact into ``<deck without .dss>/``, replacing what was there."""
    directory = deck.with_suffix("")
    if directory.exists():
        shutil.rmtree(directory)
    with cim_scope():
        DssImporter(deck.stem).to_cim(DssReader(deck).read_all(), artifact_dir=directory)
    return directory


if __name__ == "__main__":
    for deck in sorted(ATOMS.glob("*/*.dss")):
        print(regenerate(deck).relative_to(ATOMS))
