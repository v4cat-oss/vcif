# VCIF — V4cat Catalogue Interchange Format

> **Version**: 1.0
> **Status**: Alpha
> **JSON Schema dialect**: [Draft 2020-12](https://json-schema.org/draft/2020-12)
> **Schemas**: [`src/vcif/schemas/vcif-1.0.schema.json`](../src/vcif/schemas/vcif-1.0.schema.json)

VCIF is a typed JSON interchange for [v4cat][core] catalogue state and
catalogue-shaped artefacts. A VCIF document is valid only if every
imported assertion is expressible as catalogue-native nodes, edges,
covers, projections, residues, or licensed derivations — no SQL, no
embedded Python, no opaque recognizer code.

[core]: https://github.com/v4cat-oss/v4cat

The format guards a single invariant:

> Every imported semantic conclusion must be either raw node/edge
> incidence, a named V₄ cover, a named projection of such a cover, or
> a derived edge licensed by a specific cover cell.

## 1. Two-layer enforcement

JSON Schema 2020-12 enforces document *shape*: required fields, allowed
enums, ID syntax, object layout, no unknown top-level keys. Deeper
catalogue semantics (referential closure of edges, cover-cell
disjointness, derived edges licensed by a cover cell) are enforced by
the v4cat semantic validator after schema validation. The pipeline:

```text
VCIF JSON
  → JSON Schema validation              (vcif.validator)
  → v4cat semantic validation           (vcif.semantic; 14 rules)
  → dry-run kquery closure              (vcif.tensions)
  → import via SymmetryCatalogue API    (vcif.importer)
```

## 2. Top-level shape

```json
{
  "vcif_version": "1.0",
  "kind": "v4cat.snapshot",
  "id": "vcif:example",
  "metadata": { "title": "..." },
  "scope": { "universe": "U-...", "policy": "open" },
  "vocabulary": { "node_kinds": [], "edge_kinds": [], "cell_kinds": ["00","01","10","11"] },
  "nodes": [],
  "edges": [],
  "covers": [],
  "projections": [],
  "tensions": [],
  "derivations": [],
  "residues": [],
  "expectations": []
}
```

Top-level `kind` must be one of:

```text
v4cat.snapshot              full catalogue state
v4cat.patch                 additive changes against an existing catalogue
v4cat.vocabulary            node/edge kind declarations only
v4cat.recognizer-package    tensions + cell actions
v4cat.closure-report        covers + cells + expectations
v4cat.residue-report        residues from a prior closure run
```

Each kind maps to a **profile schema** in `src/vcif/schemas/profiles/`
that adds stricter required-fields rules over the core. The validator
runs both passes.

> **Group-theoretic reading**: the patch profile is the **operation-log
> carrier** — the group-faithful element `h ∈ H = ℤ^𝔄`. The snapshot,
> closure-report, and residue-report profiles are *projections* of it
> at successively-deeper quotients (`π(h)` → `χ_{A,B}(π(h))` → further
> cell-projections). VCIF's six profiles factor along this
> projection-depth axis, with patch at the group-faithful bottom.
> See v4cat [`theory.md` § 15](https://github.com/v4cat-oss/v4cat/blob/main/src/v4cat/theory.md)
> and [`shadow_assertion_history_group.md`](https://github.com/v4cat-oss/v4cat/blob/main/cotype/shadow_assertion_history_group.md)
> for the algebraic basis.

## 3. IDs

Every catalogue-citable object carries an `id` matching:

```text
^[A-Za-z][A-Za-z0-9_.:/#@+-]*$
```

This admits natural identifiers like `mod:Foo.Bar`, `def:Foo.Bar.map`,
`term:def:Foo.Bar.map/type/Pi#1`, `kind:Def`, `name:map`, `REG-111`,
`HF-DBE`. Whitespace and ambiguous control characters are rejected.

## 4. Sections by depth

The VCIF spec is laid out in four nested layers:

- **Core** — `metadata`, `scope`, `vocabulary`, `nodes`, `edges`. Every
  profile requires these. (See §§5–9 below.)
- **Cover** — `covers`, `projections`, `expectations`. The kquery layer.
  (See §§10–13.)
- **Recognizer** — `tensions`, `derivations`, `residues`. The
  declarative recognizer layer. (See §§14–16.)
- **Hosted** — closure reports framing self-hosting claims of hosted
  frameworks. (See §17.)

## 5. Metadata

Required: `title`. Optional: `description`, `created_by`, `created_at`,
`source` (with sub-fields `kind`, `uri`, `content_hash`).

Content hashes (SHA-256 or SHA-512) are useful for idempotent imports
and audit trails — record the hash of the source document VCIF was
distilled from.

## 6. Scope and universe

The four-cell V₄ partition is meaningful only when the universe is
declared. `scope` declares it:

```json
{
  "universe": "U-id",
  "policy": "closed",
  "members": ["a", "b", "c"]
}
```

| Policy | Meaning |
|---|---|
| `open` | 00 cell is not authoritative — universe is whatever the catalogue says it is. |
| `closed` | 00 is meaningful; semantic validator enforces accountable universe. |
| `bounded-by-document` | U is exactly the IDs declared in this VCIF document. Edges must resolve to declared or `members`-listed nodes. |
| `external` | U is defined by an external catalogue object referenced by `external_ref`. |

## 7. Vocabulary

Declares the node and edge kinds the document uses. Each declaration
has `id` and `label`; edge_kinds may add `source_kind`, `target_kind`,
`cardinality`, `description`.

Cell kinds are pinned to `["00", "01", "10", "11"]`.

The semantic validator (rules 3–4) enforces that every node and edge
references a declared kind unless `scope.policy = "external"`.

## 8. Nodes

A node is the interchange form of v4cat's `introduce_node`:

```json
{ "id": "...", "label": "...", "kind": "...", "attrs": {} }
```

`attrs` is an object with arbitrary string-keyed scalar (or array of
scalar) values. No nested objects or executable fields.

## 9. Edges

An edge is the interchange form of v4cat's `edge`:

```json
{ "source": "...", "target": "...", "kind": "...", "derived_by": "..." }
```

`derived_by` is optional; when present, it must name a `derivation` in
this document (rule 10).

## 10. Covers

A cover is a kquery applied against a declared universe with declared
left and right sets:

```json
{
  "id": "cover:my-closure",
  "universe": <set_expr>,
  "left": <set_expr>,
  "right": <set_expr>,
  "cells": { "00": [], "01": [], "10": [], "11": [] }
}
```

`set_expr` is one of:

| op | shape |
|---|---|
| `literal` | `{ "op": "literal", "items": [...ids] }` |
| `edge_select` | `{ "op": "edge_select", "pivot": id_or_param, "kinds": [...], "pivot_role": "source"|"target", "return_role": "source"|"target" }` |
| `union` / `intersection` / `difference` | `{ "op": ..., "args": [set_expr, set_expr, ...] }` |
| `projection_ref` | `{ "op": "projection_ref", "projection": id }` |
| `param` | `{ "op": "param", "name": "..." }` |

`cells` is optional. When materialized, the four cells must:

- (rule 5) all members lie in `universe`;
- (rule 6) be pairwise disjoint;
- (rule 7) collectively partition `universe`.

## 11. Relation-valued covers

For recognizers operating over tuples, `cover.kind` may be set to
`"relation-cover"` and `arity` declared. Cells then contain tuples
instead of scalar IDs. `relation_expr` adds `relation_literal`,
`edge_relation`, `product`, and `ref`.

## 12. Projections

A projection names a quotient over a cover:

```json
{ "id": "proj:diff", "source": "cover:my-closure", "kind": "cell-union", "cells": ["10", "01"] }
```

Projection kinds: `cell-union`, `tuple-coordinate`, `relation-domain`,
`relation-codomain`, `custom-named`.

## 13. Expectations

An expectation is a closure check:

```json
{
  "id": "exp:HF-closed",
  "cover": "cover:my-closure",
  "expect": { "10": "empty", "01": "empty", "00": "empty" }
}
```

Per-cell rules: `"empty"`, `"nonempty"`, or
`{"min_items": N, "max_items": M}`.

## 14. Tensions

A tension is a declarative recognizer. Body is either a bare cover or
a `tension_program` with let-bindings + cover + cell actions:

```json
{
  "id": "tension:resolve-references",
  "name": "Resolve references",
  "disposition": "recognizer",
  "parameters": [{ "name": "name_anchor", "type": "Node" }],
  "body": {
    "lets": [{ "name": "RefTerms", "value": <set_or_relation> }],
    "cover": <cover>,
    "actions": [{ "cell": "10", "action": "derive-edge", "edge_template": {...} }]
  }
}
```

Cell actions: `derive-edge`, `record-residue`, `report`, `stable`,
`defer`, `promote`, `boundary`. The `edge_template` strings substitute
`${subject}` for each cell member and `${param}` for any parameter
binding in scope.

## 15. Derivations

A derivation is the audit record for one application of a tension's
cell action:

```json
{
  "id": "derivation:resolve:1",
  "by": "tension:resolve-references",
  "cover": "cover:resolve-references:name:map",
  "cell": "10",
  "parameters": { "name_anchor": "name:map" },
  "produces": [
    { "source": "term:Foo.f/body/Def#1", "target": "def:Data.List.map", "kind": "references-def", "derived_by": "derivation:resolve:1" }
  ]
}
```

Rules 10 and 11 enforce that derived edges and the derivations
themselves cite a cover and cell.

## 16. Residues

A residue is a record of a non-empty cell that the tension chose not
to derive into:

```json
{
  "id": "residue:unresolved-reference:1",
  "kind": "unresolved-reference",
  "cover": "cover:resolve-references:name:map",
  "cell": "10",
  "subject": ["term:Foo.f/body/Def#1", "name:map"],
  "action": "defer",
  "justification": "No definition with defines-name edge for name:map was present."
}
```

Residue actions: `promote`, `defer`, `boundary`, `exclude`,
`extend-scope`, `project`, `repair`, `ignore-with-justification`.

## 17. Hosted-framework closure reports

A hosted framework's "source declares X / catalogue represents X /
accountable for X" closure is a `cover` with three triple-witness
edges per claim. Putting these into a `v4cat.closure-report` doc with
an `expect: { "10": "empty", "01": "empty", "00": "empty" }`
expectation gives a typed audit trail of the framework's self-hosting.

[`docs/examples/hf-dbe-closure.json`](examples/hf-dbe-closure.json)
shows the pattern for the `decomposable-by-entailment` skill.

## 18. Semantic rules

The 14 rules enforced by `vcif.semantic` after JSON Schema passes:

| # | Rule |
|---|---|
| 1 | All node IDs are unique. |
| 2 | Edge endpoints resolve to declared or external nodes (per scope policy). |
| 3 | Every node kind is declared in `vocabulary.node_kinds`. |
| 4 | Every edge kind is declared in `vocabulary.edge_kinds`. |
| 5 | Cover cell members belong to the cover's declared universe. |
| 6 | Cover cells are pairwise disjoint. |
| 7 | Union of cells equals the universe (when both materialized). |
| 8 | set-cover cells contain scalars; relation-cover cells contain tuples of declared arity. |
| 9 | Each projection cites a cover and supplies `cells` (cell-union) or `coordinate` (tuple-coordinate). |
| 10 | Every `derived_by` edge references a derivation declared in this document. |
| 11 | Every derivation cites a cover present in `covers[]`. |
| 12 | Every residue cites a cover present in `covers[]`. |
| 13 | No raw SQL / Python / executable fields anywhere (defense-in-depth alongside `additionalProperties: false`). |
| 14 | Every expectation cites a cover present in `covers[]`. |

## 19. Negative space — what VCIF does not include

Not in the schemas, by design:

- No `recognizer: "python:..."` / `sql: "..."` / `query: "..."` fields.
- No filesystem paths used as execution instructions.
- No SQLite row IDs.
- All `$defs` objects use `additionalProperties: false`.

## 20. Profiles

Six profiles, each a JSON Schema in `src/vcif/schemas/profiles/`
that `$ref`s the core schema and tightens the `kind` constant plus
required-fields rules. Profile validation runs after core validation.

## 21. Import modes

Three modes, all routed through the v4cat public API (no SQL):

| Mode | Effect |
|---|---|
| `validate-only` | JSON Schema + semantic validation; no catalogue mutation. |
| `dry-run` | Validate; report proposed mutations. |
| `apply` | Validate; mutate via `introduce_node`, `edge`, `defer`/`promote`/`boundary`. |

All three preserve the catalogue's identity: the importer is a *client*
of v4cat's public API, never a tablespace mutator.

## 22. Place in the carrier grid

VCIF is the **JSON column** of the (depth × substrate) carrier grid
registered in v4cat's [`cotype/shadow_carrier_grid.md`][grid]. The
grid factors carriers along two orthogonal axes:

- **Projection-depth** (vertical): operation-log < state-snapshot <
  V₄-cover < residue. VCIF's six profiles map onto this axis with
  `v4cat.patch` at the group-faithful root and the others as named
  projections.
- **Substrate** (horizontal): currently JSON (vcif), RDF/SHACL/SPARQL
  ([vcif-rdf][vcif-rdf]), and tensor/OpenHLO ([vcif-hlo][vcif-hlo]).

Substrates are *substrate-column siblings* — none canonical, all
co-projections of v4cat's RISC ISA into a target syntactic substrate.
Per [v4cat `theory.md` § 15][theory15], v4cat itself sits at the kernel
cell as the universal; every cell of the grid is a co-projection of
v4cat parameterised by `(depth, substrate)`.

The cross-substrate parity invariant: a snapshot read from one
substrate column and round-tripped through v4cat into another
substrate column produces identical catalogue state.

[grid]: https://github.com/v4cat-oss/v4cat/blob/main/cotype/shadow_carrier_grid.md
[vcif-rdf]: https://github.com/v4cat-oss/vcif-rdf
[vcif-hlo]: https://github.com/v4cat-oss/vcif-hlo
[theory15]: https://github.com/v4cat-oss/v4cat/blob/main/src/v4cat/theory.md
