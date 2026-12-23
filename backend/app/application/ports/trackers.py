"""Ports for trackers: one connector per source, and the store of their connections."""

# system imports
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Protocol

# local imports
from app.domain.records import DailySummary, HealthRecord
from app.domain.tracker import Connections


class TrackerSource(Protocol):
    """Connector to one source. Gets the user's key, and nothing else about them.

    Both methods raise ``InvalidState`` if the source refuses the key, and
    ``Unavailable`` if it does not answer properly."""

    @property
    def id(self) -> str: ...

    async def check_key(self, api_key: str) -> None: ...

    async def daily_summaries(
        self, api_key: str, start: date, end: date
    ) -> list[DailySummary]:
        """Days that have data, from ``start`` to ``end`` included."""
        ...


@dataclass(frozen=True)
class StoredConnections:
    connections: Connections
    version: bytes | None
    """Opaque: says which state was read. None if nothing was stored yet."""


class TrackerRepository(Protocol):
    """Connections of a twin. Implementations encrypt before persisting."""

    async def connections(self, twin_id: str) -> StoredConnections: ...

    async def save_connections(
        self,
        twin_id: str,
        connections: Connections,
        version: bytes | None,
        *,
        added: Sequence[HealthRecord] = (),
        changed: Sequence[HealthRecord] = (),
    ) -> bool:
        """Save the connections and the records of an import, all or nothing. False,
        and nothing is saved, if the connections are no longer those of ``version``."""
        ...
