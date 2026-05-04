"""Semantic-validator tests — one exercise per VCIF spec rule (1-14).

Each rule is exercised in isolation: a doc that violates *only* that
rule is constructed and asserted to produce a SemanticError carrying
the matching rule number.
"""
from __future__ import annotations

import copy

import pytest

from vcif.semantic import (
    SemanticError,
    SemanticValidationError,
    validate_semantics,
)


def _violations_for(doc: dict, rule: int) -> list[SemanticError]:
    try:
        validate_semantics(doc)
    except SemanticValidationError as e:
        return [err for err in e.errors if err.rule == rule]
    return []


def test_clean_doc_passes(minimal_snapshot):
    validate_semantics(minimal_snapshot)


def test_rule_1_node_uniqueness(minimal_snapshot):
    minimal_snapshot['nodes'].append(
        {'id': 'a', 'label': 'A duplicate', 'kind': 'test-node'},
    )
    # Note: JSON Schema's uniqueItems checks dict-equality; same id with
    # different label is shape-valid but semantic-invalid.
    assert _violations_for(minimal_snapshot, 1)


def test_rule_2_edge_endpoint_resolution(minimal_snapshot):
    minimal_snapshot['scope']['policy'] = 'bounded-by-document'
    minimal_snapshot['edges'][0]['source'] = 'no-such-node'
    assert _violations_for(minimal_snapshot, 2)


def test_rule_2_open_policy_doesnt_fire(minimal_snapshot):
    minimal_snapshot['scope']['policy'] = 'open'
    minimal_snapshot['edges'][0]['source'] = 'external-node-not-in-doc'
    # Open policy treats unknown IDs as valid externals.
    assert not _violations_for(minimal_snapshot, 2)


def test_rule_3_undeclared_node_kind(minimal_snapshot):
    minimal_snapshot['nodes'][0]['kind'] = 'undeclared-kind'
    assert _violations_for(minimal_snapshot, 3)


def test_rule_4_undeclared_edge_kind(minimal_snapshot):
    minimal_snapshot['edges'][0]['kind'] = 'undeclared-edge-kind'
    assert _violations_for(minimal_snapshot, 4)


def test_rule_5_cell_member_outside_universe(minimal_snapshot):
    minimal_snapshot['covers'] = [{
        'id': 'cover:test',
        'universe': {'op': 'literal', 'items': ['a', 'b']},
        'left': {'op': 'literal', 'items': ['a']},
        'right': {'op': 'literal', 'items': ['b']},
        'cells': {
            '00': [], '01': ['b'], '10': ['a'], '11': ['c'],
        },
    }]
    assert _violations_for(minimal_snapshot, 5)


def test_rule_6_cell_overlap(minimal_snapshot):
    minimal_snapshot['covers'] = [{
        'id': 'cover:test',
        'universe': {'op': 'literal', 'items': ['a', 'b']},
        'left': {'op': 'literal', 'items': ['a']},
        'right': {'op': 'literal', 'items': ['b']},
        'cells': {
            '00': [], '01': ['b'], '10': ['a', 'b'], '11': [],
        },
    }]
    assert _violations_for(minimal_snapshot, 6)


def test_rule_7_cells_dont_partition_universe(minimal_snapshot):
    minimal_snapshot['covers'] = [{
        'id': 'cover:test',
        'universe': {'op': 'literal', 'items': ['a', 'b', 'c']},
        'left': {'op': 'literal', 'items': ['a']},
        'right': {'op': 'literal', 'items': ['b']},
        'cells': {
            '00': [], '01': ['b'], '10': ['a'], '11': [],
        },
    }]
    # 'c' not in any cell.
    assert _violations_for(minimal_snapshot, 7)


def test_rule_8_set_cover_with_tuple_cell(minimal_snapshot):
    minimal_snapshot['covers'] = [{
        'id': 'cover:test',
        'kind': 'set-cover',
        'universe': {'op': 'literal', 'items': ['a']},
        'left': {'op': 'literal', 'items': ['a']},
        'right': {'op': 'literal', 'items': ['a']},
        'cells': {
            '00': [], '01': [], '10': [], '11': [['a', 'b']],
        },
    }]
    assert _violations_for(minimal_snapshot, 8)


def test_rule_9_projection_missing_cells(minimal_snapshot):
    minimal_snapshot['covers'] = [{
        'id': 'cover:test',
        'universe': {'op': 'literal', 'items': []},
        'left': {'op': 'literal', 'items': []},
        'right': {'op': 'literal', 'items': []},
        'cells': {'00': [], '01': [], '10': [], '11': []},
    }]
    minimal_snapshot['projections'] = [{
        'id': 'projection:test',
        'source': 'cover:test',
        'kind': 'cell-union',
        # missing 'cells'
    }]
    assert _violations_for(minimal_snapshot, 9)


def test_rule_10_derived_edge_pointing_at_no_derivation(minimal_snapshot):
    minimal_snapshot['edges'].append({
        'source': 'a', 'target': 'b', 'kind': 'test-edge',
        'derived_by': 'derivation:does-not-exist',
    })
    assert _violations_for(minimal_snapshot, 10)


def test_rule_11_derivation_cites_unknown_cover(minimal_snapshot):
    minimal_snapshot['derivations'] = [{
        'id': 'derivation:test',
        'by': 'tension:something',
        'cover': 'cover:does-not-exist',
        'cell': '10',
        'produces': [],
    }]
    assert _violations_for(minimal_snapshot, 11)


def test_rule_12_residue_cites_unknown_cover(minimal_snapshot):
    minimal_snapshot['residues'] = [{
        'id': 'residue:test',
        'kind': 'unresolved-reference',
        'cover': 'cover:does-not-exist',
        'cell': '10',
        'subject': 'a',
    }]
    assert _violations_for(minimal_snapshot, 12)


def test_rule_13_forbidden_field_caught_post_load(minimal_snapshot):
    """Even if a custom loader bypassed JSON Schema validation, the
    forbidden-field scan would still trip rule 13."""
    # Bypass schema; inject directly.
    minimal_snapshot['nodes'][0]['attrs'] = {'sql': 'DROP TABLE breaks;'}
    # Note: the schema's `attrs` allows arbitrary string-valued keys, so
    # the JSON Schema layer accepts this. Rule 13 is the safety net.
    errs = _violations_for(minimal_snapshot, 13)
    assert errs


def test_rule_14_expectation_cites_unknown_cover(minimal_snapshot):
    minimal_snapshot['expectations'] = [{
        'id': 'expectation:test',
        'cover': 'cover:does-not-exist',
        'expect': {'10': 'empty'},
    }]
    assert _violations_for(minimal_snapshot, 14)


def test_aggregated_error_message_lists_all(minimal_snapshot):
    """A doc with multiple violations surfaces all of them in one error."""
    minimal_snapshot['nodes'][0]['kind'] = 'undeclared'
    minimal_snapshot['edges'][0]['kind'] = 'undeclared'
    with pytest.raises(SemanticValidationError) as exc:
        validate_semantics(minimal_snapshot)
    rules = {e.rule for e in exc.value.errors}
    assert 3 in rules and 4 in rules
