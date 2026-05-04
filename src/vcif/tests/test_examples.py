"""End-to-end tests for the writeup's two canonical examples."""
from __future__ import annotations

from vcif import validate, evaluate_cover_cells
from vcif.semantic import validate_semantics


def test_agda_import_passes_full_validation(agda_import_doc):
    """§18 example — import-style snapshot with vocabulary, nodes, edges only."""
    validate(agda_import_doc)


def test_hf_dbe_closure_passes_full_validation(hf_dbe_closure_doc):
    """§19 example — closure-report with cover + expectation."""
    validate(hf_dbe_closure_doc)


def test_hf_dbe_cover_cells_match_declared(hf_dbe_closure_doc):
    """The declared cover.cells in the writeup's closure example partitions
    the universe correctly: {11: claim, others: empty}."""
    cover = hf_dbe_closure_doc['covers'][0]
    cells = cover['cells']
    assert cells['11'] == ['CLAIM-DBE-produces-shadows']
    assert cells['00'] == []
    assert cells['01'] == []
    assert cells['10'] == []


def test_hf_dbe_expectations_pass(hf_dbe_closure_doc):
    """Spec §17 expectation evaluates: 00, 01, 10 empty per cover.cells."""
    from vcif.importer import _check_expectation
    cover = hf_dbe_closure_doc['covers'][0]
    expectation = hf_dbe_closure_doc['expectations'][0]
    assert _check_expectation(cover, expectation) is True
