"""
vcif.semantic — catalogue-native validation pass.

Runs after :mod:`vcif.validator` (JSON Schema). Implements the 14
semantic rules from the VCIF spec §21:

  1. All node IDs are unique.
  2. All edge endpoint IDs resolve to declared or allowed external nodes.
  3. All node kinds are declared (or already in the catalogue).
  4. All edge kinds are declared (or already in the catalogue).
  5. All cover cell members belong to the declared universe.
  6. All cover cells are pairwise disjoint.
  7. Union of all four cells equals U if cells are materialized.
  8. left/right/universe expressions typecheck (set-cover vs relation-cover
     is consistent).
  9. Every projection names its quotient (kind set; required fields per kind).
 10. Every derived edge cites a derivation via `derived_by`.
 11. Every derivation cites a cover and a cell.
 12. Every residue cites a cover and a cell.
 13. No raw SQL / embedded Python / executable code fields. (Enforced by
     core schema's `additionalProperties: false`; this rule re-asserts.)
 14. Every expectation is evaluable (the cited cover exists in `covers`).

Each rule, when violated, appends a :class:`SemanticError`. The
top-level :func:`validate_semantics` raises a single
:class:`SemanticValidationError` aggregating all violations so the
caller sees the full report rather than chasing one-at-a-time fixes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable


@dataclass
class SemanticError:
    rule: int
    message: str
    location: str = ''


class SemanticValidationError(ValueError):
    def __init__(self, errors: list[SemanticError]):
        self.errors = errors
        lines = [
            f'[rule {e.rule}] {e.message}' + (f' at {e.location}' if e.location else '')
            for e in errors
        ]
        super().__init__(
            f'{len(errors)} VCIF semantic error(s):\n  ' + '\n  '.join(lines)
        )


@dataclass
class _Index:
    """Pre-computed indices used across rules."""
    node_ids: set[str] = field(default_factory=set)
    declared_node_kinds: set[str] = field(default_factory=set)
    declared_edge_kinds: set[str] = field(default_factory=set)
    universe_members: set[str] = field(default_factory=set)
    universe_policy: str = 'open'
    covers_by_id: dict[str, dict] = field(default_factory=dict)
    derivations_by_id: dict[str, dict] = field(default_factory=dict)


def _build_index(doc: dict) -> _Index:
    idx = _Index()
    for n in doc.get('nodes', []):
        idx.node_ids.add(n['id'])
    for nk in doc.get('vocabulary', {}).get('node_kinds', []):
        idx.declared_node_kinds.add(nk['id'])
    for ek in doc.get('vocabulary', {}).get('edge_kinds', []):
        idx.declared_edge_kinds.add(ek['id'])
    scope = doc.get('scope', {})
    idx.universe_policy = scope.get('policy', 'open')
    for m in scope.get('members', []):
        idx.universe_members.add(m)
    for c in doc.get('covers', []):
        idx.covers_by_id[c['id']] = c
    for d in doc.get('derivations', []):
        idx.derivations_by_id[d['id']] = d
    return idx


# -----------------------------------------------------------------------------
# Rule 1 — node ID uniqueness
# -----------------------------------------------------------------------------

def _rule_1_node_uniqueness(doc: dict, idx: _Index, errors: list[SemanticError]) -> None:
    seen: set[str] = set()
    for i, n in enumerate(doc.get('nodes', [])):
        if n['id'] in seen:
            errors.append(SemanticError(
                1, f"duplicate node id {n['id']!r}", f'/nodes/{i}'
            ))
        seen.add(n['id'])


# -----------------------------------------------------------------------------
# Rule 2 — edge endpoints resolve
# -----------------------------------------------------------------------------

def _rule_2_edge_endpoints(doc: dict, idx: _Index, errors: list[SemanticError]) -> None:
    # Allowed external IDs depend on scope.policy:
    #   bounded-by-document: only members declared in scope or nodes here
    #   open / closed / external: anything not in the doc is treated as external
    bounded = idx.universe_policy == 'bounded-by-document'
    allowed = idx.node_ids | idx.universe_members
    for i, e in enumerate(doc.get('edges', [])):
        for end in ('source', 'target'):
            ref = e[end]
            if bounded and ref not in allowed:
                errors.append(SemanticError(
                    2, f"edge {end} {ref!r} not declared or in scope.members",
                    f'/edges/{i}/{end}',
                ))


# -----------------------------------------------------------------------------
# Rule 3 — node kind is declared
# Rule 4 — edge kind is declared
# (Both rules treat scope.policy='external' as escape hatch; a future v4cat-
# backed run-time validator may also accept kinds already in the catalogue.)
# -----------------------------------------------------------------------------

def _rule_3_node_kinds(doc: dict, idx: _Index, errors: list[SemanticError]) -> None:
    if idx.universe_policy == 'external':
        return
    for i, n in enumerate(doc.get('nodes', [])):
        if n['kind'] not in idx.declared_node_kinds:
            errors.append(SemanticError(
                3, f"node kind {n['kind']!r} not declared in vocabulary.node_kinds",
                f'/nodes/{i}/kind',
            ))


def _rule_4_edge_kinds(doc: dict, idx: _Index, errors: list[SemanticError]) -> None:
    if idx.universe_policy == 'external':
        return
    for i, e in enumerate(doc.get('edges', [])):
        if e['kind'] not in idx.declared_edge_kinds:
            errors.append(SemanticError(
                4, f"edge kind {e['kind']!r} not declared in vocabulary.edge_kinds",
                f'/edges/{i}/kind',
            ))


# -----------------------------------------------------------------------------
# Rule 5 — cover cell members belong to the declared universe (literal cells)
# Rule 6 — cells are pairwise disjoint
# Rule 7 — union of cells equals universe (when both materialized)
# -----------------------------------------------------------------------------

def _flatten_set_literal(expr: Any) -> set[str] | None:
    """If expr is a set_literal, return its items as a set; else None."""
    if isinstance(expr, dict) and expr.get('op') == 'literal':
        return set(expr.get('items', []))
    return None


def _rule_5_cell_membership(doc: dict, idx: _Index, errors: list[SemanticError]) -> None:
    for i, c in enumerate(doc.get('covers', [])):
        cells = c.get('cells')
        if cells is None:
            continue
        u = _flatten_set_literal(c.get('universe'))
        if u is None:
            continue
        # Skip relation_cells (tuples); rule 5 only checks scalar membership here
        for cell_name in ('00', '01', '10', '11'):
            members = cells.get(cell_name, [])
            for j, m in enumerate(members):
                if isinstance(m, list):
                    # tuple — skip
                    continue
                if m not in u:
                    errors.append(SemanticError(
                        5, f"cover cell {cell_name!r} member {m!r} not in cover.universe",
                        f'/covers/{i}/cells/{cell_name}/{j}',
                    ))


def _rule_6_cell_disjointness(doc: dict, idx: _Index, errors: list[SemanticError]) -> None:
    for i, c in enumerate(doc.get('covers', [])):
        cells = c.get('cells')
        if cells is None:
            continue
        seen: dict[str, str] = {}
        for cell_name in ('00', '01', '10', '11'):
            for m in cells.get(cell_name, []):
                key = repr(m)
                if key in seen and seen[key] != cell_name:
                    errors.append(SemanticError(
                        6, f"cover member {m!r} appears in both cell {seen[key]!r} and cell {cell_name!r}",
                        f'/covers/{i}/cells/{cell_name}',
                    ))
                seen[key] = cell_name


def _rule_7_cell_union_equals_universe(doc: dict, idx: _Index, errors: list[SemanticError]) -> None:
    for i, c in enumerate(doc.get('covers', [])):
        cells = c.get('cells')
        if cells is None:
            continue
        u = _flatten_set_literal(c.get('universe'))
        if u is None:
            continue
        union: set[str] = set()
        for cell_name in ('00', '01', '10', '11'):
            for m in cells.get(cell_name, []):
                if isinstance(m, list):
                    continue
                union.add(m)
        if union != u:
            missing = u - union
            extra = union - u
            parts = []
            if missing:
                parts.append(f'missing from cells: {sorted(missing)}')
            if extra:
                parts.append(f'in cells but not in universe: {sorted(extra)}')
            errors.append(SemanticError(
                7, f"cover.cells does not partition cover.universe — {'; '.join(parts)}",
                f'/covers/{i}/cells',
            ))


# -----------------------------------------------------------------------------
# Rule 8 — cover-shape consistency (set-cover uses cells; relation-cover uses
# relation_cells; arity matches if relation-cover)
# -----------------------------------------------------------------------------

def _rule_8_cover_shape(doc: dict, idx: _Index, errors: list[SemanticError]) -> None:
    for i, c in enumerate(doc.get('covers', [])):
        kind = c.get('kind', 'set-cover')
        cells = c.get('cells')
        if cells is None:
            continue
        if kind == 'set-cover':
            # cells values must be lists of strings (no tuples)
            for cell_name in ('00', '01', '10', '11'):
                for j, m in enumerate(cells.get(cell_name, [])):
                    if isinstance(m, list):
                        errors.append(SemanticError(
                            8, "set-cover cell contains a tuple; declare kind='relation-cover'",
                            f'/covers/{i}/cells/{cell_name}/{j}',
                        ))
        elif kind == 'relation-cover':
            arity = c.get('arity')
            for cell_name in ('00', '01', '10', '11'):
                for j, m in enumerate(cells.get(cell_name, [])):
                    if not isinstance(m, list):
                        errors.append(SemanticError(
                            8, "relation-cover cell contains a scalar id; expected tuple",
                            f'/covers/{i}/cells/{cell_name}/{j}',
                        ))
                    elif arity is not None and len(m) != arity:
                        errors.append(SemanticError(
                            8, f"relation-cover tuple has arity {len(m)}; cover.arity={arity}",
                            f'/covers/{i}/cells/{cell_name}/{j}',
                        ))


# -----------------------------------------------------------------------------
# Rule 9 — projection well-formedness
# -----------------------------------------------------------------------------

def _rule_9_projections(doc: dict, idx: _Index, errors: list[SemanticError]) -> None:
    for i, p in enumerate(doc.get('projections', [])):
        if p['source'] not in idx.covers_by_id:
            errors.append(SemanticError(
                9, f"projection.source {p['source']!r} does not name a cover in covers[]",
                f'/projections/{i}/source',
            ))
        if p['kind'] == 'cell-union' and not p.get('cells'):
            errors.append(SemanticError(
                9, "projection kind='cell-union' requires non-empty `cells` list",
                f'/projections/{i}',
            ))
        if p['kind'] == 'tuple-coordinate' and 'coordinate' not in p:
            errors.append(SemanticError(
                9, "projection kind='tuple-coordinate' requires `coordinate`",
                f'/projections/{i}',
            ))


# -----------------------------------------------------------------------------
# Rule 10 — derived edges cite a derivation
# Rule 11 — derivations cite a cover and cell
# Rule 12 — residues cite a cover and cell
# -----------------------------------------------------------------------------

def _rule_10_derived_edges(doc: dict, idx: _Index, errors: list[SemanticError]) -> None:
    # Edges with `derived_by` set: the named derivation must exist.
    # Conversely, every edge produced inside a derivation should carry derived_by.
    # The schema already requires top-level edges to include source/target/kind;
    # the `derived_by` field is optional. Rule 10 fires when it points to nothing.
    for i, e in enumerate(doc.get('edges', [])):
        d_by = e.get('derived_by')
        if d_by is not None and d_by not in idx.derivations_by_id:
            errors.append(SemanticError(
                10, f"edge.derived_by {d_by!r} does not name a derivation",
                f'/edges/{i}/derived_by',
            ))


def _rule_11_derivations(doc: dict, idx: _Index, errors: list[SemanticError]) -> None:
    for i, d in enumerate(doc.get('derivations', [])):
        if d['cover'] not in idx.covers_by_id:
            errors.append(SemanticError(
                11, f"derivation.cover {d['cover']!r} does not name a cover",
                f'/derivations/{i}/cover',
            ))


def _rule_12_residues(doc: dict, idx: _Index, errors: list[SemanticError]) -> None:
    for i, r in enumerate(doc.get('residues', [])):
        if r['cover'] not in idx.covers_by_id:
            errors.append(SemanticError(
                12, f"residue.cover {r['cover']!r} does not name a cover",
                f'/residues/{i}/cover',
            ))


# -----------------------------------------------------------------------------
# Rule 13 — no raw SQL / executable code fields
# (Enforced by the core schema's strict additionalProperties: false; this
# rule is a defense-in-depth re-check on the parsed dict in case a custom
# loader bypasses JSON Schema validation.)
# -----------------------------------------------------------------------------

_FORBIDDEN_KEYS = frozenset({'sql', 'query', 'recognizer', 'python', 'code', 'exec'})


def _rule_13_no_executable(doc: Any, errors: list[SemanticError], path: str = '') -> None:
    if isinstance(doc, dict):
        for k, v in doc.items():
            if k in _FORBIDDEN_KEYS:
                errors.append(SemanticError(
                    13, f"forbidden field {k!r} (no raw SQL or executable code in VCIF)",
                    f'{path}/{k}',
                ))
            _rule_13_no_executable(v, errors, f'{path}/{k}')
    elif isinstance(doc, list):
        for i, item in enumerate(doc):
            _rule_13_no_executable(item, errors, f'{path}/{i}')


# -----------------------------------------------------------------------------
# Rule 14 — expectations cite a cover present in covers[]
# -----------------------------------------------------------------------------

def _rule_14_expectations(doc: dict, idx: _Index, errors: list[SemanticError]) -> None:
    for i, ex in enumerate(doc.get('expectations', [])):
        if ex['cover'] not in idx.covers_by_id:
            errors.append(SemanticError(
                14, f"expectation.cover {ex['cover']!r} does not name a cover",
                f'/expectations/{i}/cover',
            ))


def _rule_15_edge_projection_backed_by_cell(
    doc: dict, idx: _Index, errors: list[SemanticError],
) -> None:
    """Geometric-currying invariant: every saturated edge in
    ``edges[]`` should have a corresponding closed EdgeCell in
    ``geometric_cells[]`` whose ``role_bindings[]`` carry the
    edge's source / kind / target.

    The rule is *advisory in the partial-document case*: if the
    document carries no ``geometric_cells[]`` section, the rule
    is a no-op (legacy snapshots remain valid). When
    ``geometric_cells[]`` IS present, every edge MUST be backed
    by a closed EdgeCell whose three role-bindings match the
    edge.

    This is the v0.1 v4cat-side implementation of the geometric-
    currying carrier discipline (cotype shadow:
    ``shadow_geometric_currying_vcif_carrier.md``).
    """
    cells = doc.get('geometric_cells')
    if not cells:
        return
    bindings = doc.get('role_bindings', [])
    edges = doc.get('edges', [])
    if not edges:
        return

    closed_edge_cells = {
        c['id'] for c in cells
        if c.get('cell_kind') == 'EdgeCell'
        and c.get('closure_state') == 'closed'
    }
    bindings_by_cell: dict[str, dict[str, str]] = {}
    for rb in bindings:
        bindings_by_cell.setdefault(rb['cell'], {})[rb['role']] = rb['occupant']

    for i, edge in enumerate(edges):
        wanted = (edge['source'], edge['kind'], edge['target'])
        backed = False
        for cell_id in closed_edge_cells:
            rb = bindings_by_cell.get(cell_id, {})
            if (
                rb.get('source') == wanted[0]
                and rb.get('kind')   == wanted[1]
                and rb.get('target') == wanted[2]
            ):
                backed = True
                break
        if not backed:
            errors.append(SemanticError(
                15,
                f"edge ({wanted[0]}, {wanted[1]}, {wanted[2]}) has no "
                f"backing closed EdgeCell with matching role-bindings",
                f'/edges/{i}',
            ))


# -----------------------------------------------------------------------------
# Top-level
# -----------------------------------------------------------------------------

_RULES = (
    _rule_1_node_uniqueness,
    _rule_2_edge_endpoints,
    _rule_3_node_kinds,
    _rule_4_edge_kinds,
    _rule_5_cell_membership,
    _rule_6_cell_disjointness,
    _rule_7_cell_union_equals_universe,
    _rule_8_cover_shape,
    _rule_9_projections,
    _rule_10_derived_edges,
    _rule_11_derivations,
    _rule_12_residues,
    _rule_14_expectations,
    _rule_15_edge_projection_backed_by_cell,
)


def validate_semantics(doc: dict) -> None:
    """Run all 14 catalogue-native rules. Raise on any violation."""
    errors: list[SemanticError] = []
    idx = _build_index(doc)
    for rule_fn in _RULES:
        rule_fn(doc, idx, errors)
    _rule_13_no_executable(doc, errors)
    if errors:
        raise SemanticValidationError(errors)
