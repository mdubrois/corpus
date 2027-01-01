"""Ports for the identity store and the identity provider."""

# system imports
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol

# local imports
from app.domain.account import Account, Consent, ExternalIdentity, Picture, Session
from app.domain.ai import Tokens
from app.domain.security import SecurityEvent


@dataclass(frozen=True)
class SignInAttempt:
    """Secrets of one authorization-code flow, kept in a short-lived cookie."""

    state: str
    nonce: str
    code_verifier: str
    next_path: str


class IdentityProvider(Protocol):
    def authorization_url(self, attempt: SignInAttempt) -> str:
        """Where to send the browser to sign in."""
        ...

    async def exchange(self, code: str, attempt: SignInAttempt) -> ExternalIdentity:
        """Swap the code for a verified identity. Raises ``InvalidCredential``."""
        ...

    async def picture(self, url: str) -> Picture | None:
        """Download a profile picture. None if it is missing or not acceptable."""
        ...


class IdentityRepository(Protocol):
    """Accounts, sessions and consents. Holds no health data."""

    async def find_by_subject(self, subject_hash: bytes) -> Account | None: ...

    async def get(self, account_id: str) -> Account | None: ...

    async def all(self) -> list[Account]:
        """Every account, for those who manage the site. In no order."""
        ...

    async def save(self, account: Account, subject_hash: bytes) -> Account:
        """Insert or update. If another request just created the same subject, its
        account is returned, so a user never gets two twins."""
        ...

    async def update(self, account: Account) -> None:
        """Change an existing account. Does nothing if it is gone."""
        ...

    async def delete(self, account_id: str) -> None:
        """Delete the account with its sessions, consents, tickets, counts of tokens
        and security events."""
        ...

    async def add_session(self, session: Session, expires_at: datetime) -> None: ...

    async def get_session(self, token_hash: bytes) -> Session | None: ...

    async def touch_session(self, token_hash: bytes, now: datetime) -> None: ...

    async def delete_session(self, token_hash: bytes) -> None: ...

    async def delete_sessions(self, account_id: str) -> None:
        """End every session of an account."""
        ...

    async def add_consent(self, account_id: str, consent: Consent) -> None: ...

    async def consents(self, account_id: str) -> list[Consent]:
        """Full history, oldest first."""
        ...

    async def add_export_ticket(
        self, ticket_hash: bytes, account_id: str, expires_at: datetime
    ) -> None: ...

    async def take_export_ticket(
        self, ticket_hash: bytes, account_id: str, now: datetime
    ) -> bool:
        """Consume a ticket. True only once, for its owner, before it expires."""
        ...

    async def add_ai_tokens(self, account_id: str, month: date, tokens: Tokens) -> None:
        """Add to those of the month. Several requests may do so at once."""
        ...

    async def ai_tokens(self, account_id: str, month: date) -> Tokens: ...

    async def add_event(
        self, account_id: str | None, event: SecurityEvent, once: bytes | None
    ) -> None:
        """Without an account, the event is about one that is gone. Does nothing if
        there is already an event with the same ``once``."""
        ...

    async def all_events(
        self,
        limit: int | None,
        offset: int,
        *,
        owners: Collection[str] | None = None,
        first_month: date | None = None,
        last_month: date | None = None,
    ) -> tuple[list[tuple[str | None, SecurityEvent]], int]:
        """Those of every account, or of some, each with its owner, for those who manage
        the site. No owner: an account that is gone. No limit: all of them."""
        ...

    async def purge_expired(self, now: datetime) -> None:
        """Forget old sessions, tickets and security events, and the tokens of past
        months."""
        ...
