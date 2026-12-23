"""Use cases on the calendar: connect, import appointments, disconnect."""

# system imports
import asyncio
import hmac
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime

# local imports
from app.application.ports.calendar import (
    AppointmentCategorizer,
    CalendarAttempt,
    CalendarRepository,
    CalendarSource,
)
from app.application.ports.health import HealthRepository
from app.application.ports.identity import IdentityRepository
from app.application.ports.system import Clock, Secrets
from app.domain.account import Account
from app.domain.calendar import (
    CalendarConnection,
    CalendarEvent,
    clean_location,
    import_window,
    without_identity,
)
from app.domain.errors import InvalidState, NotAllowed, NotFound, Unavailable
from app.domain.records import (
    MAX_LOCATION,
    MAX_NAME,
    MAX_RECORDS_PER_TWIN,
    Appointment,
    AppointmentCategory,
    HealthRecord,
    RecordData,
    without_links_to,
)

_SAVE_ATTEMPTS = 3
_CATEGORIZE_TIMEOUT_SECONDS = 80
"""With the calls to the calendar, below the 120 s the Vercel function may run."""


@dataclass(frozen=True)
class CalendarStatus:
    """What the user may see of the connection: never the token."""

    connected: bool
    last_synced_at: datetime | None = None


class CalendarService:
    def __init__(
        self,
        *,
        source: CalendarSource | None,
        categorizer: AppointmentCategorizer | None,
        calendars: CalendarRepository,
        health: HealthRepository,
        identities: IdentityRepository,
        clock: Clock,
        secrets: Secrets,
    ) -> None:
        self._source = source
        self._categorizer = categorizer
        self._calendars = calendars
        self._health = health
        self._identities = identities
        self._clock = clock
        self._secrets = secrets

    async def status(self, twin_id: str) -> CalendarStatus:
        return _status((await self._calendars.calendar(twin_id)).connection)

    # ------------------------------------------------------------ connection

    def begin(self, account: Account) -> tuple[str, CalendarAttempt]:
        """Return the address to send the browser to, and the secrets to check when
        it comes back."""
        source, _ = self._ready()
        attempt = CalendarAttempt(
            state=self._secrets.new_token(),
            code_verifier=self._secrets.new_token() + self._secrets.new_token(),
            owner=self._owner(account),
        )
        return source.authorization_url(attempt), attempt

    async def connect(
        self, account: Account, code: str, state: str, attempt: CalendarAttempt | None
    ) -> CalendarStatus:
        """Finish what ``begin`` started, in the same browser and account."""
        source, _ = self._ready()
        if (
            attempt is None
            or not hmac.compare_digest(state.encode(), attempt.state.encode())
            or not hmac.compare_digest(self._owner(account), attempt.owner)
        ):
            raise InvalidState("calendar_connection_failed")
        token = await source.exchange(code, attempt)
        return _status(
            await self._change(
                account.twin_id,
                lambda known: (
                    replace(known, refresh_token=token)
                    if known
                    else CalendarConnection(refresh_token=token)
                ),
            )
        )

    async def disconnect(self, account: Account) -> None:
        """Forget the token and the address. Imported appointments stay."""
        known = (await self._calendars.calendar(account.twin_id)).connection
        if known is None:
            return
        await self._change(account.twin_id, lambda _: None)
        await self._save_address(account.id, None)
        if self._source:
            await self._source.revoke(known.refresh_token)

    # ------------------------------------------------------------ appointments

    def event_url(self, account: Account, data: RecordData) -> str | None:
        """Link to the event of an imported appointment. Built when it is shown,
        because it contains the address of the calendar."""
        if (
            self._source is None
            or account.calendar_address is None
            or not isinstance(data, Appointment)
            or data.source != self._source.id
            or data.source_ref is None
        ):
            return None
        return self._source.event_url(data.source_ref, account.calendar_address)

    async def sync(self, account: Account) -> CalendarStatus:
        """Make the appointments of the window match those of the calendar. Only the
        titles never seen before are sent to the categorizer."""
        source, categorizer = self._ready()
        twin_id = account.twin_id
        stored = await self._calendars.calendar(twin_id)
        if stored.connection is None:
            raise NotFound("calendar_not_connected")
        now = self._clock.now()
        start, end = import_window(now)
        found = await source.events(stored.connection.refresh_token, start, end)
        events = [
            replace(
                event,
                title=title,
                location=clean_location(event.location, account.name)[:MAX_LOCATION],
            )
            for event in found.items
            if (title := without_identity(event.title, account.name)[:MAX_NAME])
        ]
        categories = await self._categorize(
            twin_id, events, stored.connection.ignored, categorizer, source.id, now
        )
        # Read again: the user may have hidden an appointment in the meantime.
        records = await self._health.all(twin_id)
        added, changed, removed = self._merge(
            records, events, categories, source.id, (start, end), now
        )
        synced = replace(
            stored.connection,
            last_synced_at=now,
            ignored=[
                self._title_hash(twin_id, title)
                for title, category in categories.items()
                if category is None
            ],
        )
        saved = await self._calendars.save_calendar(
            twin_id,
            synced,
            stored.version,
            added=added,
            changed=changed,
            removed=removed,
        )
        if not saved:  # another tab synced, or the user disconnected: that one wins
            return await self.status(twin_id)
        if found.address:
            await self._save_address(account.id, found.address)
        return _status(synced)

    async def _categorize(
        self,
        twin_id: str,
        events: list[CalendarEvent],
        ignored: list[str],
        categorizer: AppointmentCategorizer,
        source_id: str,
        now: datetime,
    ) -> dict[str, AppointmentCategory | None]:
        """Category of each title. A weekly appointment counts as one title: what the
        user corrected on one, last, goes for the others."""
        known = [
            (record.data.category_edited, record.updated_at or now, record.data)
            for record in await self._health.all(twin_id)
            if isinstance(record.data, Appointment)
            and record.data.source == source_id
            and record.data.category
        ]
        known.sort(key=lambda item: item[:2])  # the last one wins
        categories: dict[str, AppointmentCategory | None] = {
            data.name: data.category for _, _, data in known
        }
        hashes = set(ignored)
        titles = list(dict.fromkeys(event.title for event in events))
        for title in titles:
            if title not in categories and self._title_hash(twin_id, title) in hashes:
                categories[title] = None
        new = [title for title in titles if title not in categories]
        if new:
            try:
                async with asyncio.timeout(_CATEGORIZE_TIMEOUT_SECONDS):
                    answers = await categorizer.categorize(new)
            except TimeoutError as error:
                raise Unavailable("agent_unavailable") from error
            categories.update(zip(new, answers, strict=True))
        return {title: categories[title] for title in titles}

    def _merge(
        self,
        records: list[HealthRecord],
        events: list[CalendarEvent],
        categories: dict[str, AppointmentCategory | None],
        source_id: str,
        window: tuple[datetime, datetime],
        now: datetime,
    ) -> tuple[list[HealthRecord], list[HealthRecord], list[str]]:
        """Records to add, to change, and ids to remove."""
        known = {
            record.data.source_ref: record
            for record in records
            if isinstance(record.data, Appointment) and record.data.source == source_id
        }
        added: list[HealthRecord] = []
        changed: list[HealthRecord] = []
        kept: set[str] = set()
        for event in {event.id: event for event in events}.values():
            record = known.get(event.id)
            current = (
                record.data if record and isinstance(record.data, Appointment) else None
            )
            edited = current is not None and current.category_edited
            category = (
                current.category if current and edited else categories[event.title]
            )
            if category is None:
                continue
            data = Appointment(
                name=event.title,
                date_time=event.date_time,
                all_day=event.all_day,
                location=event.location,
                category=category,
                source=source_id,
                source_ref=event.id,
                # What the user chose here.
                category_edited=edited,
                hidden=current.hidden if current else False,
                condition_ids=current.condition_ids if current else [],
            )
            if record is None:
                added.append(
                    HealthRecord(
                        id=self._secrets.new_id(),
                        data=data,
                        created_at=now,
                        updated_at=now,
                        created_by=source_id,
                        updated_by=source_id,
                    )
                )
                continue
            kept.add(record.id)
            if data != current:
                changed.append(
                    replace(record, data=data, updated_at=now, updated_by=source_id)
                )
        # Cancelled, declined or moved out of the window. Older ones are history.
        start, end = window
        removed = [
            record.id
            for record in known.values()
            if record.id not in kept and start <= record.moment < end
        ]
        changed += without_links_to(set(removed), records, now, source_id)
        if len(records) + len(added) - len(removed) > MAX_RECORDS_PER_TWIN:
            raise InvalidState("too_many_records")
        return added, changed, removed

    # ------------------------------------------------------------ helpers

    def _ready(self) -> tuple[CalendarSource, AppointmentCategorizer]:
        if self._source is None:
            raise NotAllowed("google_disabled")
        if self._categorizer is None:
            raise Unavailable("agent_disabled")
        return self._source, self._categorizer

    def _owner(self, account: Account) -> str:
        return self._secrets.digest("calendar-owner", account.id).hex()

    def _title_hash(self, twin_id: str, title: str) -> str:
        return self._secrets.digest("calendar-title", f"{twin_id}\0{title}").hex()[:16]

    async def _save_address(self, account_id: str, address: str | None) -> None:
        """On the latest account: preferences may have changed during a sync."""
        account = await self._identities.get(account_id)
        if account and account.calendar_address != address:
            await self._identities.update(replace(account, calendar_address=address))

    async def _change(
        self,
        twin_id: str,
        change: Callable[[CalendarConnection | None], CalendarConnection | None],
    ) -> CalendarConnection | None:
        """Apply ``change`` to the latest connection, even if a sync is running."""
        for _ in range(_SAVE_ATTEMPTS):
            stored = await self._calendars.calendar(twin_id)
            wanted = change(stored.connection)
            if await self._calendars.save_calendar(twin_id, wanted, stored.version):
                return wanted
        raise Unavailable("tracker_busy")


def _status(connection: CalendarConnection | None) -> CalendarStatus:
    if connection is None:
        return CalendarStatus(connected=False)
    return CalendarStatus(connected=True, last_synced_at=connection.last_synced_at)
