"""Connections to trackers (smartwatches and their apps)."""

# system imports
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta

FIRST_IMPORT = timedelta(days=365)
OVERLAP = timedelta(days=7)
"""Days asked again at each sync: a watch can send its data to its own app days late."""


@dataclass(frozen=True, kw_only=True)
class TrackerConnection:
    """What is needed to read from a source, and how far it has been read."""

    api_key: str = field(repr=False)
    synced_through: date | None = None
    """Last day already imported. None before the first sync."""
    last_synced_at: datetime | None = None

    @property
    def key_ending(self) -> str:
        """Enough for the user to recognise the key, and nothing more."""
        return self.api_key[-3:]

    def days_to_sync(self, now: datetime) -> tuple[date, date]:
        """First and last day to ask for. The user's day can be one ahead of UTC."""
        today = now.date()
        since = self.synced_through - OVERLAP if self.synced_through else None
        oldest = today - FIRST_IMPORT
        return (max(since, oldest) if since else oldest), today + timedelta(days=1)

    def synced(self, now: datetime) -> "TrackerConnection":
        return replace(self, synced_through=now.date(), last_synced_at=now)


Connections = dict[str, TrackerConnection]
"""Connections of one twin, by source id."""
