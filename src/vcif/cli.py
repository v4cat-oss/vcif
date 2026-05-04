"""
vcif.cli — console-script entry point.

Subcommands:

    vcif validate <doc.json>                          shape + semantic
    vcif inspect <doc.json>                           pretty-print structure
    vcif dry-run --catalogue <db> <doc.json>          report proposed mutations
    vcif import --catalogue <db> <doc.json>           apply via v4cat public API
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import validate as validate_doc
from . import apply as apply_doc
from .validator import VcifShapeError
from .semantic import SemanticValidationError


def _load(path: str) -> dict:
    with open(path) as f:
        return json.load(f)


def _cmd_validate(args: argparse.Namespace) -> int:
    doc = _load(args.doc)
    try:
        validate_doc(doc)
    except VcifShapeError as e:
        print(f'shape error at {e.instance_pointer}: {e}', file=sys.stderr)
        return 2
    except SemanticValidationError as e:
        print(str(e), file=sys.stderr)
        return 3
    print(f'{args.doc}: OK ({len(doc.get("nodes", []))} nodes, '
          f'{len(doc.get("edges", []))} edges, '
          f'kind={doc.get("kind")})')
    return 0


def _cmd_inspect(args: argparse.Namespace) -> int:
    doc = _load(args.doc)
    print(f'kind:         {doc.get("kind")}')
    print(f'id:           {doc.get("id")}')
    print(f'vcif_version: {doc.get("vcif_version")}')
    metadata = doc.get('metadata', {})
    print(f'title:        {metadata.get("title")}')
    scope = doc.get('scope', {})
    print(f'universe:     {scope.get("universe")} (policy={scope.get("policy")})')
    counts = {
        'nodes': len(doc.get('nodes', [])),
        'edges': len(doc.get('edges', [])),
        'covers': len(doc.get('covers', [])),
        'projections': len(doc.get('projections', [])),
        'tensions': len(doc.get('tensions', [])),
        'derivations': len(doc.get('derivations', [])),
        'residues': len(doc.get('residues', [])),
        'expectations': len(doc.get('expectations', [])),
    }
    for k, n in counts.items():
        if n:
            print(f'{k:13s} {n}')
    return 0


def _cmd_dry_run(args: argparse.Namespace) -> int:
    doc = _load(args.doc)
    validate_doc(doc)
    nodes = len(doc.get('nodes', []))
    edges = len(doc.get('edges', []))
    print(f'dry-run plan ({args.doc} → {args.catalogue}):')
    print(f'  introduce_node × {nodes}')
    print(f'  edge × {edges}')
    return 0


def _cmd_import(args: argparse.Namespace) -> int:
    from v4cat import SymmetryCatalogue

    doc = _load(args.doc)
    validate_doc(doc)
    with SymmetryCatalogue(args.catalogue) as cat:
        report = apply_doc(doc, cat)
    for k, v in report.items():
        print(f'  {k:25s} {v}')
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='vcif', description='VCIF CLI')
    sub = parser.add_subparsers(dest='cmd', required=True)

    p_validate = sub.add_parser('validate', help='shape + semantic validation')
    p_validate.add_argument('doc')
    p_validate.set_defaults(fn=_cmd_validate)

    p_inspect = sub.add_parser('inspect', help='pretty-print structure')
    p_inspect.add_argument('doc')
    p_inspect.set_defaults(fn=_cmd_inspect)

    p_dry = sub.add_parser('dry-run', help='report proposed mutations')
    p_dry.add_argument('--catalogue', required=True)
    p_dry.add_argument('doc')
    p_dry.set_defaults(fn=_cmd_dry_run)

    p_import = sub.add_parser('import', help='apply via v4cat public API')
    p_import.add_argument('--catalogue', required=True)
    p_import.add_argument('doc')
    p_import.set_defaults(fn=_cmd_import)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == '__main__':
    sys.exit(main())
