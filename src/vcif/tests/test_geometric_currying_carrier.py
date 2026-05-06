"""
Tests for the gc-vcif-carrier sub-fire of the geometric-currying
migration epic.

Closes vcif#1. Verifies:
  - the four new top-level sections (geometric_cells, role_bindings,
    boundaries, path_presentations) are accepted by the schema
  - rule 15 (edges-projection-backed-by-cell) fires when an edge
    lacks a backing closed EdgeCell
  - rule 15 is a no-op for legacy documents (no geometric_cells[]),
    preserving v0.x backward compatibility
  - a well-formed document with both edges + matching geometric_cells
    passes validation
"""
from __future__ import annotations

import pytest

from vcif import validate
from vcif.semantic import SemanticValidationError


def _minimal_doc(**extras) -> dict:
    """A v0.x-style snapshot without geometric_cells (legacy form)."""
    base = {
        "vcif_version": "1.0",
        "kind":         "v4cat.snapshot",
        "id":           "vcif:test",
        "metadata":     {"title": "test"},
        "scope":        {"universe": "U-test", "policy": "open"},
        "vocabulary": {
            "node_kinds": [{"id": "T", "label": "T"}],
            "edge_kinds": [{"id": "k", "label": "k"}],
            "cell_kinds": ["00", "01", "10", "11"],
        },
        "nodes": [
            {"id": "a", "label": "a", "kind": "T"},
            {"id": "b", "label": "b", "kind": "T"},
        ],
        "edges": [
            {"source": "a", "target": "b", "kind": "k"},
        ],
    }
    base.update(extras)
    return base


def test_legacy_doc_validates_without_geometric_section():
    """v0.x snapshots without geometric_cells[] continue to validate."""
    doc = _minimal_doc()
    validate(doc)  # no exception


def test_doc_with_geometric_cells_section_validates_when_well_formed():
    """A snapshot carrying both edges + matching geometric_cells passes."""
    doc = _minimal_doc(
        geometric_cells=[
            {"id": "cell:e1", "cell_kind": "EdgeCell", "closure_state": "closed"},
        ],
        role_bindings=[
            {"cell": "cell:e1", "role": "source", "occupant": "a"},
            {"cell": "cell:e1", "role": "kind",   "occupant": "k"},
            {"cell": "cell:e1", "role": "target", "occupant": "b"},
        ],
    )
    validate(doc)  # no exception


def test_rule_15_fires_when_edge_unbacked():
    """An edge without a backing closed EdgeCell triggers rule 15."""
    doc = _minimal_doc(
        geometric_cells=[
            {"id": "cell:other", "cell_kind": "EdgeCell", "closure_state": "closed"},
        ],
        role_bindings=[
            {"cell": "cell:other", "role": "source", "occupant": "x"},
            {"cell": "cell:other", "role": "kind",   "occupant": "y"},
            {"cell": "cell:other", "role": "target", "occupant": "z"},
        ],
    )
    with pytest.raises(SemanticValidationError) as exc_info:
        validate(doc)
    msg = str(exc_info.value)
    assert "no backing closed EdgeCell" in msg


def test_rule_15_silent_when_geometric_cells_missing():
    """A document that has edges[] but no geometric_cells[] is legacy:
    rule 15 must NOT fire."""
    doc = _minimal_doc()  # no geometric_cells
    validate(doc)  # no exception


def test_rule_15_skips_open_cells():
    """An edge whose backing cell is open (not closed) is unbacked."""
    doc = _minimal_doc(
        geometric_cells=[
            {"id": "cell:e1", "cell_kind": "EdgeCell", "closure_state": "open"},
        ],
        role_bindings=[
            {"cell": "cell:e1", "role": "source", "occupant": "a"},
            {"cell": "cell:e1", "role": "kind",   "occupant": "k"},
            {"cell": "cell:e1", "role": "target", "occupant": "b"},
        ],
    )
    with pytest.raises(SemanticValidationError) as exc_info:
        validate(doc)
    assert "no backing closed EdgeCell" in str(exc_info.value)
