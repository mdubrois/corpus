"""In-memory adapters, for tests and local development without a database."""

# system imports
from collections.abc import Collection, Sequence
from datetime import date, datetime

# local imports
from app.adapters.outbound.encryption import Sealed
from app.adapters.outbound.health_repository import ConnectionSlot
from app.application.ports.system import Limit
from app.domain.account import Account, Consent, Session
from app.domain.ai import Tokens, month_of
from app.domain.security import SecurityEvent, expired_month
from app.domain.storage import DatabaseSizes


class InMemoryRecordStore:
    def __init__(self) -> None:
        self.keys: dict[str, Sealed] = {}
        self.records: dict[str, dict[str, bytes]] = {}
        self.connections: dict[tuple[ConnectionSlot, str], bytes] = {}
        self.chunks: dict[str, dict[str, dict[str, bytes]]] = {}
        """By twin, then by document."""

    async def add_twin(self, twin_id: str, key: Sealed) -> None:
        self.keys.setdefault(twin_id, key)
        self.records.setdefault(twin_id, {})

    async def twin_key(self, twin_id: str) -> Sealed | None:
        return self.keys.get(twin_id)

    async def delete_twin(self, twin_id: str) -> None:
        self.keys.pop(twin_id, None)
        self.records.pop(twin_id, None)
        self.chunks.pop(twin_id, None)
        self.connections.pop(("trackers", twin_id), None)
        self.connections.pop(("calendars", twin_id), None)

    async def rows(self, twin_id: str) -> list[tuple[str, bytes]]:
        return list(self.records.get(twin_id, {}).items())

    async def count(self, twin_id: str) -> int:
        return len(self.records.get(twin_id, {}))

    async def sizes(self, twin_id: str) -> DatabaseSizes:
        blobs = [*self.records.get(twin_id, {}).values()]
        blobs += [
            blob for (_, twin), blob in self.connections.items() if twin == twin_id
        ]
        return DatabaseSizes(
            records=sum(map(len, blobs)),
            search_index=sum(len(blob) for *_, blob in await self.chunk_rows(twin_id)),
            investigations=0,  # they need Postgres
        )

    async def row(self, twin_id: str, record_id: str) -> bytes | None:
        return self.records.get(twin_id, {}).get(record_id)

    async def insert(self, twin_id: str, record_id: str, blob: bytes) -> None:
        self.records[twin_id][record_id] = blob

    async def update(self, twin_id: str, record_id: str, blob: bytes) -> bool:
        if record_id not in self.records.get(twin_id, {}):
            return False
        self.records[twin_id][record_id] = blob
        return True

    async def delete(
        self, twin_id: str, record_id: str, updates: dict[str, bytes]
    ) -> bool:
        if self.records.get(twin_id, {}).pop(record_id, None) is None:
            return False
        self.chunks.get(twin_id, {}).pop(record_id, None)
        for updated_id, blob in updates.items():
            await self.update(twin_id, updated_id, blob)
        return True

    async def replace_chunks(
        self, twin_id: str, document_id: str, blobs: dict[str, bytes]
    ) -> None:
        self.chunks.setdefault(twin_id, {})[document_id] = dict(blobs)

    async def chunk_rows(self, twin_id: str) -> list[tuple[str, str, bytes]]:
        return [
            (chunk_id, document_id, blob)
            for document_id, blobs in self.chunks.get(twin_id, {}).items()
            for chunk_id, blob in blobs.items()
        ]

    async def connection(self, slot: ConnectionSlot, twin_id: str) -> bytes | None:
        return self.connections.get((slot, twin_id))

    async def swap_connection(
        self,
        slot: ConnectionSlot,
        twin_id: str,
        expected: bytes | None,
        blob: bytes,
        inserts: dict[str, bytes],
        updates: dict[str, bytes],
        deletes: Sequence[str] = (),
    ) -> bool:
        if self.connections.get((slot, twin_id)) != expected:
            return False
        self.connections[slot, twin_id] = blob
        for record_id in deletes:
            self.records[twin_id].pop(record_id, None)
        self.records[twin_id].update(inserts)
        for record_id, updated in updates.items():
            await self.update(twin_id, record_id, updated)
        return True


class InMemoryIdentityRepository:
    def __init__(self) -> None:
        self.accounts: dict[str, Account] = {}
        self._subjects: dict[bytes, str] = {}
        self._sessions: dict[bytes, tuple[Session, datetime]] = {}
        self._consents: dict[str, list[Consent]] = {}
        self._tickets: dict[bytes, tuple[str, datetime]] = {}
        self._tokens: dict[tuple[str, date], Tokens] = {}
        self._events: list[tuple[str | None, SecurityEvent]] = []
        self._once: set[bytes] = set()

    async def find_by_subject(self, subject_hash: bytes) -> Account | None:
        return self.accounts.get(self._subjects.get(subject_hash, ""))

    async def get(self, account_id: str) -> Account | None:
        return self.accounts.get(account_id)

    async def all(self) -> list[Account]:
        return list(self.accounts.values())

    async def save(self, account: Account, subject_hash: bytes) -> Account:
        owner = self._subjects.setdefault(subject_hash, account.id)
        if owner != account.id:
            return self.accounts[owner]
        self.accounts[account.id] = account
        return account

    async def update(self, account: Account) -> None:
        if account.id in self.accounts:
            self.accounts[account.id] = account

    async def delete(self, account_id: str) -> None:
        self.accounts.pop(account_id, None)
        self._consents.pop(account_id, None)
        self._subjects = {k: v for k, v in self._subjects.items() if v != account_id}
        self._sessions = {
            k: v for k, v in self._sessions.items() if v[0].account_id != account_id
        }
        self._tickets = {k: v for k, v in self._tickets.items() if v[0] != account_id}
        self._tokens = {k: v for k, v in self._tokens.items() if k[0] != account_id}
        self._events = [found for found in self._events if found[0] != account_id]

    async def add_session(self, session: Session, expires_at: datetime) -> None:
        self._sessions[session.token_hash] = (session, expires_at)

    async def get_session(self, token_hash: bytes) -> Session | None:
        found = self._sessions.get(token_hash)
        return found[0] if found else None

    async def touch_session(self, token_hash: bytes, now: datetime) -> None:
        found = self._sessions.get(token_hash)
        if found:
            session = found[0]
            updated = Session(
                token_hash=session.token_hash,
                account_id=session.account_id,
                signed_in_at=session.signed_in_at,
                last_seen_at=now,
            )
            self._sessions[token_hash] = (updated, found[1])

    async def delete_session(self, token_hash: bytes) -> None:
        self._sessions.pop(token_hash, None)

    async def delete_sessions(self, account_id: str) -> None:
        self._sessions = {
            k: v for k, v in self._sessions.items() if v[0].account_id != account_id
        }

    async def add_consent(self, account_id: str, consent: Consent) -> None:
        self._consents.setdefault(account_id, []).append(consent)

    async def consents(self, account_id: str) -> list[Consent]:
        return list(self._consents.get(account_id, []))

    async def add_export_ticket(
        self, ticket_hash: bytes, account_id: str, expires_at: datetime
    ) -> None:
        self._tickets[ticket_hash] = (account_id, expires_at)

    async def take_export_ticket(
        self, ticket_hash: bytes, account_id: str, now: datetime
    ) -> bool:
        ticket = self._tickets.get(ticket_hash)
        if ticket is None or ticket[0] != account_id:
            return False
        del self._tickets[ticket_hash]
        return ticket[1] > now

    async def add_ai_tokens(self, account_id: str, month: date, tokens: Tokens) -> None:
        known = await self.ai_tokens(account_id, month)
        self._tokens[account_id, month] = Tokens(
            known.input + tokens.input, known.output + tokens.output
        )

    async def ai_tokens(self, account_id: str, month: date) -> Tokens:
        return self._tokens.get((account_id, month), Tokens())

    async def add_event(
        self, account_id: str | None, event: SecurityEvent, once: bytes | None
    ) -> None:
        if once is not None:
            if once in self._once:
                return
            self._once.add(once)
        self._events.append((account_id, event))

    async def all_events(
        self,
        limit: int | None,
        offset: int,
        *,
        owners: Collection[str] | None = None,
        first_month: date | None = None,
        last_month: date | None = None,
    ) -> tuple[list[tuple[str | None, SecurityEvent]], int]:
        found = [
            (owner, event)
            for owner, event in reversed(self._events)
            if (owners is None or owner in owners)
            and (first_month is None or month_of(event.at) >= first_month)
            and (last_month is None or month_of(event.at) <= last_month)
        ]
        end = None if limit is None else offset + limit
        return found[offset:end], len(found)

    async def purge_expired(self, now: datetime) -> None:
        month = month_of(now)
        self._events = [
            found
            for found in self._events
            if month_of(found[1].at) > expired_month(now)
        ]
        self._tokens = {k: v for k, v in self._tokens.items() if k[1] >= month}
        self._sessions = {k: v for k, v in self._sessions.items() if v[1] > now}
        self._tickets = {k: v for k, v in self._tickets.items() if v[1] > now}


class InMemoryRateLimiter:
    def __init__(self) -> None:
        self._counts: dict[tuple[bytes, int, int], int] = {}

    async def hit(self, key: bytes, limits: tuple[Limit, ...], now: datetime) -> int:
        wait = 0
        for limit in limits:
            seconds = int(limit.window.total_seconds())
            window = int(now.timestamp()) // seconds
            bucket = (key, seconds, window)
            self._counts[bucket] = self._counts.get(bucket, 0) + 1
            if self._counts[bucket] > limit.count:
                wait = max(wait, (window + 1) * seconds - int(now.timestamp()))
        return wait
