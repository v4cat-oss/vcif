"""
vcif.tensions — cell_action interpreter for VCIF tensions.

A *tension* in VCIF is a declarative specification of:

  1. parameters (typed: Node / EdgeKind / NodeKind / Set / Relation),
  2. an optional list of let-bindings (named subexpressions),
  3. a body cover (the v4cat kquery the tension reduces to),
  4. an optional list of cell_actions — what to do for each non-empty cell.

This module evaluates a tension against a v4cat catalogue + a parameter
binding map, materializes its cover cells, and runs each cell_action's
corresponding ISA verb. The supported actions are:

  * derive-edge      → catalogue.edge(...)
  * record-residue   → introduce a vcif.residue node + edges
  * report           → no-op (returns the cell contents in the report)
  * stable           → no-op
  * defer            → catalogue.defer(spec_id)
  * promote          → catalogue.promote(spec_id)
  * boundary         → catalogue.boundary(spec_id)

The interpreter does NOT execute arbitrary Python; it only orchestrates
v4cat verb calls based on declarative cell_action specs.
"""
from __future__ import annotations

from typing import Any

from .importer import evaluate_set_expr, evaluate_cover_cells
from .relations import evaluate_relation


def evaluate_tension(
    tension: dict, *,
    catalogue,
    bindings: dict[str, Any] | None = None,
) -> dict:
    """Run a tension against a catalogue.

    `bindings` provides values for declared parameters; missing required
    parameters raise KeyError.

    Returns a report dict: per-cell members + per-action results.
    """
    bindings = bindings or {}
    params = {p['name']: p['type'] for p in tension.get('parameters', [])}
    for name in params:
        if name not in bindings:
            raise KeyError(f'tension {tension["id"]!r} missing parameter {name!r}')

    body = tension['body']
    if _is_program(body):
        env = dict(bindings)
        for binding in body.get('lets', []):
            env[binding['name']] = _eval_value(
                binding['value'], catalogue=catalogue, env=env
            )
        cover = body['cover']
        actions = body.get('actions', [])
    else:
        env = dict(bindings)
        cover = body
        actions = []

    cells = evaluate_cover_cells(cover, catalogue=catalogue, env=env)

    action_results: list[dict] = []
    for action in actions:
        result = _execute_action(action, cells, catalogue=catalogue, env=env)
        action_results.append(result)

    return {
        'tension_id': tension['id'],
        'cells': {k: sorted(v) for k, v in cells.items()},
        'actions': action_results,
    }


def _is_program(body: Any) -> bool:
    return isinstance(body, dict) and 'cover' in body and 'lets' in body


def _eval_value(expr: Any, *, catalogue, env: dict) -> Any:
    """Try set first, then relation; let-binding values can be either."""
    if isinstance(expr, dict):
        op = expr.get('op')
        if op in ('relation_literal', 'edge_relation', 'product', 'ref'):
            return evaluate_relation(expr, catalogue=catalogue, env=env)
    return evaluate_set_expr(expr, catalogue=catalogue, env=env)


def _execute_action(
    action: dict, cells: dict, *, catalogue, env: dict,
) -> dict:
    cell = action['cell']
    members = sorted(cells.get(cell, []))
    kind = action['action']
    result = {
        'action': kind,
        'cell': cell,
        'subjects': members,
        'effects': 0,
    }

    if kind in ('report', 'stable'):
        return result

    if kind == 'derive-edge':
        template = action.get('edge_template')
        if template is None:
            raise ValueError("'derive-edge' action requires edge_template")
        for m in members:
            src = _resolve_template(template['source'], m, env)
            tgt = _resolve_template(template['target'], m, env)
            try:
                catalogue.edge(src, tgt, template['kind'])
                result['effects'] += 1
            except Exception:
                pass
        return result

    if kind == 'record-residue':
        residue_kind = action.get('residue_kind', 'unspecified-residue')
        for i, m in enumerate(members):
            rid = f"residue:{action.get('residue_kind','x')}:{cell}:{i}"
            try:
                catalogue.introduce_node(
                    rid, residue_kind, kind='vcif.residue',
                    attrs={'cell': cell, 'subject': str(m)},
                )
                result['effects'] += 1
            except Exception:
                pass
        return result

    if kind in ('defer', 'promote', 'boundary'):
        method = getattr(catalogue, kind, None)
        if method is None:
            return result
        for m in members:
            try:
                method(m)
                result['effects'] += 1
            except Exception:
                pass
        return result

    raise ValueError(f"unknown cell_action {kind!r}")


def _resolve_template(template_str: str, subject: str, env: dict) -> str:
    """Substitute `${param}` and the literal `${subject}` in an
    edge_template string. The substitution language is intentionally
    minimal — a single-variable templating mechanism, not a programming
    language."""
    out = template_str.replace('${subject}', subject)
    for name, value in env.items():
        if isinstance(value, str):
            out = out.replace('${' + name + '}', value)
    return out
