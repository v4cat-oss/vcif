"""
vcif.validator — JSON Schema (Draft 2020-12) layer.

Two-pass validation:
  1. Validate against the core schema (vcif-1.0.schema.json).
  2. Validate against the profile schema for the document's `kind`.

The profile schema $refs the core schema so this is two distinct
validations against partially-overlapping rule sets, not a redundant
re-check.

Errors are raised as :class:`VcifShapeError` carrying the JSON Pointer
of the failing instance and the failing schema path.
"""
from __future__ import annotations

from typing import Iterable

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from .schemas import core_schema, profile_schema, PROFILE_KINDS


class VcifShapeError(ValueError):
    """JSON Schema validation failure. Carries instance and schema paths."""

    def __init__(self, message: str, *, instance_pointer: str, schema_pointer: str):
        super().__init__(message)
        self.instance_pointer = instance_pointer
        self.schema_pointer = schema_pointer


def _format_path(parts: Iterable) -> str:
    out = []
    for p in parts:
        out.append(f'/{p}')
    return ''.join(out) or '/'


def _registry() -> Registry:
    """Return a referencing registry exposing the core schema by $id and
    by the relative URI used in profile $refs (../vcif-1.0.schema.json)."""
    core = core_schema()
    core_resource = Resource.from_contents(core)
    return Registry().with_resources([
        (core['$id'], core_resource),
        ('../vcif-1.0.schema.json', core_resource),
    ])


def validate_shape(doc: dict) -> None:
    """Run both validation passes. Raise :class:`VcifShapeError` on the
    first failure with a precise JSON Pointer.

    The profile pass is skipped when `kind` is invalid; the core pass
    will already have surfaced that.
    """
    registry = _registry()

    core_validator = Draft202012Validator(core_schema(), registry=registry)
    errors = sorted(core_validator.iter_errors(doc), key=lambda e: e.path)
    if errors:
        e = errors[0]
        raise VcifShapeError(
            e.message,
            instance_pointer=_format_path(e.absolute_path),
            schema_pointer=_format_path(e.absolute_schema_path),
        )

    kind = doc.get('kind')
    if kind in PROFILE_KINDS:
        profile_validator = Draft202012Validator(profile_schema(kind), registry=registry)
        errors = sorted(profile_validator.iter_errors(doc), key=lambda e: e.path)
        if errors:
            e = errors[0]
            raise VcifShapeError(
                f"[profile {kind}] {e.message}",
                instance_pointer=_format_path(e.absolute_path),
                schema_pointer=_format_path(e.absolute_schema_path),
            )
