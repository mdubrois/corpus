"""Connections to trackers (smartwatches and their apps)."""

# system imports
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta

# local imports
from app.domain.records import Activity, DailySummary, Reading

FIRST_IMPORT = timedelta(days=365)
OVERLAP = timedelta(days=7)
"""Days asked again at each sync: a watch can send its data to its own app days late."""
IMPORT_VERSION = 2
"""Raise it when a sync imports more kinds of data: the past year is then asked again.
1: sleep, weight and activities. 2: title and page of the activities."""


@dataclass(frozen=True)
class TrackerData:
    """What a source gives for a period."""

    days: list[DailySummary] = field(default_factory=list)
    activities: list[Activity] = field(default_factory=list)
    """Their ``source_ref`` is still the id that the source uses."""
    readings: list[Reading] = field(default_factory=list)
    """Same for these, and their ``person_ref`` is not set yet."""
    skipped: int = 0
    """Measurements that the source cannot tell whose they are."""


@dataclass(frozen=True)
class Weighing:
    """Lets the user recognise themselves before anything is imported."""

    date_time: datetime
    weight_kg: float


@dataclass(frozen=True, kw_only=True)
class TrackerConnection:
    """What is needed to read from a source, and how far it has been read."""

    api_key: str = field(repr=False)
    """The key given by the user or, for a source with OAuth, the refresh token."""
    synced_through: date | None = None
    """Last day already imported. None before the first sync."""
    last_synced_at: datetime | None = None
    import_version: int = 0
    """``IMPORT_VERSION`` at the last sync."""
    # Only for a source with OAuth, whose account can hold several people.
    user_id: str | None = field(default=None, repr=False)
    """The person who gave access, as the source knows them."""
    confirmed: bool = True
    """False until the user says that it is them: nothing is imported before."""
    last_weighing: Weighing | None = field(default=None, repr=False)
    """What the user is shown to decide. Forgotten once they have."""
    skipped: int = 0
    """Measurements left out by the last sync, see ``TrackerData``."""

    @property
    def key_ending(self) -> str:
        """Enough for the user to recognise the key, and nothing more."""
        return self.api_key[-3:]

    def days_to_sync(self, now: datetime) -> tuple[date, date]:
        """First and last day to ask for. The user's day can be one ahead of UTC."""
        today = now.date()
        complete = self.import_version >= IMPORT_VERSION
        through = self.synced_through if complete else None
        since = through - OVERLAP if through else None
        oldest = today - FIRST_IMPORT
        return (max(since, oldest) if since else oldest), today + timedelta(days=1)

    def updated_since(self, now: datetime) -> tuple[date, datetime | None]:
        """For a source that tells what changed: the oldest day to keep, and since when
        to ask for changes. None if everything must be read."""
        known = self.last_synced_at if self.import_version >= IMPORT_VERSION else None
        return now.date() - FIRST_IMPORT, known - timedelta(days=1) if known else None

    def synced(self, now: datetime) -> "TrackerConnection":
        return replace(
            self,
            synced_through=now.date(),
            last_synced_at=now,
            import_version=IMPORT_VERSION,
        )


Connections = dict[str, TrackerConnection]
"""Connections of one twin, by source id."""
