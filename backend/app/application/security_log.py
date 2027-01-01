"""The security events of each account, kept to understand an intrusion."""

# system imports
from collections.abc import Callable
from typing import Any

# local imports
from app.application.ports.identity import IdentityRepository
from app.application.ports.system import Clock, Secrets
from app.domain.account import Account, Session
from app.domain.ai import month_of
from app.domain.records import fold
from app.domain.security import (
    EventColumn,
    EventFilter,
    EventOrder,
    SecurityEvent,
    SecurityEventKind,
    describe_device,
)

type OwnedEvent = tuple[Account | None, SecurityEvent]
"""No account: it was deleted."""


class SecurityLog:
    def __init__(
        self, *, identities: IdentityRepository, clock: Clock, secrets: Secrets
    ) -> None:
        self._identities = identities
        self._clock = clock
        self._secrets = secrets

    async def record(
        self,
        account_id: str,
        kind: SecurityEventKind,
        *,
        ip: str,
        user_agent: str,
        once_in: Session | None = None,
    ) -> None:
        """Keep one event. With ``once_in``, only the first of its kind in this session:
        for what repeats at each request."""
        event = SecurityEvent(
            id=self._secrets.new_id(),
            kind=kind,
            at=self._clock.now(),
            ip=ip,
            device=describe_device(user_agent),
        )
        once = None
        if once_in:
            session = once_in.token_hash.hex()
            once = self._secrets.digest("security-event", f"{session}:{kind}")
        await self._identities.add_event(account_id, event, once)

    async def record_erasure(self) -> None:
        """Keep that an account was deleted, and nothing about whose it was."""
        event = SecurityEvent(
            id=self._secrets.new_id(),
            kind=SecurityEventKind.ACCOUNT_DELETED,
            at=self._clock.now(),
        )
        await self._identities.add_event(None, event, None)

    async def own_events(
        self, account: Account, order: EventOrder, limit: int, offset: int
    ) -> tuple[list[SecurityEvent], int]:
        """A page of the events of an account, and how many there are."""
        page, total = await self._page(
            {account.id: account}, [account.id], EventFilter(), order, limit, offset
        )
        return [event for _, event in page], total

    async def all_events(
        self, search: EventFilter, order: EventOrder, limit: int, offset: int
    ) -> tuple[list[OwnedEvent], int]:
        """A page of the events of everyone that match, for an admin, and how many
        there are."""
        accounts = {account.id: account for account in await self._identities.all()}
        words = fold(search.name).split()
        owners = [
            account.id
            for account in accounts.values()
            if all(word in _label(account) for word in words)
        ]
        return await self._page(
            accounts, owners if words else None, search, order, limit, offset
        )

    async def _page(
        self,
        accounts: dict[str, Account],
        owners: list[str] | None,
        search: EventFilter,
        order: EventOrder,
        limit: int,
        offset: int,
    ) -> tuple[list[OwnedEvent], int]:
        # Events are encrypted: to choose or sort them, read all those of the months
        # asked. Otherwise, the database gives the page.
        in_memory = search.on_content or not order.is_stored
        read, total = await self._identities.all_events(
            None if in_memory else limit,
            0 if in_memory else offset,
            owners=owners,
            first_month=month_of(search.start) if search.start else None,
            last_month=month_of(search.end) if search.end else None,
        )
        found = [
            (accounts.get(owner or ""), event)
            for owner, event in read
            if search.keeps(event)
        ]
        if not in_memory:
            return found, total
        # The sort is stable: the latest still come first among equals.
        found.sort(key=_sort_key(order), reverse=order.descending)
        return found[offset : offset + limit], len(found)


def _label(account: Account | None) -> str:
    return fold(f"{account.name} {account.email or ''}") if account else ""


def _sort_key(order: EventOrder) -> Callable[[OwnedEvent], Any]:
    ranks = {kind: rank for rank, kind in enumerate(order.kinds)}
    keys: dict[EventColumn, Callable[[OwnedEvent], Any]] = {
        EventColumn.EVENT: lambda found: (
            ranks.get(found[1].kind, len(ranks)),
            found[1].kind,
        ),
        EventColumn.USER: lambda found: _label(found[0]),
        EventColumn.DEVICE: lambda found: (
            fold(found[1].device or ""),
            found[1].ip or "",
        ),
        EventColumn.DATE: lambda found: found[1].at,
    }
    return keys[order.column]
