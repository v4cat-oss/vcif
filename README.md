# vcif — VCIF interchange for v4cat catalogues

**VCIF** (the V4cat Catalogue Interchange Format) is a JSON-Schema-enforced
serialization for [v4cat][core] catalogue state. A VCIF document is
valid only if every imported assertion is expressible as
catalogue-native nodes, edges, covers, projections, or licensed
derivations — no SQL, no embedded Python, no opaque recognizer code.

[core]: https://github.com/v4cat-oss/v4cat

This repo holds:

- The canonical JSON Schema files (`src/vcif/schemas/`,
  Apache-2.0 licensed so non-Python tools can reimplement them).
- The Python validator + importer (`src/vcif/`, MIT licensed).
- The spec narrative ([`docs/spec.md`](docs/spec.md)).
- Worked examples ([`docs/examples/`](docs/examples/)).

## Two-layer enforcement

```text
VCIF JSON
  → JSON Schema validation              (vcif.validator)
  → v4cat semantic validation           (vcif.semantic; 14 rules)
  → dry-run kquery closure              (vcif.tensions)
  → import via SymmetryCatalogue API    (vcif.importer)
```

JSON Schema is responsible for document *shape* — required fields,
allowed enums, ID syntax, no unknown keys. Catalogue-native rules
(referential closure of edges, cover-cell disjointness, derived edges
licensed by a cover cell, etc.) are checked by the v4cat semantic
validator after schema validation.

## Profiles

A VCIF document declares its top-level `kind`. Each kind maps to a
profile schema that adds stricter required-fields rules over the core:

- `v4cat.snapshot` — full catalogue state
- `v4cat.patch` — additive changes against an existing catalogue
- `v4cat.vocabulary` — node/edge kind declarations only
- `v4cat.recognizer-package` — tensions + cell actions
- `v4cat.closure-report` — covers + cells + expectations
- `v4cat.residue-report` — residues from a prior closure run

## Install

```sh
pip install vcif       # pulls in v4cat
```

## CLI

```sh
vcif validate doc.json                                # JSON-Schema + semantic
vcif inspect doc.json                                 # pretty-print structure
vcif dry-run --catalogue cat.db doc.json              # report proposed mutations
vcif import --catalogue cat.db doc.json               # apply via v4cat public API
```

## Python API

```python
from vcif import validate, apply
from v4cat import SymmetryCatalogue

with open('doc.json') as f:
    doc = json.load(f)

validate(doc)                          # raises on shape or semantic failure

with SymmetryCatalogue('cat.db') as cat:
    apply(doc, cat)                    # mutates only via cat.introduce_node / cat.edge / ...
```

## Layout

```text
vcif/
├── pyproject.toml
├── LICENSE                            MIT (Python tooling)
├── README.md                          this file
├── docs/
│   ├── spec.md                        full VCIF spec
│   └── examples/
│       ├── agda-import.json
│       └── hf-dbe-closure.json
└── src/vcif/
    ├── __init__.py                    public API
    ├── __main__.py                    enables `python -m vcif`
    ├── cli.py                         console-script entry
    ├── schemas.py                     schema loader (importlib.resources)
    ├── validator.py                   JSON Schema layer
    ├── semantic.py                    14 catalogue-native rules
    ├── importer.py                    apply mode
    ├── tensions.py                    cell_action interpreter
    ├── relations.py                   tuple/relation_expr evaluation
    ├── schemas/
    │   ├── LICENSE                    Apache-2.0 (schemas only)
    │   ├── vcif-1.0.schema.json       core with all $defs
    │   └── profiles/
    │       ├── snapshot.schema.json
    │       ├── patch.schema.json
    │       ├── vocabulary.schema.json
    │       ├── recognizer-package.schema.json
    │       ├── closure-report.schema.json
    │       └── residue-report.schema.json
    └── tests/
        └── ...
```

## Relationship to v4cat and v4cat-mcp

v4cat ships in three distributions:

| Distribution | Role |
|---|---|
| [v4cat](https://github.com/v4cat-oss/v4cat) | Core catalogue: ISA, schema, kquery |
| [v4cat-mcp](https://github.com/v4cat-oss/v4cat-mcp) | RPC presentation (Model Context Protocol) |
| [vcif](https://github.com/v4cat-oss/vcif) (this repo) | Data-at-rest presentation (interchange format) |

The catalogue's identity is unchanged across presentations. VCIF and
v4cat-mcp both depend on v4cat; v4cat depends on neither. The split
between core and presentations is registered in v4cat's cotype as
`shadow_distribution_seam_mcp.md` and `shadow_vcif_distribution.md`.
