"""Ports for the calendar: its source, the categorizer and the store of connections."""

# system imports
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

# local imports
from app.domain.calendar import CalendarConnection, CalendarEvents
from app.domain.records import AppointmentCategory, HealthRecord


@dataclass(frozen=True)
class CalendarAttempt:
    """Secrets of one authorization, kept in a short-lived cookie."""

    state: str
    code_verifier: str
    owner: str
    """Keyed hash of the account that started it: no other one can finish it."""


class CalendarSource(Protocol):
    """Connector to one calendar service.

    Methods raise ``InvalidState`` if the user must give access (again), and
    ``Unavailable`` if the service does not answer properly."""

    @property
    def id(self) -> str: ...

    def authorization_url(self, attempt: CalendarAttempt) -> str:
        """Where to send the browser to give access."""
        ...

    async def exchange(self, code: str, attempt: CalendarAttempt) -> str:
        """Swap the code for a refresh token."""
        ...

    async def events(
        self, refresh_token: str, start: datetime, end: datetime
    ) -> CalendarEvents: ...

    async def revoke(self, refresh_token: str) -> None:
        """Give the access back. Best effort: never raises."""
        ...

    def event_url(self, event_id: str, address: str) -> str: ...


class AppointmentCategorizer(Protocol):
    async def categorize(self, titles: list[str]) -> list[AppointmentCategory | None]:
        """One answer per title, in order. None: neither health nor travel."""
        ...


@dataclass(frozen=True)
class StoredCalendar:
    connection: CalendarConnection | None
    version: bytes | None
    """Opaque: says which state was read. None if nothing was stored yet."""


class CalendarRepository(Protocol):
    """Connection of a twin. Implementations encrypt before persisting."""

    async def calendar(self, twin_id: str) -> StoredCalendar: ...

    async def save_calendar(
        self,
        twin_id: str,
        connection: CalendarConnection | None,
        version: bytes | None,
        *,
        added: Sequence[HealthRecord] = (),
        changed: Sequence[HealthRecord] = (),
        removed: Sequence[str] = (),
    ) -> bool:
        """Save the connection and the records of an import, all or nothing. False,
        and nothing is saved, if the connection is no longer that of ``version``."""
        ...
