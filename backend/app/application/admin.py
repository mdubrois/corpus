"""Erasure of accounts, by their owner or an admin, and what an admin sees of them."""

# system imports
from dataclasses import dataclass
from datetime import UTC, datetime

# local imports
from app.application.accounts import AccountService, SignedIn
from app.application.calendar import CalendarService
from app.application.documents import DocumentService
from app.application.ports.identity import IdentityRepository
from app.application.storage import StorageService
from app.application.trackers import TrackerService
from app.domain.account import Account
from app.domain.errors import InvalidState, NotFound
from app.domain.storage import StorageUsage

_NEVER = datetime.min.replace(tzinfo=UTC)


class ErasureService:
    """Everything that goes away with an account."""

    def __init__(
        self,
        *,
        accounts: AccountService,
        documents: DocumentService,
        calendars: CalendarService,
        trackers: TrackerService,
    ) -> None:
        self._accounts = accounts
        self._documents = documents
        self._calendars = calendars
        self._trackers = trackers

    async def erase(self, caller: SignedIn, account: Account) -> None:
        """Erase the health data, then the identity. ``caller`` is who asks for it, and
        needs a recent sign-in."""
        self._accounts.require_recent_sign_in(caller.session)
        await self._documents.delete_all(account.twin_id)
        await self._calendars.disconnect(account)  # also revokes the access
        await self._trackers.revoke_all(account.twin_id)
        await self._accounts.delete_account(account)


@dataclass(frozen=True)
class UserOverview:
    """An account as an admin sees it: totals, never what the health data says."""

    account: Account
    created_at: datetime | None
    is_admin: bool
    storage: StorageUsage


class AdminService:
    def __init__(
        self,
        *,
        accounts: AccountService,
        identities: IdentityRepository,
        storage: StorageService,
        erasure: ErasureService,
    ) -> None:
        self._accounts = accounts
        self._identities = identities
        self._storage = storage
        self._erasure = erasure

    async def users(self, limit: int, offset: int) -> tuple[list[UserOverview], int]:
        """A page of the accounts, last signed in first, and how many there are."""
        accounts = sorted(
            await self._identities.all(),
            key=lambda account: (account.last_sign_in_at or _NEVER, account.id),
            reverse=True,
        )
        page = accounts[offset : offset + limit]
        # One by one: measuring the documents of a user decrypts their records.
        return [await self._overview(account) for account in page], len(accounts)

    async def delete_user(self, caller: SignedIn, account_id: str) -> None:
        """Erase the account of someone else, with all their data."""
        if account_id == caller.account.id:
            raise InvalidState("own_account")
        account = await self._identities.get(account_id)
        if account is None:
            raise NotFound("not_found")
        await self._erasure.erase(caller, account)

    async def _overview(self, account: Account) -> UserOverview:
        created_at = account.created_at
        if created_at is None:
            # An older account: its first consent, asked right after the first sign-in.
            consents = await self._identities.consents(account.id)
            created_at = consents[0].recorded_at if consents else None
        return UserOverview(
            account=account,
            created_at=created_at,
            is_admin=self._accounts.is_admin(account),
            storage=await self._storage.usage(account.twin_id),
        )
