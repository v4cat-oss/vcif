"""
vcif.relations — tuple- and relation-valued evaluation for relation-covers.

Set-valued covers use :mod:`vcif.importer`'s set_expr evaluator; this
module covers the relation_expr family (relation_literal, edge_relation,
product, ref).

Operates against an open :class:`v4cat.SymmetryCatalogue` for
edge_relation lookups; literals and ref names need only the document
context.
"""
from __future__ import annotations

from typing import Any, Iterable


Tuple = tuple[str, ...]


def evaluate_relation(expr: Any, *, catalogue, env: dict[str, Any]) -> set[Tuple]:
    """Evaluate a relation_expr against the catalogue and the let-binding env.

    `env` maps param names to evaluated values (sets of ids or sets of tuples).
    The result is always a set of tuples; scalar sets in `env` referenced via
    `relation_ref` get lifted to 1-tuples.
    """
    if not isinstance(expr, dict) or 'op' not in expr:
        raise TypeError(f'not a relation_expr: {expr!r}')

    op = expr['op']
    if op == 'relation_literal':
        return {tuple(t) for t in expr['tuples']}

    if op == 'edge_relation':
        kind = expr['kind']
        out: set[Tuple] = set()
        try:
            rows = catalogue.conn.execute(
                'SELECT spec_id, break_number FROM witnesses WHERE kind = ?',
                (kind,),
            ).fetchall()
            out.update((r[0], r[1]) for r in rows)
        except Exception:
            pass
        try:
            rows = catalogue.conn.execute(
                'SELECT descendant_id, ancestor_id FROM lineages WHERE kind = ?',
                (kind,),
            ).fetchall()
            out.update((r[0], r[1]) for r in rows)
        except Exception:
            pass
        return out

    if op == 'product':
        left = _coerce_to_relation(_evaluate_set_or_relation(
            expr['left'], catalogue=catalogue, env=env
        ))
        right = _coerce_to_relation(_evaluate_set_or_relation(
            expr['right'], catalogue=catalogue, env=env
        ))
        return {l + r for l in left for r in right}

    if op == 'ref':
        name = expr['name']
        if name not in env:
            raise KeyError(f'unbound relation ref {name!r}')
        return _coerce_to_relation(env[name])

    raise ValueError(f'unknown relation op {op!r}')


def _evaluate_set_or_relation(expr: Any, *, catalogue, env: dict[str, Any]) -> Any:
    """Dispatch — set ops return set[str]; relation ops return set[tuple]."""
    if isinstance(expr, dict) and expr.get('op') in (
        'relation_literal', 'edge_relation', 'product', 'ref',
    ):
        return evaluate_relation(expr, catalogue=catalogue, env=env)
    # Otherwise it's a set_expr; evaluate via importer's helper.
    from .importer import evaluate_set_expr
    return evaluate_set_expr(expr, catalogue=catalogue, env=env)


def _coerce_to_relation(value: Any) -> set[Tuple]:
    """Lift a set of scalar ids into a set of 1-tuples; pass through tuples."""
    if not value:
        return set()
    sample = next(iter(value))
    if isinstance(sample, tuple):
        return value  # type: ignore[return-value]
    return {(item,) for item in value}
