"""Postgres adapters. Every statement is SQLAlchemy Core with bound parameters, and
every health query is scoped by twin id."""

# system imports
import json
from collections.abc import Collection, Sequence
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta

# third-party imports
from sqlalchemy import (
    ColumnElement,
    ScalarSelect,
    delete,
    func,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

# local imports
from app.adapters.outbound.constants import (
    ACCOUNT_PURPOSE,
    EVENT_PURPOSE,
)
from app.adapters.outbound.encryption import MasterKeys, Sealed
from app.adapters.outbound.health_repository import ConnectionSlot
from app.adapters.outbound.postgres.tables import (
    accounts,
    ai_usage,
    calendars,
    consents,
    cook_contents,
    cooks,
    document_chunks,
    export_tickets,
    rate_limits,
    records,
    security_events,
    sessions,
    trackers,
    twins,
)
from app.application.ports.system import Limit
from app.domain.account import (
    Account,
    BodyModel,
    Consent,
    ConsentPurpose,
    Language,
    Session,
    UnitSystem,
)
from app.domain.ai import Currency, Money, Tokens, month_of
from app.domain.security import SecurityEvent, SecurityEventKind, expired_month
from app.domain.storage import DatabaseSizes

_CONNECTION_TABLES = {"trackers": trackers, "calendars": calendars}


def _bytes(
    column: ColumnElement[bytes], condition: ColumnElement[bool]
) -> ScalarSelect[int]:
    """Total length of a column. Postgres knows it without reading the values."""
    total = func.coalesce(func.sum(func.octet_length(column)), 0)
    return select(total).where(condition).scalar_subquery()


def _iso(moment: datetime | None) -> str | None:
    return moment.isoformat() if moment else None


class PostgresRecordStore:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def add_twin(self, twin_id: str, key: Sealed) -> None:
        statement = insert(twins).values(
            id=twin_id,
            key_version=key.key_version,  # a version number  # gitleaks:allow
            wrapped_key=key.blob,
        )
        async with self._engine.begin() as conn:
            await conn.execute(statement.on_conflict_do_nothing())

    async def twin_key(self, twin_id: str) -> Sealed | None:
        query = select(twins.c.key_version, twins.c.wrapped_key)
        async with self._engine.connect() as conn:
            result = await conn.execute(query.where(twins.c.id == twin_id))
            row = result.one_or_none()
        return Sealed(row.key_version, row.wrapped_key) if row else None

    async def delete_twin(self, twin_id: str) -> None:
        async with self._engine.begin() as conn:  # records go with it (cascade)
            await conn.execute(delete(twins).where(twins.c.id == twin_id))
            await conn.execute(delete(cooks).where(cooks.c.owner == twin_id))

    async def rows(self, twin_id: str) -> list[tuple[str, bytes]]:
        query = select(records.c.id, records.c.blob)
        async with self._engine.connect() as conn:
            result = await conn.execute(query.where(records.c.twin_id == twin_id))
            return [(row.id, row.blob) for row in result]

    async def count(self, twin_id: str) -> int:
        query = select(func.count()).where(records.c.twin_id == twin_id)
        async with self._engine.connect() as conn:
            return (await conn.execute(query)).scalar_one()

    async def sizes(self, twin_id: str) -> DatabaseSizes:
        stored: ColumnElement[int] = _bytes(
            records.c.blob, records.c.twin_id == twin_id
        )
        for table in _CONNECTION_TABLES.values():
            stored += _bytes(table.c.blob, table.c.twin_id == twin_id)
        chunks = document_chunks.c
        owned = select(cooks.c.id).where(cooks.c.owner == twin_id)
        graphs: ColumnElement[int] = _bytes(cooks.c.graph, cooks.c.owner == twin_id)
        for table in cook_contents:
            graphs += _bytes(table.c.data, table.c.cook.in_(owned))
        query = select(
            stored.label("records"),
            _bytes(chunks.blob, chunks.twin_id == twin_id).label("search_index"),
            graphs.label("investigations"),
        )
        async with self._engine.connect() as conn:
            row = (await conn.execute(query)).one()
        return DatabaseSizes(row.records, row.search_index, row.investigations)

    async def row(self, twin_id: str, record_id: str) -> bytes | None:
        query = select(records.c.blob).where(
            records.c.id == record_id, records.c.twin_id == twin_id
        )
        async with self._engine.connect() as conn:
            return (await conn.execute(query)).scalar_one_or_none()

    async def insert(self, twin_id: str, record_id: str, blob: bytes) -> None:
        async with self._engine.begin() as conn:
            await conn.execute(
                insert(records).values(id=record_id, twin_id=twin_id, blob=blob)
            )

    async def update(self, twin_id: str, record_id: str, blob: bytes) -> bool:
        statement = (
            update(records)
            .where(records.c.id == record_id, records.c.twin_id == twin_id)
            .values(blob=blob)
        )
        async with self._engine.begin() as conn:
            return (await conn.execute(statement)).rowcount == 1

    async def delete(
        self, twin_id: str, record_id: str, updates: dict[str, bytes]
    ) -> bool:
        statement = delete(records).where(
            records.c.id == record_id, records.c.twin_id == twin_id
        )
        async with self._engine.begin() as conn:  # one transaction for all of it
            if (await conn.execute(statement)).rowcount != 1:
                return False
            # An investigation has the id of its cook graph.
            await conn.execute(
                delete(cooks).where(cooks.c.id == record_id, cooks.c.owner == twin_id)
            )
            for updated_id, blob in updates.items():
                await conn.execute(
                    update(records)
                    .where(records.c.id == updated_id, records.c.twin_id == twin_id)
                    .values(blob=blob)
                )
        return True

    async def replace_chunks(
        self, twin_id: str, document_id: str, blobs: dict[str, bytes]
    ) -> None:
        old = delete(document_chunks).where(
            document_chunks.c.document_id == document_id,
            document_chunks.c.twin_id == twin_id,
        )
        rows = [
            {"id": key, "twin_id": twin_id, "document_id": document_id, "blob": blob}
            for key, blob in blobs.items()
        ]
        async with self._engine.begin() as conn:
            await conn.execute(old)
            if rows:
                await conn.execute(insert(document_chunks), rows)

    async def chunk_rows(self, twin_id: str) -> list[tuple[str, str, bytes]]:
        table = document_chunks
        query = select(table.c.id, table.c.document_id, table.c.blob)
        async with self._engine.connect() as conn:
            result = await conn.execute(query.where(table.c.twin_id == twin_id))
            return [(row.id, row.document_id, row.blob) for row in result]

    async def connection(self, slot: ConnectionSlot, twin_id: str) -> bytes | None:
        table = _CONNECTION_TABLES[slot]
        query = select(table.c.blob).where(table.c.twin_id == twin_id)
        async with self._engine.connect() as conn:
            return (await conn.execute(query)).scalar_one_or_none()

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
        table = _CONNECTION_TABLES[slot]
        swap = (
            insert(table).values(twin_id=twin_id, blob=blob).on_conflict_do_nothing()
            if expected is None
            else update(table)
            .where(table.c.twin_id == twin_id, table.c.blob == expected)
            .values(blob=blob)
        )
        async with self._engine.begin() as conn:  # one transaction for all of it
            if (await conn.execute(swap)).rowcount != 1:
                return False
            if deletes:
                await conn.execute(
                    delete(records).where(
                        records.c.id.in_(deletes), records.c.twin_id == twin_id
                    )
                )
            if inserts:
                rows = [
                    {"id": record_id, "twin_id": twin_id, "blob": record}
                    for record_id, record in inserts.items()
                ]
                await conn.execute(insert(records), rows)
            for record_id, record in updates.items():
                await conn.execute(
                    update(records)
                    .where(records.c.id == record_id, records.c.twin_id == twin_id)
                    .values(blob=record)
                )
        return True


class PostgresIdentityRepository:
    def __init__(self, engine: AsyncEngine, master_keys: MasterKeys) -> None:
        self._engine = engine
        self._master_keys = master_keys

    def _seal(self, account: Account) -> Sealed:
        document = {
            "name": account.name,
            "email": account.email,
            "twin_id": account.twin_id,
            "is_dev": account.is_dev,
            "picture_url": account.picture_url,
            "language": account.language.value,
            "body_model": account.body_model.value,
            "unit_system": account.unit_system.value,
            "birth_date": account.birth_date and account.birth_date.isoformat(),
            "calendar_address": account.calendar_address,
            "currency": account.currency.value,
            "ai_key": account.ai_key,
            "ai_limit": account.ai_limit and asdict(account.ai_limit),
            "created_at": _iso(account.created_at),
            "last_sign_in_at": _iso(account.last_sign_in_at),
        }
        return self._master_keys.seal(
            ACCOUNT_PURPOSE, json.dumps(document).encode(), account.id
        )

    def _open(self, account_id: str, sealed: Sealed) -> Account:
        document = json.loads(
            self._master_keys.open(ACCOUNT_PURPOSE, sealed, account_id)
        )
        # Accounts sealed before these fields existed do not have them.
        language = Language(document.pop("language", Language.ENGLISH))
        body_model = BodyModel(document.pop("body_model", BodyModel.FEMALE))
        unit_system = UnitSystem(document.pop("unit_system", UnitSystem.METRIC))
        born = document.pop("birth_date", None)
        currency = Currency(document.pop("currency", Currency.EUR))
        limit = document.pop("ai_limit", None)
        created = document.pop("created_at", None)
        signed_in = document.pop("last_sign_in_at", None)
        return Account(
            id=account_id,
            language=language,
            body_model=body_model,
            unit_system=unit_system,
            birth_date=date.fromisoformat(born) if born else None,
            currency=currency,
            ai_limit=limit and Money(limit["amount"], Currency(limit["currency"])),
            created_at=datetime.fromisoformat(created) if created else None,
            last_sign_in_at=datetime.fromisoformat(signed_in) if signed_in else None,
            **document,
        )

    async def find_by_subject(self, subject_hash: bytes) -> Account | None:
        query = select(accounts).where(accounts.c.subject_hash == subject_hash)
        async with self._engine.connect() as conn:
            row = (await conn.execute(query)).one_or_none()
        return self._open(row.id, Sealed(row.key_version, row.sealed)) if row else None

    async def get(self, account_id: str) -> Account | None:
        query = select(accounts).where(accounts.c.id == account_id)
        async with self._engine.connect() as conn:
            row = (await conn.execute(query)).one_or_none()
        return self._open(row.id, Sealed(row.key_version, row.sealed)) if row else None

    async def all(self) -> list[Account]:
        async with self._engine.connect() as conn:
            rows = (await conn.execute(select(accounts))).all()
        return [self._open(row.id, Sealed(row.key_version, row.sealed)) for row in rows]

    async def save(self, account: Account, subject_hash: bytes) -> Account:
        sealed = self._seal(account)
        values = {"key_version": sealed.key_version, "sealed": sealed.blob}
        async with self._engine.begin() as conn:
            updated = await conn.execute(
                update(accounts).where(accounts.c.id == account.id).values(**values)
            )
            if updated.rowcount == 1:
                return account
            inserted = await conn.execute(
                insert(accounts)
                .values(id=account.id, subject_hash=subject_hash, **values)
                .on_conflict_do_nothing()
            )
        if inserted.rowcount == 1:
            return account
        winner = await self.find_by_subject(subject_hash)
        return winner or account

    async def update(self, account: Account) -> None:
        sealed = self._seal(account)
        statement = update(accounts).where(accounts.c.id == account.id)
        async with self._engine.begin() as conn:
            await conn.execute(
                statement.values(key_version=sealed.key_version, sealed=sealed.blob)
            )

    async def delete(self, account_id: str) -> None:
        async with self._engine.begin() as conn:  # sessions and consents cascade
            await conn.execute(delete(accounts).where(accounts.c.id == account_id))

    async def add_session(self, session: Session, expires_at: datetime) -> None:
        async with self._engine.begin() as conn:
            await conn.execute(
                insert(sessions).values(
                    token_hash=session.token_hash,
                    account_id=session.account_id,
                    signed_in_at=session.signed_in_at,
                    last_seen_at=session.last_seen_at,
                    expires_at=expires_at,
                )
            )

    async def get_session(self, token_hash: bytes) -> Session | None:
        query = select(sessions).where(sessions.c.token_hash == token_hash)
        async with self._engine.connect() as conn:
            row = (await conn.execute(query)).one_or_none()
        if row is None:
            return None
        return Session(
            token_hash=row.token_hash,
            account_id=row.account_id,
            signed_in_at=row.signed_in_at,
            last_seen_at=row.last_seen_at,
        )

    async def touch_session(self, token_hash: bytes, now: datetime) -> None:
        statement = update(sessions).where(sessions.c.token_hash == token_hash)
        async with self._engine.begin() as conn:
            await conn.execute(statement.values(last_seen_at=now))

    async def delete_session(self, token_hash: bytes) -> None:
        async with self._engine.begin() as conn:
            await conn.execute(
                delete(sessions).where(sessions.c.token_hash == token_hash)
            )

    async def delete_sessions(self, account_id: str) -> None:
        async with self._engine.begin() as conn:
            await conn.execute(
                delete(sessions).where(sessions.c.account_id == account_id)
            )

    async def add_consent(self, account_id: str, consent: Consent) -> None:
        async with self._engine.begin() as conn:
            await conn.execute(
                insert(consents).values(
                    account_id=account_id,
                    purpose=consent.purpose.value,
                    granted=consent.granted,
                    text_version=consent.text_version,
                    recorded_at=consent.recorded_at,
                )
            )

    async def consents(self, account_id: str) -> list[Consent]:
        query = select(consents).where(consents.c.account_id == account_id)
        async with self._engine.connect() as conn:
            rows = (await conn.execute(query.order_by(consents.c.id))).all()
        return [
            Consent(
                purpose=ConsentPurpose(row.purpose),
                granted=row.granted,
                text_version=row.text_version,
                recorded_at=row.recorded_at,
            )
            for row in rows
        ]

    async def add_export_ticket(
        self, ticket_hash: bytes, account_id: str, expires_at: datetime
    ) -> None:
        async with self._engine.begin() as conn:
            await conn.execute(
                insert(export_tickets).values(
                    ticket_hash=ticket_hash,
                    account_id=account_id,
                    expires_at=expires_at,
                )
            )

    async def take_export_ticket(
        self, ticket_hash: bytes, account_id: str, now: datetime
    ) -> bool:
        statement = delete(export_tickets).where(
            export_tickets.c.ticket_hash == ticket_hash,
            export_tickets.c.account_id == account_id,
            export_tickets.c.expires_at > now,
        )
        async with self._engine.begin() as conn:
            return (await conn.execute(statement)).rowcount == 1

    async def add_ai_tokens(self, account_id: str, month: date, tokens: Tokens) -> None:
        table = ai_usage
        statement = (
            insert(table)
            .values(
                account_id=account_id,
                month=month,
                input_tokens=tokens.input,
                output_tokens=tokens.output,
            )
            .on_conflict_do_update(
                index_elements=["account_id", "month"],
                set_={
                    "input_tokens": table.c.input_tokens + tokens.input,
                    "output_tokens": table.c.output_tokens + tokens.output,
                },
            )
        )
        async with self._engine.begin() as conn:
            await conn.execute(statement)

    async def ai_tokens(self, account_id: str, month: date) -> Tokens:
        query = select(ai_usage.c.input_tokens, ai_usage.c.output_tokens).where(
            ai_usage.c.account_id == account_id, ai_usage.c.month == month
        )
        async with self._engine.connect() as conn:
            row = (await conn.execute(query)).one_or_none()
        return Tokens(row.input_tokens, row.output_tokens) if row else Tokens()

    async def add_event(
        self, account_id: str | None, event: SecurityEvent, once: bytes | None
    ) -> None:
        document = {
            "kind": event.kind.value,
            "at": event.at.isoformat(),
            "ip": event.ip,
            "device": event.device,
        }
        sealed = self._master_keys.seal(
            EVENT_PURPOSE, json.dumps(document).encode(), event.id
        )
        statement = insert(security_events).values(
            id=event.id,
            account_id=account_id,
            month=month_of(event.at),
            once=once,
            key_version=sealed.key_version,
            sealed=sealed.blob,
        )
        async with self._engine.begin() as conn:
            await conn.execute(
                statement.on_conflict_do_nothing(index_elements=["once"])
            )

    async def all_events(
        self,
        limit: int | None,
        offset: int,
        *,
        owners: Collection[str] | None = None,
        first_month: date | None = None,
        last_month: date | None = None,
    ) -> tuple[list[tuple[str | None, SecurityEvent]], int]:
        table = security_events
        conditions = [
            table.c.account_id.in_(owners) if owners is not None else None,
            table.c.month >= first_month if first_month else None,
            table.c.month <= last_month if last_month else None,
        ]
        asked = [condition for condition in conditions if condition is not None]
        page = select(table).where(*asked).order_by(table.c.position.desc())
        async with self._engine.connect() as conn:
            rows = (await conn.execute(page.limit(limit).offset(offset))).all()
            count = select(func.count()).select_from(table).where(*asked)
            total = (await conn.execute(count)).scalar_one()
        return [
            (
                row.account_id,
                self._open_event(row.id, Sealed(row.key_version, row.sealed)),
            )
            for row in rows
        ], total

    def _open_event(self, event_id: str, sealed: Sealed) -> SecurityEvent:
        document = json.loads(self._master_keys.open(EVENT_PURPOSE, sealed, event_id))
        return SecurityEvent(
            id=event_id,
            kind=SecurityEventKind(document["kind"]),
            at=datetime.fromisoformat(document["at"]),
            ip=document["ip"],
            device=document["device"],
        )

    async def purge_expired(self, now: datetime) -> None:
        old = security_events.c.month <= expired_month(now)
        async with self._engine.begin() as conn:
            await conn.execute(delete(security_events).where(old))
            await conn.execute(delete(ai_usage).where(ai_usage.c.month < month_of(now)))
            await conn.execute(delete(sessions).where(sessions.c.expires_at <= now))
            await conn.execute(
                delete(export_tickets).where(export_tickets.c.expires_at <= now)
            )


class PostgresRateLimiter:
    """Fixed windows shared by every serverless instance."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def hit(self, key: bytes, limits: tuple[Limit, ...], now: datetime) -> int:
        wait = 0
        timestamp = int(now.timestamp())
        async with self._engine.begin() as conn:
            for limit in limits:
                seconds = int(limit.window.total_seconds())
                start = timestamp - timestamp % seconds
                statement = (
                    insert(rate_limits)
                    .values(
                        key=key,
                        window_seconds=seconds,
                        window_start=datetime.fromtimestamp(start, UTC),
                        hits=1,
                    )
                    .on_conflict_do_update(
                        index_elements=["key", "window_seconds", "window_start"],
                        set_={"hits": rate_limits.c.hits + 1},
                    )
                    .returning(rate_limits.c.hits)
                )
                hits = (await conn.execute(statement)).scalar_one()
                if hits > limit.count:
                    wait = max(wait, start + seconds - timestamp)
                elif hits == 1:
                    expired = rate_limits.c.window_start < now - timedelta(days=2)
                    await conn.execute(delete(rate_limits).where(expired))
        return wait
