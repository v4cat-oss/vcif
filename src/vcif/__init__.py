"""
vcif — VCIF interchange for v4cat catalogues.

Public API:

    validate(doc)                              JSON Schema + 14 semantic rules
    apply(doc, catalogue)                      mutate via v4cat public ISA
    evaluate_cover_cells(cover, catalogue)     materialize a cover's V₄ cells
    evaluate_tension(tension, catalogue, ...)  run a recognizer
    schemas, validator, semantic, importer, tensions, relations  submodules

The catalogue's identity is unchanged by VCIF — all writes go through
:class:`v4cat.SymmetryCatalogue`'s public verbs (introduce_node, edge,
defer/promote/boundary). VCIF's job is to validate and dispatch; v4cat
is the substrate.
"""
from .validator import validate_shape, VcifShapeError
from .semantic import validate_semantics, SemanticError, SemanticValidationError
from .importer import apply, evaluate_set_expr, evaluate_cover_cells
from .tensions import evaluate_tension


def validate(doc: dict) -> None:
    """Run shape (JSON Schema) + semantic (14 rules) validation.

    Raises :class:`VcifShapeError` on shape failure or
    :class:`SemanticValidationError` on semantic failure.
    """
    validate_shape(doc)
    validate_semantics(doc)


__all__ = [
    'validate',
    'validate_shape',
    'validate_semantics',
    'apply',
    'evaluate_set_expr',
    'evaluate_cover_cells',
    'evaluate_tension',
    'VcifShapeError',
    'SemanticError',
    'SemanticValidationError',
]
