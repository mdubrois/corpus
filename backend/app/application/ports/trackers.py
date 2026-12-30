"""Ports for trackers: one connector per source, and the store of their connections."""

# system imports
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Protocol

# local imports
from app.domain.records import HealthRecord
from app.domain.tracker import Connections, TrackerData, Weighing


class TrackerSource(Protocol):
    """Connector to one source. Gets the user's key, and nothing else about them.

    Both methods raise ``InvalidState`` if the source refuses the key, and
    ``Unavailable`` if it does not answer properly."""

    @property
    def id(self) -> str: ...

    async def check_key(self, api_key: str) -> None: ...

    async def read(self, api_key: str, start: date, end: date) -> TrackerData:
        """Days that have data and activities, from ``start`` to ``end`` included."""
        ...


@dataclass(frozen=True)
class TrackerAttempt:
    """Secrets of one authorization, kept in a short-lived cookie."""

    state: str
    owner: str
    """Keyed hash of the account that started it: no other one can finish it."""
    code_verifier: str = field(default="", repr=False)
    """For PKCE, if the source knows it."""


@dataclass(frozen=True)
class TrackerAccess:
    user_id: str
    """The person who gave access: an account of the source can hold several."""
    access_token: str = field(repr=False)
    refresh_token: str = field(repr=False)
    """Replaces the last one, which soon stops working."""


class OAuthTrackerSource(Protocol):
    """Connector to a source where the user signs in, instead of giving a key.

    Methods raise ``InvalidState`` if the user must give access (again), and
    ``Unavailable`` if the source does not answer properly."""

    @property
    def id(self) -> str: ...

    @property
    def is_shared(self) -> bool:
        """Whether an account there can hold several people: the user must then confirm
        that the one who gave access is them."""
        ...

    def authorization_url(self, attempt: TrackerAttempt) -> str:
        """Where to send the browser to give access."""
        ...

    async def exchange(self, code: str, code_verifier: str) -> TrackerAccess: ...

    async def renew(self, refresh_token: str) -> TrackerAccess: ...

    async def last_weighing(self, access_token: str, oldest: date) -> Weighing | None:
        """The last one that is surely of this person. Only for a shared account."""
        ...

    async def read(
        self, access_token: str, oldest: date, updated_since: datetime | None
    ) -> TrackerData:
        """What was measured from ``oldest`` on, or only what may have changed."""
        ...

    async def revoke(self, user_id: str, refresh_token: str) -> None:
        """Give the access back. Best effort: never raises."""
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
        removed: Sequence[str] = (),
    ) -> bool:
        """Save the connections and the records of an import, all or nothing. False,
        and nothing is saved, if the connections are no longer those of ``version``."""
        ...
