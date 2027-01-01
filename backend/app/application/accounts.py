"""Sign-in, sessions, consents and erasure."""

# system imports
from dataclasses import dataclass, replace
from datetime import date

# local imports
from app.application.ports.health import HealthRepository
from app.application.ports.identity import (
    IdentityProvider,
    IdentityRepository,
    SignInAttempt,
)
from app.application.ports.system import Clock, Secrets
from app.domain.account import (
    CONSENT_TEXT_VERSION,
    OLDEST_BIRTH_DATE,
    SESSION_ABSOLUTE_TTL,
    Account,
    BodyModel,
    Consent,
    ConsentPurpose,
    ExternalIdentity,
    Language,
    Picture,
    Session,
    UnitSystem,
)
from app.domain.ai import Currency
from app.domain.errors import (
    InvalidCredential,
    InvalidInput,
    InvalidState,
    NotAllowed,
    NotFound,
)


@dataclass(frozen=True)
class SignedIn:
    """The caller of an authenticated request."""

    account: Account
    session: Session


@dataclass(frozen=True)
class OpenedSession:
    """A session that just started, and whose it is."""

    token: str
    account_id: str


class AccountService:
    def __init__(
        self,
        *,
        identities: IdentityRepository,
        health: HealthRepository,
        provider: IdentityProvider | None,
        clock: Clock,
        secrets: Secrets,
        allowed_emails: frozenset[str],
        admin_emails: frozenset[str],
        dev_login_enabled: bool,
    ) -> None:
        self._identities = identities
        self._health = health
        self._provider = provider
        self._clock = clock
        self._secrets = secrets
        self._allowed_emails = allowed_emails
        self._admin_emails = admin_emails
        self._dev_login_enabled = dev_login_enabled

    @property
    def google_enabled(self) -> bool:
        return self._provider is not None

    @property
    def dev_login_enabled(self) -> bool:
        return self._dev_login_enabled

    def begin_sign_in(self, next_path: str) -> tuple[str, SignInAttempt]:
        """Return the provider URL and the secrets to check when it comes back."""
        if self._provider is None:
            raise NotAllowed("google_disabled")
        attempt = SignInAttempt(
            state=self._secrets.new_token(),
            nonce=self._secrets.new_token(),
            code_verifier=self._secrets.new_token() + self._secrets.new_token(),
            next_path=next_path,
        )
        return self._provider.authorization_url(attempt), attempt

    async def finish_sign_in(self, code: str, attempt: SignInAttempt) -> OpenedSession:
        """Verify the provider's answer and open a session."""
        if self._provider is None:
            raise NotAllowed("google_disabled")
        identity = await self._provider.exchange(code, attempt)
        if not self._email_allowed(identity.email):
            raise NotAllowed("account_not_allowed")
        return await self._open_session(identity, is_dev=False)

    async def sign_in_for_development(self, name: str) -> OpenedSession:
        """Local-only sign-in without Google."""
        if not self._dev_login_enabled:
            raise NotAllowed("dev_login_disabled")
        clean = " ".join(name.split())
        if not clean:
            raise InvalidInput("empty_name")
        identity = ExternalIdentity(subject=f"dev:{clean.casefold()}", name=clean)
        return await self._open_session(identity, is_dev=True)

    async def _open_session(
        self, identity: ExternalIdentity, *, is_dev: bool
    ) -> OpenedSession:
        now = self._clock.now()
        await self._identities.purge_expired(now)
        subject_hash = self._secrets.digest("subject", identity.subject)
        known = await self._identities.find_by_subject(subject_hash)
        account = (
            replace(
                known,
                name=identity.name,
                email=identity.email,
                picture_url=identity.picture_url,
                last_sign_in_at=now,
            )
            if known
            else Account(
                id=self._secrets.new_id(),
                name=identity.name,
                email=identity.email,
                twin_id=self._secrets.new_id(),
                is_dev=is_dev,
                picture_url=identity.picture_url,
                created_at=now,
                last_sign_in_at=now,
            )
        )
        account = await self._identities.save(account, subject_hash)
        token = self._secrets.new_token()
        session = Session(
            token_hash=self._secrets.digest("session", token),
            account_id=account.id,
            signed_in_at=now,
            last_seen_at=now,
        )
        await self._identities.add_session(session, now + SESSION_ABSOLUTE_TTL)
        return OpenedSession(token=token, account_id=account.id)

    async def authenticate(self, token: str) -> SignedIn:
        """Resolve a session token. Raises ``InvalidCredential`` if it is not valid.

        The allowlist is checked on every request, so removing an address also ends
        the sessions it already has.
        """
        token_hash = self._secrets.digest("session", token)
        session = await self._identities.get_session(token_hash)
        now = self._clock.now()
        if session is None or not session.is_active(now):
            raise InvalidCredential("authentication_required")
        account = await self._identities.get(session.account_id)
        if account is None or not self._permits(account):
            raise InvalidCredential("authentication_required")
        if (now - session.last_seen_at).total_seconds() > 60:
            await self._identities.touch_session(token_hash, now)
        return SignedIn(account=account, session=session)

    async def sign_out(self, token: str) -> None:
        await self._identities.delete_session(self._secrets.digest("session", token))

    async def sign_out_everywhere(self, account: Account) -> None:
        """End every session of the account, the one of the caller included."""
        await self._identities.delete_sessions(account.id)

    def csrf_token(self, session: Session) -> str:
        """Synchronizer token bound to one session."""
        return self._secrets.digest("csrf", session.token_hash.hex()).hex()

    async def picture(self, account: Account) -> Picture:
        """Profile picture of the account. Raises ``NotFound`` if there is none."""
        picture = (
            await self._provider.picture(account.picture_url)
            if self._provider and account.picture_url
            else None
        )
        if picture is None:
            raise NotFound("not_found")
        return picture

    async def set_preferences(
        self,
        account: Account,
        *,
        language: Language | None = None,
        body_model: BodyModel | None = None,
        unit_system: UnitSystem | None = None,
        currency: Currency | None = None,
        birth_date: date | None = None,
        clear_birth_date: bool = False,
    ) -> None:
        """Save the fields given; the others keep their saved value."""
        if birth_date is not None:
            if birth_date > self._clock.now().date():
                raise InvalidInput("future_date")
            if birth_date < OLDEST_BIRTH_DATE:
                raise InvalidInput("invalid_birth_date")
        await self._identities.update(
            replace(
                account,
                language=language or account.language,
                body_model=body_model or account.body_model,
                unit_system=unit_system or account.unit_system,
                currency=currency or account.currency,
                birth_date=None
                if clear_birth_date
                else birth_date or account.birth_date,
            )
        )

    async def consents(self, account: Account) -> dict[ConsentPurpose, bool]:
        """Current state of each consent."""
        state = dict.fromkeys(ConsentPurpose, False)
        for consent in await self._identities.consents(account.id):
            state[consent.purpose] = consent.is_valid
        return state

    async def record_consent(
        self, account: Account, purpose: ConsentPurpose, granted: bool, version: str
    ) -> None:
        """Store what was decided, when, and for which text."""
        if version != CONSENT_TEXT_VERSION:
            raise InvalidState("consent_text_outdated")
        if granted and purpose is ConsentPurpose.HEALTH_STORAGE:
            await self._health.create_twin(account.twin_id)
        await self._identities.add_consent(
            account.id,
            Consent(
                purpose=purpose,
                granted=granted,
                text_version=version,
                recorded_at=self._clock.now(),
            ),
        )

    def require_recent_sign_in(self, session: Session) -> None:
        if not session.is_recent(self._clock.now()):
            raise NotAllowed("recent_sign_in_required")

    def is_admin(self, account: Account) -> bool:
        """Whether the account manages the site. A development one never does: its name
        proves nothing."""
        return (
            not account.is_dev
            and account.email is not None
            and account.email.casefold() in self._admin_emails
        )

    async def delete_account(self, account: Account) -> None:
        """Erase health data first: if the second step fails, the account is still
        there to try again."""
        await self._health.delete_twin(account.twin_id)
        await self._identities.delete(account.id)

    def _email_allowed(self, email: str | None) -> bool:
        """Deny by default: an empty allowlist lets nobody in."""
        return email is not None and email.casefold() in self._allowed_emails

    def _permits(self, account: Account) -> bool:
        if account.is_dev:
            return self._dev_login_enabled
        return self._email_allowed(account.email)
