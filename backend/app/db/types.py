"""
Cross-dialect GUID column type.

Production runs on PostgreSQL, where this stores a native `UUID`. The test
suite runs against in-memory SQLite for speed (no container/network
dependency in CI), where `UUID` isn't a real column type — this decorator
falls back to a 32-character hex string there. Application code never sees
the difference; every model that would otherwise use
`sqlalchemy.dialects.postgresql.UUID` uses this instead.
"""
from __future__ import annotations

import uuid
from typing import Any, Optional

from sqlalchemy import CHAR
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator


class GUID(TypeDecorator):
    impl = CHAR
    cache_ok = True

    def load_dialect_impl(self, dialect: Dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PG_UUID(as_uuid=True))
        return dialect.type_descriptor(CHAR(32))

    def process_bind_param(self, value: Optional[Any], dialect: Dialect) -> Optional[str]:
        if value is None:
            return None
        if dialect.name == "postgresql":
            return str(value)
        if not isinstance(value, uuid.UUID):
            value = uuid.UUID(value)
        return value.hex

    def process_result_value(self, value: Optional[Any], dialect: Dialect) -> Optional[uuid.UUID]:
        if value is None:
            return None
        if isinstance(value, uuid.UUID):
            return value
        return uuid.UUID(value)
