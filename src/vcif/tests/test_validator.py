"""Shape-validator tests — JSON Schema layer.

Confirms the validator accepts the spec examples and rejects malformed
inputs at the right JSON Pointer.
"""
from __future__ import annotations

import pytest

from vcif.validator import validate_shape, VcifShapeError


def test_minimal_snapshot_passes(minimal_snapshot):
    validate_shape(minimal_snapshot)


def test_agda_import_passes(agda_import_doc):
    validate_shape(agda_import_doc)


def test_hf_dbe_closure_passes(hf_dbe_closure_doc):
    validate_shape(hf_dbe_closure_doc)


def test_missing_top_level_fails(minimal_snapshot):
    del minimal_snapshot['vcif_version']
    with pytest.raises(VcifShapeError):
        validate_shape(minimal_snapshot)


def test_wrong_vcif_version_fails(minimal_snapshot):
    minimal_snapshot['vcif_version'] = '2.0'
    with pytest.raises(VcifShapeError):
        validate_shape(minimal_snapshot)


def test_unknown_kind_fails(minimal_snapshot):
    minimal_snapshot['kind'] = 'v4cat.bogus'
    with pytest.raises(VcifShapeError):
        validate_shape(minimal_snapshot)


def test_invalid_id_pattern_fails(minimal_snapshot):
    minimal_snapshot['nodes'][0]['id'] = '1starts-with-digit'
    with pytest.raises(VcifShapeError):
        validate_shape(minimal_snapshot)


def test_additional_top_level_property_fails(minimal_snapshot):
    minimal_snapshot['surprise'] = 'sql injection here'
    with pytest.raises(VcifShapeError):
        validate_shape(minimal_snapshot)


def test_node_missing_kind_fails(minimal_snapshot):
    del minimal_snapshot['nodes'][0]['kind']
    with pytest.raises(VcifShapeError):
        validate_shape(minimal_snapshot)


def test_edge_missing_target_fails(minimal_snapshot):
    del minimal_snapshot['edges'][0]['target']
    with pytest.raises(VcifShapeError):
        validate_shape(minimal_snapshot)


def test_vocabulary_profile_rejects_nodes(minimal_snapshot):
    minimal_snapshot['kind'] = 'v4cat.vocabulary'
    # Snapshot's nodes are non-empty; vocabulary profile forbids that
    with pytest.raises(VcifShapeError, match='profile v4cat.vocabulary'):
        validate_shape(minimal_snapshot)


def test_recognizer_package_requires_tensions(minimal_snapshot):
    minimal_snapshot['kind'] = 'v4cat.recognizer-package'
    with pytest.raises(VcifShapeError, match='profile v4cat.recognizer-package'):
        validate_shape(minimal_snapshot)


def test_closure_report_requires_covers(minimal_snapshot):
    minimal_snapshot['kind'] = 'v4cat.closure-report'
    with pytest.raises(VcifShapeError, match='profile v4cat.closure-report'):
        validate_shape(minimal_snapshot)
