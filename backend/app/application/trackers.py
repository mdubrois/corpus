"""Use cases on trackers: connect, sync, disconnect."""

# system imports
import hmac
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime

# local imports
from app.application.ports.health import HealthRepository
from app.application.ports.system import Clock, Secrets
from app.application.ports.trackers import (
    OAuthTrackerSource,
    TrackerAccess,
    TrackerAttempt,
    TrackerRepository,
    TrackerSource,
)
from app.domain.calendar import without_identity
from app.domain.errors import InvalidState, NotAllowed, NotFound, Unavailable
from app.domain.records import (
    MAX_RECORDS_PER_TWIN,
    Activity,
    DailySummary,
    HealthRecord,
    Reading,
    RecordData,
    without_links_to,
)
from app.domain.tracker import (
    FIRST_IMPORT,
    Connections,
    TrackerConnection,
    TrackerData,
    Weighing,
)

_SAVE_ATTEMPTS = 3
_Change = Callable[[Connections], Connections]


@dataclass(frozen=True)
class TrackerStatus:
    """What the user may see of a connection: never the key itself."""

    connected: bool
    key_ending: str | None = None
    last_synced_at: datetime | None = None
    needs_confirmation: bool = False
    """The user must first say that the person who gave access is them."""
    last_weighing: Weighing | None = None
    """To help them, until they have."""
    skipped: int = 0
    """Measurements of the last sync that may be of someone else."""


class TrackerService:
    def __init__(
        self,
        *,
        sources: list[TrackerSource],
        oauth_sources: list[OAuthTrackerSource],
        trackers: TrackerRepository,
        health: HealthRepository,
        clock: Clock,
        secrets: Secrets,
    ) -> None:
        self._sources = {source.id: source for source in sources}
        self._oauth_sources = {source.id: source for source in oauth_sources}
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

    # ------------------------------------------------------------ OAuth

    def begin(self, account_id: str, source_id: str) -> tuple[str, TrackerAttempt]:
        """Return the address to send the browser to, and the secrets to check when
        it comes back."""
        source = self._oauth_source(source_id)
        attempt = TrackerAttempt(
            state=self._secrets.new_token(),
            owner=self._owner(account_id, source_id),
            code_verifier=self._secrets.new_token() + self._secrets.new_token(),
        )
        return source.authorization_url(attempt), attempt

    async def finish(
        self,
        twin_id: str,
        account_id: str,
        source_id: str,
        code: str,
        state: str,
        attempt: TrackerAttempt | None,
    ) -> TrackerStatus:
        """Finish what ``begin`` started, in the same browser and account. A person seen
        for the first time must be confirmed before anything is imported, if an account
        of the source can hold several."""
        source = self._oauth_source(source_id)
        if (
            attempt is None
            or not hmac.compare_digest(state.encode(), attempt.state.encode())
            or not hmac.compare_digest(
                self._owner(account_id, source_id), attempt.owner
            )
        ):
            raise InvalidState(f"{source_id}_connection_failed")
        access = await source.exchange(code, attempt.code_verifier)
        person = self._person(twin_id, source_id, access.user_id)
        people = {
            record.data.person_ref
            for record in await self._health.all(twin_id)
            if isinstance(record.data, DailySummary | Reading)
            and record.data.source == source_id
        }
        if people - {person}:
            raise InvalidState("tracker_other_person")
        confirmed = bool(people) or not source.is_shared
        oldest = self._clock.now().date() - FIRST_IMPORT
        weighing = (
            None
            if confirmed
            else await source.last_weighing(access.access_token, oldest)
        )

        def change(connections: Connections) -> Connections:
            known = connections.get(source_id)
            if known and known.user_id == access.user_id:
                connection = replace(known, api_key=access.refresh_token)
            else:
                connection = TrackerConnection(
                    api_key=access.refresh_token,
                    user_id=access.user_id,
                    confirmed=confirmed,
                    last_weighing=weighing,
                )
            return {**connections, source_id: connection}

        return _status((await self._change(twin_id, change))[source_id])

    async def confirm(self, twin_id: str, source_id: str) -> TrackerStatus:
        """The user says that the person who gave access is them."""

        def change(connections: Connections) -> Connections:
            known = connections.get(source_id)
            if known is None:
                raise NotFound("tracker_not_connected")
            confirmed = replace(known, confirmed=True, last_weighing=None)
            return {**connections, source_id: confirmed}

        return _status((await self._change(twin_id, change))[source_id])

    def _oauth_source(self, source_id: str) -> OAuthTrackerSource:
        source = self._oauth_sources.get(source_id)
        if source is None:
            raise NotAllowed(f"{source_id}_disabled")
        return source

    def _owner(self, account_id: str, source_id: str) -> str:
        return self._secrets.digest("tracker-owner", f"{account_id}\0{source_id}").hex()

    def _person(self, twin_id: str, source_id: str, user_id: str) -> str:
        value = f"{twin_id}\0{source_id}\0{user_id}"
        return self._secrets.digest("tracker-person", value).hex()

    # ------------------------------------------------------------ end

    async def disconnect(
        self, twin_id: str, source_id: str, *, delete_data: bool = False
    ) -> None:
        """Forget the key or the access. What was already imported stays, unless the
        user wants it deleted too."""
        for _ in range(_SAVE_ATTEMPTS):
            stored = await self._trackers.connections(twin_id)
            known = stored.connections.get(source_id)
            records = await self._health.all(twin_id) if delete_data else []
            removed = {r.id for r in records if _source(r.data) == source_id}
            if known is None and not removed:
                return
            others = {
                name: connection
                for name, connection in stored.connections.items()
                if name != source_id
            }
            if await self._trackers.save_connections(
                twin_id,
                others,
                stored.version,
                changed=without_links_to(removed, records, self._clock.now(), twin_id),
                removed=sorted(removed),
            ):
                source = self._oauth_sources.get(source_id)
                if source and known and known.user_id:
                    await source.revoke(known.user_id, known.api_key)
                return
        raise Unavailable("tracker_busy")

    async def revoke_all(self, twin_id: str) -> None:
        """Before the account is erased: give back what the user signed in for."""
        for source_id in self._oauth_sources:
            await self.disconnect(twin_id, source_id)

    # ------------------------------------------------------------ sync

    async def sync(
        self, twin_id: str, source_id: str, owner_name: str
    ) -> TrackerStatus:
        """Import what is new since the last sync, or the last year the first time.
        ``owner_name`` is only used to remove it from the texts of the source."""
        stored = await self._trackers.connections(twin_id)
        connection = stored.connections.get(source_id)
        if connection is None:
            raise NotFound("tracker_not_connected")
        if not connection.confirmed:
            raise InvalidState("tracker_not_confirmed")
        now = self._clock.now()
        if connection.user_id:
            connection, access = await self._renew(twin_id, source_id, connection)
            data = await self._oauth_source(source_id).read(
                access.access_token, *connection.updated_since(now)
            )
        else:
            start, end = connection.days_to_sync(now)
            data = await self._sources[source_id].read(connection.api_key, start, end)
        person = self._person(twin_id, source_id, connection.user_id or "")
        data = replace(
            data,
            days=[
                replace(
                    day,
                    person_ref=person if connection.user_id else None,
                    tags=[
                        replace(
                            tag,
                            name=without_identity(tag.name, owner_name),
                            comment=without_identity(tag.comment, owner_name),
                        )
                        for tag in day.tags
                    ],
                )
                for day in data.days
            ],
            activities=[
                replace(
                    activity,
                    source_ref=self._reference(twin_id, activity),
                    source_title=without_identity(activity.source_title, owner_name),
                )
                for activity in data.activities
            ],
            readings=[
                replace(
                    reading,
                    source_ref=self._reference(twin_id, reading),
                    person_ref=person,
                )
                for reading in data.readings
            ],
        )
        synced = replace(connection.synced(now), skipped=data.skipped)
        for _ in range(_SAVE_ATTEMPTS):
            stored = await self._trackers.connections(twin_id)
            if stored.connections.get(source_id) != connection:
                # Another tab synced, or the user changed the key, in the meantime. That
                # one wins, and this import is dropped rather than stored twice.
                return _status(stored.connections.get(source_id))
            added, changed = await self._merge(twin_id, source_id, data, now)
            if await self._trackers.save_connections(
                twin_id,
                {**stored.connections, source_id: synced},
                stored.version,
                added=added,
                changed=changed,
            ):
                return _status(synced)
            # Another source synced at the same time: they share what is saved.
        raise Unavailable("tracker_busy")

    async def _renew(
        self, twin_id: str, source_id: str, connection: TrackerConnection
    ) -> tuple[TrackerConnection, TrackerAccess]:
        """Get an access, and save the new refresh token before anything else: if the
        sync then fails, the last one no longer works."""
        source = self._oauth_source(source_id)
        access = await source.renew(connection.api_key)
        renewed = replace(connection, api_key=access.refresh_token)

        def change(connections: Connections) -> Connections:
            known = connections.get(source_id)
            if known is None or known.user_id != connection.user_id:
                raise NotFound("tracker_not_connected")
            return {
                **connections,
                source_id: replace(known, api_key=access.refresh_token),
            }

        await self._change(twin_id, change)
        return renewed, access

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
        items: list[DailySummary | Activity | Reading] = [
            *data.days,
            *data.activities,
            *data.readings,
        ]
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

    def _reference(self, twin_id: str, item: Activity | Reading) -> str:
        value = f"{twin_id}\0{item.source}\0{item.source_ref}"
        return self._secrets.digest(f"tracker-{item.kind}", value).hex()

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
    if isinstance(data, Activity | Reading) and data.source and data.source_ref:
        return data.source, data.source_ref
    return None


def _source(data: RecordData) -> str | None:
    key = _key(data)
    return key[0] if key else None


def _status(connection: TrackerConnection | None) -> TrackerStatus:
    if connection is None:
        return TrackerStatus(connected=False)
    return TrackerStatus(
        connected=True,
        key_ending=None if connection.user_id else connection.key_ending,
        last_synced_at=connection.last_synced_at,
        needs_confirmation=not connection.confirmed,
        last_weighing=connection.last_weighing,
        skipped=connection.skipped,
    )
