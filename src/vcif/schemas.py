"""
vcif.schemas — schema loader.

Reads the canonical JSON Schema files via importlib.resources so they
travel with the installed package and don't depend on filesystem paths.
"""
from __future__ import annotations

import json
from functools import lru_cache
from importlib.resources import files

_SCHEMA_DIR = files('vcif') / 'schemas'

CORE_SCHEMA_NAME = 'vcif-1.0.schema.json'

PROFILE_KINDS = (
    'v4cat.snapshot',
    'v4cat.patch',
    'v4cat.vocabulary',
    'v4cat.recognizer-package',
    'v4cat.closure-report',
    'v4cat.residue-report',
)

_PROFILE_FILE = {
    'v4cat.snapshot':            'snapshot.schema.json',
    'v4cat.patch':               'patch.schema.json',
    'v4cat.vocabulary':          'vocabulary.schema.json',
    'v4cat.recognizer-package':  'recognizer-package.schema.json',
    'v4cat.closure-report':      'closure-report.schema.json',
    'v4cat.residue-report':      'residue-report.schema.json',
}


@lru_cache(maxsize=None)
def core_schema() -> dict:
    """Return the parsed core VCIF JSON Schema."""
    return json.loads((_SCHEMA_DIR / CORE_SCHEMA_NAME).read_text())


@lru_cache(maxsize=None)
def profile_schema(kind: str) -> dict:
    """Return the parsed profile schema for the given top-level `kind`."""
    if kind not in _PROFILE_FILE:
        raise ValueError(
            f"unknown VCIF kind {kind!r}; expected one of {PROFILE_KINDS}"
        )
    return json.loads((_SCHEMA_DIR / 'profiles' / _PROFILE_FILE[kind]).read_text())


def all_schemas() -> dict[str, dict]:
    """Return {name: parsed_schema} for the core schema + every profile."""
    out = {CORE_SCHEMA_NAME: core_schema()}
    for kind, fname in _PROFILE_FILE.items():
        out[fname] = profile_schema(kind)
    return out
