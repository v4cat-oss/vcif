"""Shared fixtures for vcif tests."""
from __future__ import annotations

import json
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[3]
EXAMPLES_DIR = REPO_ROOT / 'docs' / 'examples'


def load_example(name: str) -> dict:
    return json.loads((EXAMPLES_DIR / name).read_text())


@pytest.fixture
def agda_import_doc() -> dict:
    return load_example('agda-import.json')


@pytest.fixture
def hf_dbe_closure_doc() -> dict:
    return load_example('hf-dbe-closure.json')


@pytest.fixture
def minimal_snapshot() -> dict:
    return {
        'vcif_version': '1.0',
        'kind': 'v4cat.snapshot',
        'id': 'vcif:test:minimal',
        'metadata': {'title': 'Minimal test snapshot'},
        'scope': {'universe': 'U-test', 'policy': 'open'},
        'vocabulary': {
            'node_kinds': [
                {'id': 'test-node', 'label': 'Test node'},
            ],
            'edge_kinds': [
                {'id': 'test-edge', 'label': 'Test edge'},
            ],
            'cell_kinds': ['00', '01', '10', '11'],
        },
        'nodes': [
            {'id': 'a', 'label': 'A', 'kind': 'test-node'},
            {'id': 'b', 'label': 'B', 'kind': 'test-node'},
        ],
        'edges': [
            {'source': 'a', 'target': 'b', 'kind': 'test-edge'},
        ],
    }
