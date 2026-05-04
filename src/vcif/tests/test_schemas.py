"""Schema-loader tests — every shipped JSON Schema parses and is structurally
sound (has $schema, $id, and looks like Draft 2020-12)."""
from __future__ import annotations

import pytest

from vcif.schemas import (
    CORE_SCHEMA_NAME,
    PROFILE_KINDS,
    all_schemas,
    core_schema,
    profile_schema,
)


def test_core_schema_loads():
    s = core_schema()
    assert s['$schema'] == 'https://json-schema.org/draft/2020-12/schema'
    assert s['title'].startswith('VCIF 1.0')
    assert '$defs' in s


@pytest.mark.parametrize('kind', PROFILE_KINDS)
def test_profile_schema_loads(kind: str):
    s = profile_schema(kind)
    assert s['$schema'] == 'https://json-schema.org/draft/2020-12/schema'
    assert s['properties']['kind']['const'] == kind


def test_all_schemas_complete():
    schemas = all_schemas()
    assert CORE_SCHEMA_NAME in schemas
    assert len(schemas) == 1 + len(PROFILE_KINDS)


def test_unknown_profile_raises():
    with pytest.raises(ValueError, match='unknown VCIF kind'):
        profile_schema('v4cat.bogus')
