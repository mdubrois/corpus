"""Database connections for a serverless runtime.

A function instance may be frozen between requests, so connections are opened per
operation instead of pooled. Use a pooled connection string (e.g. Neon's ``-pooler``
host) in production.
"""

# system imports
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

# third-party imports
import asyncpg
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

# local imports
from app.adapters.outbound.constants import (
    POSTGRES_CONNECT_TIMEOUT_SECONDS,
    POSTGRES_UNSUPPORTED_PARAMS,
)


def normalize_dsn(dsn: str) -> str:
    parts = urlsplit(dsn)
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query)
        if k not in POSTGRES_UNSUPPORTED_PARAMS
    ]
    return urlunsplit(parts._replace(query=urlencode(query)))


async def _open(dsn: str) -> Any:
    # statement_cache_size=0: transaction-mode poolers (PgBouncer) do not keep
    # prepared statements between transactions.
    return await asyncpg.connect(
        normalize_dsn(dsn),
        statement_cache_size=0,
        timeout=POSTGRES_CONNECT_TIMEOUT_SECONDS,
    )


@asynccontextmanager
async def connect(dsn: str) -> AsyncIterator[Any]:
    """A plain asyncpg connection, for the migration runner."""
    conn = await _open(dsn)
    try:
        yield conn
    finally:
        await conn.close()


def create_engine(dsn: str) -> AsyncEngine:
    """SQLAlchemy engine. ``hide_parameters`` keeps values out of error messages."""

    async def creator(**_: Any) -> Any:
        return await _open(dsn)

    return create_async_engine(
        "postgresql+asyncpg://",
        async_creator=creator,
        poolclass=NullPool,
        hide_parameters=True,
        connect_args={
            "prepared_statement_cache_size": 0,
            "prepared_statement_name_func": lambda: f"__corpus_{uuid4()}__",
        },
    )
