"""Apply versioned SQL migrations. Run on deployment, never by hand:
by the Vercel build for previews, by CI for Production.

    uv run python -m app.adapters.outbound.postgres.migrate

Each ``migrations/NNNN_name.sql`` file runs once, in order, inside a transaction,
and is recorded in ``schema_migrations``.

``DATABASE_URL_UNPOOLED`` (set by the Neon integration) wins over ``DATABASE_URL``:
the advisory lock needs a direct connection, not a transaction-mode pooler.
"""

import asyncio
import os
import sys
from collections.abc import Mapping
from pathlib import Path

from app.adapters.outbound.constants import (
    POSTGRES_MIGRATION_LOCK_ID,
)
from app.adapters.outbound.postgres.connection import connect

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


async def migrate(dsn: str) -> list[str]:
    applied_now: list[str] = []
    async with connect(dsn) as conn:
        await conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
        )
        # Serialise concurrent runs (two deploys at once).
        await conn.execute(f"SELECT pg_advisory_lock({POSTGRES_MIGRATION_LOCK_ID})")
        try:
            done = {
                r["version"]
                for r in await conn.fetch("SELECT version FROM schema_migrations")
            }
            for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
                if path.stem in done:
                    continue
                async with conn.transaction():
                    await conn.execute(path.read_text())
                    await conn.execute(
                        "INSERT INTO schema_migrations (version) VALUES ($1)", path.stem
                    )
                applied_now.append(path.stem)
        finally:
            await conn.execute(
                f"SELECT pg_advisory_unlock({POSTGRES_MIGRATION_LOCK_ID})"
            )
    return applied_now


def migration_dsn(env: Mapping[str, str]) -> str | None:
    """Return the connection string to migrate with, if one is configured."""
    return env.get("DATABASE_URL_UNPOOLED") or env.get("DATABASE_URL") or None


def main() -> None:
    """Apply pending migrations to the database named in the environment."""
    dsn = migration_dsn(os.environ)
    if not dsn:
        sys.exit("DATABASE_URL is not set.")
    applied = asyncio.run(migrate(dsn))
    print("Applied: " + ", ".join(applied) if applied else "Database is up to date.")


if __name__ == "__main__":
    main()
