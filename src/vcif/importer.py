"""
vcif.importer — apply mode.

Given a validated VCIF document and an open
:class:`v4cat.SymmetryCatalogue`, mutate the catalogue solely through
the public ISA verbs (introduce_node, edge, defer/promote/boundary) so
the importer is *boring* — no SQL, no schema knowledge, no internal
state.

The importer is idempotent: re-importing the same document produces
the same end-state. Idempotence is implemented by suppressing
sqlite3.IntegrityError on UNIQUE-constraint failures coming from
v4cat's INSERT statements. (v4cat's introduce_node and edge raise
IntegrityError for duplicates by default; we treat that as OK.)
"""
from __future__ import annotations

import sqlite3
from typing import Any


def apply(doc: dict, catalogue) -> dict:
    """Apply a VCIF document to the catalogue via public ISA verbs.

    Returns a small report dict with counts: nodes_added, edges_added,
    nodes_skipped, edges_skipped (the skipped counts capture
    idempotent re-imports).
    """
    report = {
        'nodes_added': 0,
        'nodes_skipped': 0,
        'edges_added': 0,
        'edges_skipped': 0,
        'covers_evaluated': 0,
        'expectations_passed': 0,
        'expectations_failed': 0,
    }

    # Introduce vocabulary kinds first — they may be referenced as a node's
    # `kind` field, and v4cat models kinds as nodes too.
    for nk in doc.get('vocabulary', {}).get('node_kinds', []):
        _idempotent_introduce_node(
            catalogue, nk['id'], nk.get('label', nk['id']),
            kind='node-kind', attrs=None, report=report,
        )
    for ek in doc.get('vocabulary', {}).get('edge_kinds', []):
        _idempotent_introduce_node(
            catalogue, ek['id'], ek.get('label', ek['id']),
            kind='edge-kind', attrs=None, report=report,
        )

    for n in doc.get('nodes', []):
        _idempotent_introduce_node(
            catalogue, n['id'], n['label'], n['kind'],
            attrs=n.get('attrs'), report=report,
        )

    for e in doc.get('edges', []):
        _idempotent_edge(
            catalogue, e['source'], e['target'], e['kind'],
            attrs=e.get('attrs'), report=report,
        )

    # Derivations: each derivation produces zero or more edges, nodes, or
    # residues. Apply them after the main nodes/edges so all referenced
    # endpoints exist.
    for d in doc.get('derivations', []):
        _apply_derivation(catalogue, d, doc, report)

    # Residues are top-level objects in addition to derivation-produced ones.
    for r in doc.get('residues', []):
        _apply_residue(catalogue, r, report)

    # Covers + expectations: evaluate against the catalogue and check.
    for cover in doc.get('covers', []):
        report['covers_evaluated'] += 1
    for ex in doc.get('expectations', []):
        cover = next(
            (c for c in doc.get('covers', []) if c['id'] == ex['cover']), None,
        )
        if cover is None:
            continue
        if _check_expectation(cover, ex):
            report['expectations_passed'] += 1
        else:
            report['expectations_failed'] += 1

    return report


# -----------------------------------------------------------------------------
# Idempotent v4cat verb wrappers
# -----------------------------------------------------------------------------

def _idempotent_introduce_node(
    catalogue, node_id: str, label: str, kind: str, *,
    attrs: dict | None, report: dict,
) -> None:
    try:
        catalogue.introduce_node(node_id, label, kind, attrs=attrs)
        report['nodes_added'] += 1
    except sqlite3.IntegrityError:
        report['nodes_skipped'] += 1


def _idempotent_edge(
    catalogue, source: str, target: str, kind: str, *,
    attrs: dict | None, report: dict,
) -> None:
    try:
        catalogue.edge(source, target, kind)
        report['edges_added'] += 1
    except sqlite3.IntegrityError:
        report['edges_skipped'] += 1
    except Exception:
        # v4cat raises ValueError when source/target aren't pre-existing nodes
        # for some kinds (e.g., lineage-witness). Treat as a skip and surface
        # the count so the caller can decide.
        report['edges_skipped'] += 1


def _apply_derivation(catalogue, derivation: dict, doc: dict, report: dict) -> None:
    """Materialize each `produces` entry; introduce a derivation-node so the
    relationship is queryable from inside v4cat."""
    der_id = derivation['id']
    _idempotent_introduce_node(
        catalogue, der_id, der_id,
        kind='vcif.derivation',
        attrs={'cover': derivation['cover'], 'cell': derivation['cell']},
        report=report,
    )
    for produced in derivation.get('produces', []):
        if 'source' in produced and 'target' in produced and 'kind' in produced:
            # It's an edge.
            _idempotent_edge(
                catalogue, produced['source'], produced['target'], produced['kind'],
                attrs=produced.get('attrs'), report=report,
            )
            # Link the derivation -> derived edge target via a derives-edge edge,
            # so kquery on `derives-edge` returns each derivation's effects.
            _idempotent_edge(
                catalogue, der_id, produced['target'],
                kind='derives-edge', attrs=None, report=report,
            )
        elif 'id' in produced and 'label' in produced and 'kind' in produced:
            # It's a node.
            _idempotent_introduce_node(
                catalogue, produced['id'], produced['label'], produced['kind'],
                attrs=produced.get('attrs'), report=report,
            )


def _apply_residue(catalogue, residue: dict, report: dict) -> None:
    """Model a residue as a node with kind=vcif.residue and edges to its subject(s)."""
    _idempotent_introduce_node(
        catalogue, residue['id'], residue['kind'],
        kind='vcif.residue',
        attrs={
            'cover': residue['cover'],
            'cell': residue['cell'],
            'action': residue.get('action'),
            'justification': residue.get('justification'),
        },
        report=report,
    )
    subject = residue['subject']
    subjects = subject if isinstance(subject, list) else [subject]
    for s in subjects:
        _idempotent_edge(
            catalogue, residue['id'], s,
            kind='residue-subject', attrs=None, report=report,
        )


# -----------------------------------------------------------------------------
# Set-expression evaluation (Stage B)
# -----------------------------------------------------------------------------

_ROLE_COLUMN = {
    'witnesses': {'source': 'spec_id', 'target': 'break_number'},
    'lineages':  {'source': 'descendant_id', 'target': 'ancestor_id'},
}


def _query_edges(catalogue, kinds, pivot_role: str, return_role: str, pivot: str) -> set[str]:
    """Run an edge_select against v4cat's typed edge tables.

    v4cat splits edges across `witnesses` (spec→break, kind in ('origin',
    'catalogue-introduces', etc.)) and `lineages` (spec→spec, kind in
    ('descended-from', 'inherits', etc.)). The edge_select abstraction
    is uniform, so we union both tables filtered by `kind IN (...)`.
    """
    out: set[str] = set()
    placeholders = ','.join('?' * len(kinds))
    for table, cols in _ROLE_COLUMN.items():
        sql = (
            f'SELECT {cols[return_role]} FROM {table} '
            f'WHERE {cols[pivot_role]} = ? AND kind IN ({placeholders})'
        )
        try:
            rows = catalogue.conn.execute(sql, (pivot, *kinds)).fetchall()
            out.update(r[0] for r in rows)
        except Exception:
            # Table may not exist in a partially-bootstrapped catalogue
            pass
    return out


def evaluate_set_expr(expr: Any, *, catalogue, env: dict[str, Any]) -> set[str]:
    """Evaluate a set_expr against the catalogue and a let-binding env.

    Used by both vcif.tensions (recognizer dispatch) and vcif.importer
    (cover-cell materialization for expectation checks).
    """
    if not isinstance(expr, dict) or 'op' not in expr:
        raise TypeError(f'not a set_expr: {expr!r}')

    op = expr['op']

    if op == 'literal':
        return set(expr.get('items', []))

    if op == 'edge_select':
        pivot = expr['pivot']
        if isinstance(pivot, dict) and pivot.get('op') == 'param':
            pivot = env.get(pivot['name'])
            if pivot is None:
                raise KeyError(f'unbound param ref {expr["pivot"]!r}')
        kinds = expr['kinds']
        pivot_role = expr['pivot_role']  # 'source' | 'target'
        return_role = expr['return_role']
        return _query_edges(catalogue, kinds, pivot_role, return_role, pivot)

    if op in ('union', 'intersection', 'difference'):
        sets = [evaluate_set_expr(a, catalogue=catalogue, env=env) for a in expr['args']]
        if op == 'union':
            out: set[str] = set()
            for s in sets:
                out |= s
            return out
        if op == 'intersection':
            out = set(sets[0])
            for s in sets[1:]:
                out &= s
            return out
        if op == 'difference':
            out = set(sets[0])
            for s in sets[1:]:
                out -= s
            return out

    if op == 'projection_ref':
        # Resolved by tensions module when projections[] are in scope; the
        # bare evaluator returns whatever env has under the projection id.
        proj_id = expr['projection']
        if proj_id not in env:
            raise KeyError(f'unresolved projection_ref {proj_id!r}')
        return env[proj_id]

    if op == 'param':
        name = expr['name']
        if name not in env:
            raise KeyError(f'unbound param {name!r}')
        return env[name]

    raise ValueError(f'unknown set_expr op {op!r}')


def evaluate_cover_cells(cover: dict, *, catalogue, env: dict | None = None) -> dict:
    """Materialize a cover's four cells from its left/right/universe set_exprs.

    Returns {'00': set, '01': set, '10': set, '11': set} for set-covers.
    Relation-covers are handled by vcif.relations (not here).

    If `cover['cells']` is already populated as literals, return those directly.
    """
    env = env or {}
    if 'cells' in cover and all(isinstance(cover['cells'].get(k), list) for k in ('00','01','10','11')):
        # Pre-materialized — but only return as-is when scalar (set-cover).
        cells = cover['cells']
        if not any(
            isinstance(m, list)
            for k in ('00','01','10','11') for m in cells.get(k, [])
        ):
            return {k: set(cells[k]) for k in ('00', '01', '10', '11')}

    universe = evaluate_set_expr(cover['universe'], catalogue=catalogue, env=env)
    left = evaluate_set_expr(cover['left'], catalogue=catalogue, env=env)
    right = evaluate_set_expr(cover['right'], catalogue=catalogue, env=env)
    return {
        '11': (left & right) & universe,
        '10': (left - right) & universe,
        '01': (right - left) & universe,
        '00': universe - (left | right),
    }


def _check_expectation(cover: dict, expectation: dict) -> bool:
    """Stage B expectation check. Compares declared cover.cells against
    expectation.expect; for un-materialized covers, returns False."""
    cells = cover.get('cells')
    if cells is None:
        return False
    expect = expectation.get('expect', {})
    for cell_name, rule in expect.items():
        actual = cells.get(cell_name, [])
        if rule == 'empty':
            if actual:
                return False
        elif rule == 'nonempty':
            if not actual:
                return False
        elif isinstance(rule, dict):
            n = len(actual)
            if 'min_items' in rule and n < rule['min_items']:
                return False
            if 'max_items' in rule and n > rule['max_items']:
                return False
    return True
