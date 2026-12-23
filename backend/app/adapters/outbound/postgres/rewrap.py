"""Re-encrypt twin keys and accounts with the newest master key.

    uv run python -m app.adapters.outbound.postgres.rewrap

Rotation: add a new version to MASTER_KEYS, deploy, run this, then remove the old one.
Records are untouched: their data keys do not change, only how these are wrapped.
"""

# system imports
import asyncio
import os
import sys

# third-party imports
from sqlalchemy import select, update

# local imports
from app.adapters.outbound.encryption import MasterKeys, Sealed
from app.adapters.outbound.health_repository import TWIN_KEY_PURPOSE
from app.adapters.outbound.postgres.connection import create_engine
from app.adapters.outbound.postgres.stores import ACCOUNT_PURPOSE
from app.adapters.outbound.postgres.tables import accounts, twins


async def rewrap(dsn: str, keys: MasterKeys) -> int:
    """Return how many rows were rewrapped. Safe to run again after an interruption."""
    total = 0
    engine = create_engine(dsn)
    targets = (
        (twins, twins.c.wrapped_key, TWIN_KEY_PURPOSE),
        (accounts, accounts.c.sealed, ACCOUNT_PURPOSE),
    )
    for table, column, purpose in targets:
        outdated = table.c.key_version != keys.current_version
        async with engine.begin() as conn:
            query = select(table.c.id, table.c.key_version, column).where(outdated)
            for row_id, version, blob in (
                await conn.execute(query.with_for_update())
            ).all():
                plaintext = keys.open(purpose, Sealed(version, blob), row_id)
                sealed = keys.seal(purpose, plaintext, row_id)
                await conn.execute(
                    update(table)
                    .where(table.c.id == row_id)
                    .values({"key_version": sealed.key_version, column: sealed.blob})
                )
                total += 1
    return total


def main() -> None:
    """Rewrap the database named in the environment."""
    dsn, keys = os.environ.get("DATABASE_URL"), os.environ.get("MASTER_KEYS")
    if not dsn or not keys:
        sys.exit("DATABASE_URL and MASTER_KEYS must be set.")
    print(f"Rewrapped {asyncio.run(rewrap(dsn, MasterKeys.parse(keys)))} rows.")


if __name__ == "__main__":
    main()
