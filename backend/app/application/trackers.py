"""Use cases on trackers: connect, sync, disconnect."""

# system imports
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime

# local imports
from app.application.ports.health import HealthRepository
from app.application.ports.system import Clock, Secrets
from app.application.ports.trackers import TrackerRepository, TrackerSource
from app.domain.calendar import without_identity
from app.domain.errors import InvalidState, NotFound, Unavailable
from app.domain.records import (
    MAX_RECORDS_PER_TWIN,
    Activity,
    DailySummary,
    HealthRecord,
    RecordData,
)
from app.domain.tracker import Connections, TrackerConnection, TrackerData

_SAVE_ATTEMPTS = 3
_Change = Callable[[Connections], Connections]


@dataclass(frozen=True)
class TrackerStatus:
    """What the user may see of a connection: never the key itself."""

    connected: bool
    key_ending: str | None = None
    last_synced_at: datetime | None = None


class TrackerService:
    def __init__(
        self,
        *,
        sources: list[TrackerSource],
        trackers: TrackerRepository,
        health: HealthRepository,
        clock: Clock,
        secrets: Secrets,
    ) -> None:
        self._sources = {source.id: source for source in sources}
        self._trackers = trackers
        self._health = health
        self._clock = clock
        self._secrets = secrets

    async def status(self, twin_id: str, source_id: str) -> TrackerStatus:
        stored = await self._trackers.connections(twin_id)
        return _status(stored.connections.get(source_id))

    async def connect(
        self, twin_id: str, source_id: str, api_key: str
    ) -> TrackerStatus:
        """Save a key once the source accepts it. A renewed key keeps the sync date."""
        await self._sources[source_id].check_key(api_key)

        def change(connections: Connections) -> Connections:
            known = connections.get(source_id)
            connection = (
                replace(known, api_key=api_key)
                if known
                else TrackerConnection(api_key=api_key)
            )
            return {**connections, source_id: connection}

        saved = await self._change(twin_id, change)
        return _status(saved[source_id])

    async def disconnect(self, twin_id: str, source_id: str) -> None:
        """Forget the key. What was already imported stays."""
        await self._change(
            twin_id,
            lambda connections: {
                name: connection
                for name, connection in connections.items()
                if name != source_id
            },
        )

    async def sync(
        self, twin_id: str, source_id: str, owner_name: str
    ) -> TrackerStatus:
        """Import what is new since the last sync, or the last year the first time.
        ``owner_name`` is only used to remove it from the titles of the activities."""
        stored = await self._trackers.connections(twin_id)
        connection = stored.connections.get(source_id)
        if connection is None:
            raise NotFound("tracker_not_connected")
        now = self._clock.now()
        start, end = connection.days_to_sync(now)
        data = await self._sources[source_id].read(connection.api_key, start, end)
        data = replace(
            data,
            activities=[
                replace(
                    activity,
                    source_ref=self._reference(twin_id, activity),
                    source_title=without_identity(activity.source_title, owner_name),
                )
                for activity in data.activities
            ],
        )
        added, changed = await self._merge(twin_id, source_id, data, now)
        synced = connection.synced(now)
        saved = await self._trackers.save_connections(
            twin_id,
            {**stored.connections, source_id: synced},
            stored.version,
            added=added,
            changed=changed,
        )
        # Not saved: another tab synced, or the user changed the key, in the meantime.
        # That one wins, and this import is dropped rather than stored twice.
        return _status(synced) if saved else await self.status(twin_id, source_id)

    async def _merge(
        self, twin_id: str, source_id: str, data: TrackerData, now: datetime
    ) -> tuple[list[HealthRecord], list[HealthRecord]]:
        """Records to add, and known ones whose values changed."""
        records = await self._health.all(twin_id)
        known = {
            key: record
            for record in records
            if (key := _key(record.data)) and key[0] == source_id
        }
        added: list[HealthRecord] = []
        changed: list[HealthRecord] = []
        items: list[DailySummary | Activity] = [*data.days, *data.activities]
        found = {key: item for item in items if (key := _key(item))}
        for key, item in found.items():
            record = known.get(key)
            if record is None:
                added.append(
                    HealthRecord(
                        id=self._secrets.new_id(),
                        data=item,
                        created_at=now,
                        updated_at=now,
                        created_by=source_id,
                        updated_by=source_id,
                    )
                )
                continue
            if isinstance(item, Activity) and isinstance(record.data, Activity):
                item = item.with_texts_of(record.data)
            if record.data != item:
                changed.append(
                    replace(record, data=item, updated_at=now, updated_by=source_id)
                )
        if len(records) + len(added) > MAX_RECORDS_PER_TWIN:
            raise InvalidState("too_many_records")
        return added, changed

    def _reference(self, twin_id: str, activity: Activity) -> str:
        value = f"{twin_id}\0{activity.source}\0{activity.source_ref}"
        return self._secrets.digest("tracker-activity", value).hex()

    async def _change(self, twin_id: str, change: _Change) -> Connections:
        """Apply ``change`` to the latest connections, even if a sync is running."""
        for _ in range(_SAVE_ATTEMPTS):
            stored = await self._trackers.connections(twin_id)
            wanted = change(stored.connections)
            if wanted == stored.connections or await self._trackers.save_connections(
                twin_id, wanted, stored.version
            ):
                return wanted
        raise Unavailable("tracker_busy")


def _key(data: RecordData) -> tuple[str, date | str] | None:
    """What an import recognises a record by. None if it is not from a tracker."""
    if isinstance(data, DailySummary):
        return data.source, data.date
    if isinstance(data, Activity) and data.source and data.source_ref:
        return data.source, data.source_ref
    return None


def _status(connection: TrackerConnection | None) -> TrackerStatus:
    if connection is None:
        return TrackerStatus(connected=False)
    return TrackerStatus(
        connected=True,
        key_ending=connection.key_ending,
        last_synced_at=connection.last_synced_at,
    )
