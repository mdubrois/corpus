"""Wiring: builds adapters from settings and hands use cases to routers via Depends."""

# system imports
import hmac
from collections.abc import Callable, Coroutine
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import timedelta
from functools import cache
from pathlib import Path
from typing import Annotated, Any, Literal

# third-party imports
from fastapi import Depends, Header, Request

# local imports
from app.adapters.inbound.security import Cookies, log_security
from app.adapters.outbound.agent.answer import ClaudeAnswerWriter
from app.adapters.outbound.agent.appointments import (
    ClaudeAppointmentCategorizer,
    SampleAppointmentCategorizer,
)
from app.adapters.outbound.agent.claude import ClaudeHealthAgent
from app.adapters.outbound.agent.documents import ClaudeDocumentReader
from app.adapters.outbound.agent.openrouter import (
    OpenRouterAccount,
    OpenRouterEmbedder,
)
from app.adapters.outbound.agent.sample import SampleHealthAgent
from app.adapters.outbound.agent.search import ClaudeQueryExpander
from app.adapters.outbound.calendars.google import GoogleCalendar
from app.adapters.outbound.encryption import MasterKeys
from app.adapters.outbound.exchange import EcbRates
from app.adapters.outbound.files.encrypted import (
    EncryptedDocumentFiles,
    FileStorage,
)
from app.adapters.outbound.files.local import FolderFileStorage, InMemoryFileStorage
from app.adapters.outbound.health_repository import (
    EncryptedDocumentIndex,
    EncryptedHealthRepository,
    RecordStore,
)
from app.adapters.outbound.identity.google import GoogleIdentityProvider
from app.adapters.outbound.medications.france import FrenchMedicationProvider
from app.adapters.outbound.memory.stores import (
    InMemoryIdentityRepository,
    InMemoryRateLimiter,
    InMemoryRecordStore,
)
from app.adapters.outbound.postgres.connection import create_engine
from app.adapters.outbound.postgres.stores import (
    PostgresIdentityRepository,
    PostgresRateLimiter,
    PostgresRecordStore,
)
from app.adapters.outbound.system import SystemClock, SystemSecrets
from app.adapters.outbound.trackers.garmin import GarminTracker
from app.adapters.outbound.trackers.oura import OuraTracker
from app.adapters.outbound.trackers.withings import WithingsTracker
from app.application.accounts import AccountService, SignedIn
from app.application.admin import AdminService, ErasureService
from app.application.ai import AiAccess, AiService
from app.application.calendar import CalendarService
from app.application.documents import DocumentService
from app.application.export import ExportService
from app.application.investigations import InvestigationService
from app.application.ports.ai import AiProvider, ExchangeRates
from app.application.ports.calendar import AppointmentCategorizer, CalendarSource
from app.application.ports.files import DocumentPictures, DocumentReader
from app.application.ports.health import HealthAgent, MedicationProvider
from app.application.ports.identity import IdentityProvider, IdentityRepository
from app.application.ports.investigation import Investigator
from app.application.ports.search import AnswerWriter, Embedder, QueryExpander
from app.application.ports.system import Clock, Limit, RateLimiter, Secrets
from app.application.ports.trackers import OAuthTrackerSource, TrackerSource
from app.application.storage import StorageService
from app.application.trackers import TrackerService
from app.application.twin import TwinService
from app.config import Settings
from app.domain.account import Account, ConsentPurpose
from app.domain.errors import InvalidCredential, NotAllowed, RateLimited

CALLBACK_PATH = "/api/auth/google/callback"
CALENDAR_PAGE = "/google-calendar"
"""Page of the frontend: only it can send the session and the CSRF token."""
WITHINGS_PAGE = "/withings"
"""Same."""
OURA_PAGE = "/oura"
"""Same."""
AgentMode = Literal["claude", "sample", "disabled"]

_access: ContextVar[AiAccess | None] = ContextVar("ai_access", default=None)
"""That of the user whose request is running, set by ``allow_ai``. Each request has its
own context, which its response and its tasks share: a key never goes to another one."""


def current_access() -> AiAccess:
    """The AI of the user whose request is running. See ``CurrentAccess``."""
    if access := _access.get():
        return access
    raise NotAllowed("ai_key_missing")


@dataclass
class Overrides:
    """Test doubles that replace adapters."""

    identity_provider: IdentityProvider | None = None
    medications: list[MedicationProvider] | None = None
    agent: HealthAgent | None = None
    trackers: list[TrackerSource] | None = None
    oauth_trackers: list[OAuthTrackerSource] | None = None
    calendar: CalendarSource | None = None
    categorizer: AppointmentCategorizer | None = None
    clock: Clock | None = None
    files: FileStorage | None = None
    reader: DocumentReader | None = None
    embedder: Embedder | None = None
    expander: QueryExpander | None = None
    writer: AnswerWriter | None = None
    investigator: Investigator | None = None
    ai_provider: AiProvider | None = None
    rates: ExchangeRates | None = None


@dataclass(frozen=True)
class Container:
    settings: Settings
    accounts: AccountService
    twins: TwinService
    trackers: TrackerService
    calendars: CalendarService
    documents: DocumentService
    investigations: InvestigationService
    exports: ExportService
    storage: StorageService
    erasure: ErasureService
    admin: AdminService
    cookies: Cookies
    limiter: RateLimiter
    clock: Clock
    secrets: Secrets
    ai: AiService

    def agent_mode(self, account: Account) -> AgentMode:
        """What answers this user."""
        if account.ai_key:
            return "claude"
        return "disabled" if self.settings.vercel else "sample"


def build_container(settings: Settings, overrides: Overrides) -> Container:
    clock = overrides.clock or SystemClock()
    secrets = SystemSecrets(
        session_secret=settings.session_secret.get_secret_value(),
        identity_index_key=settings.identity_index_key.get_secret_value(),
    )
    master_keys = MasterKeys.parse(settings.master_keys.get_secret_value())

    store: RecordStore
    identities: IdentityRepository
    limiter: RateLimiter
    if settings.database_url:
        engine = create_engine(settings.database_url.get_secret_value())
        store = PostgresRecordStore(engine)
        identities = PostgresIdentityRepository(engine, master_keys)
        limiter = PostgresRateLimiter(engine)
    else:
        store = InMemoryRecordStore()
        identities = InMemoryIdentityRepository()
        limiter = InMemoryRateLimiter()
    health = EncryptedHealthRepository(store, master_keys)

    claude = ClaudeHealthAgent(access=current_access, model=settings.ai_model)
    sorter = ClaudeAppointmentCategorizer(
        access=current_access, model=settings.ai_calendar_model
    )

    def has_ai() -> bool:
        """Without a key, local development gets made-up answers. Once deployed, the
        adapters of Claude then say that it is missing."""
        return settings.vercel or _access.get() is not None

    accounts = AccountService(
        identities=identities,
        health=health,
        provider=overrides.identity_provider or _build_google(settings),
        clock=clock,
        secrets=secrets,
        allowed_emails=settings.allowed_emails,
        admin_emails=settings.admin_emails,
        dev_login_enabled=settings.auth_dev_login,
    )
    twins = TwinService(
        health=health,
        medications=overrides.medications or [FrenchMedicationProvider()],
        agent=lambda: overrides.agent or (claude if has_ai() else SampleHealthAgent()),
        clock=clock,
        secrets=secrets,
    )
    files = overrides.files or _build_files(settings)
    documents = DocumentService(
        twins=twins,
        health=health,
        files=EncryptedDocumentFiles(files, store, master_keys) if files else None,
        reader=overrides.reader
        or ClaudeDocumentReader(
            access=current_access, model=settings.ai_document_model
        ),
        index=EncryptedDocumentIndex(store, master_keys),
        embedder=overrides.embedder
        or OpenRouterEmbedder(access=current_access, model=settings.embedding_model),
        expander=overrides.expander
        or ClaudeQueryExpander(access=current_access, model=settings.ai_search_model),
        writer=overrides.writer
        or ClaudeAnswerWriter(access=current_access, model=settings.ai_answer_model),
        clock=clock,
        secrets=secrets,
    )
    trackers = TrackerService(
        sources=overrides.trackers or [GarminTracker()],
        oauth_sources=overrides.oauth_trackers
        or [*_build_withings(settings), *_build_oura(settings)],
        trackers=health,
        health=health,
        clock=clock,
        secrets=secrets,
    )
    calendars = CalendarService(
        source=overrides.calendar or _build_calendar(settings),
        categorizer=lambda: (
            overrides.categorizer
            or (sorter if has_ai() else SampleAppointmentCategorizer())
        ),
        calendars=health,
        health=health,
        identities=identities,
        clock=clock,
        secrets=secrets,
    )
    storage = StorageService(health=health, documents=documents)
    erasure = ErasureService(
        accounts=accounts, documents=documents, calendars=calendars, trackers=trackers
    )
    return Container(
        settings=settings,
        accounts=accounts,
        twins=twins,
        documents=documents,
        trackers=trackers,
        calendars=calendars,
        investigations=InvestigationService(
            health=health,
            investigator=_build_investigator(
                settings, store, master_keys, documents, overrides
            ),
            clock=clock,
        ),
        exports=ExportService(
            accounts=accounts,
            identities=identities,
            health=health,
            documents=documents,
            clock=clock,
            secrets=secrets,
        ),
        storage=storage,
        erasure=erasure,
        admin=AdminService(
            accounts=accounts, identities=identities, storage=storage, erasure=erasure
        ),
        cookies=Cookies(settings),
        limiter=limiter,
        clock=clock,
        secrets=secrets,
        ai=AiService(
            identities=identities,
            provider=overrides.ai_provider or OpenRouterAccount(),
            rates=overrides.rates or EcbRates(clock),
            clock=clock,
        ),
    )


def _build_google(settings: Settings) -> IdentityProvider | None:
    if not settings.google_client_id or not settings.google_client_secret:
        return None
    return GoogleIdentityProvider(
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret.get_secret_value(),
        redirect_uri=f"{settings.app_url}{CALLBACK_PATH}",
    )


def _build_calendar(settings: Settings) -> CalendarSource | None:
    if not settings.google_client_id or not settings.google_client_secret:
        return None
    return GoogleCalendar(
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret.get_secret_value(),
        redirect_uri=f"{settings.app_url}{CALENDAR_PAGE}",
    )


def _build_withings(settings: Settings) -> list[OAuthTrackerSource]:
    if not settings.withings_client_id or not settings.withings_client_secret:
        return []
    return [
        WithingsTracker(
            client_id=settings.withings_client_id,
            client_secret=settings.withings_client_secret.get_secret_value(),
            redirect_uri=f"{settings.app_url}{WITHINGS_PAGE}",
        )
    ]


def _build_oura(settings: Settings) -> list[OAuthTrackerSource]:
    if not settings.oura_client_id or not settings.oura_client_secret:
        return []
    return [
        OuraTracker(
            client_id=settings.oura_client_id,
            client_secret=settings.oura_client_secret.get_secret_value(),
            redirect_uri=f"{settings.app_url}{OURA_PAGE}",
        )
    ]


def _build_files(settings: Settings) -> FileStorage | None:
    """Vercel Blob if a token is set; otherwise nothing once deployed, and locally a
    folder, or memory when the records are in memory too."""
    if settings.blob_read_write_token:
        # Not at module load, for fast serverless cold starts.
        from app.adapters.outbound.files.vercel_blob import VercelBlobStorage

        return VercelBlobStorage(settings.blob_read_write_token.get_secret_value())
    if settings.vercel:
        return None
    if settings.database_url:
        return FolderFileStorage(Path(settings.documents_folder))
    return InMemoryFileStorage()


def _build_investigator(
    settings: Settings,
    store: RecordStore,
    master_keys: MasterKeys,
    pictures: DocumentPictures,
    overrides: Overrides,
) -> Callable[[], Investigator] | None:
    """Needs the database: the agent reads the journal from there. There is no sample:
    a made-up discussion would teach nothing."""
    if given := overrides.investigator:
        return lambda: given
    url = settings.database_url
    if not url:
        return None

    @cache
    def build() -> Investigator:
        # Not at module load, for fast serverless cold starts.
        from app.adapters.outbound.agent.investigation import DottyInvestigator

        return DottyInvestigator(
            access=current_access,
            model=settings.ai_model,
            database_url=url.get_secret_value(),
            store=store,
            master_keys=master_keys,
            pictures=pictures,
        )

    return build


def get_container(request: Request) -> Container:
    container: Container = request.app.state.container
    return container


ContainerDep = Annotated[Container, Depends(get_container)]


def actor(container: Container, account_id: str) -> str:
    """Account reference for the security log: stable, but not the id itself."""
    return container.secrets.digest("log", account_id).hex()[:16]


async def current_caller(request: Request, container: ContainerDep) -> SignedIn:
    """Deny by default: every router that is not public depends on this."""
    token = request.cookies.get(container.cookies.session_name)
    if not token:
        raise InvalidCredential("authentication_required")
    return await container.accounts.authenticate(token)


CallerDep = Annotated[SignedIn, Depends(current_caller)]


async def check_csrf(
    request: Request,
    container: ContainerDep,
    caller: CallerDep,
    x_csrf_token: Annotated[str, Header(max_length=128)] = "",
) -> None:
    """Synchronizer token, on top of SameSite cookies and the origin check."""
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    expected = container.accounts.csrf_token(caller.session)
    if not hmac.compare_digest(x_csrf_token.encode(), expected.encode()):
        log_security(
            request,
            "permission_denied",
            actor=actor(container, caller.account.id),
            reason="csrf",
        )
        raise NotAllowed("bad_csrf_token")


async def require_admin(
    request: Request, container: ContainerDep, caller: CallerDep
) -> None:
    """For every route of the admin. Checked on each request, like the allowlist."""
    if not container.accounts.is_admin(caller.account):
        log_security(
            request,
            "permission_denied",
            actor=actor(container, caller.account.id),
            reason="admin",
        )
        raise NotAllowed("admin_required")


async def consented_twin(container: ContainerDep, caller: CallerDep) -> str:
    """Twin id of the caller, once they agreed to have health data stored."""
    consents = await container.accounts.consents(caller.account)
    if not consents[ConsentPurpose.HEALTH_STORAGE]:
        raise NotAllowed("consent_required")
    return caller.account.twin_id


TwinDep = Annotated[str, Depends(consented_twin)]


async def require_ai_consent(container: ContainerDep, caller: CallerDep) -> None:
    """For routes that need it, but do not ask the AI themselves."""
    consents = await container.accounts.consents(caller.account)
    if not consents[ConsentPurpose.AI_ANALYSIS]:
        raise NotAllowed("ai_consent_required")


async def allow_ai(container: ContainerDep, caller: CallerDep) -> None:
    """For routes that ask an AI: checks the consent and the limit of the month, then
    lets the adapters use the key of the caller until the request ends."""
    await require_ai_consent(container, caller)
    _access.set(await container.ai.open(caller.account))


# ---------------------------------------------------------------- rate limits

_MINUTE, _HOUR, _DAY = timedelta(minutes=1), timedelta(hours=1), timedelta(days=1)

# Growing windows: the more attempts, the longer the wait.
SIGN_IN_LIMITS = (Limit(10, _MINUTE), Limit(40, _HOUR), Limit(100, _DAY))
WRITE_LIMITS = (Limit(60, _MINUTE), Limit(1000, _DAY))
PICTURE_LIMITS = (Limit(60, _MINUTE), Limit(2000, _DAY))
PART_LIMITS = (Limit(300, _MINUTE), Limit(5000, _DAY))
"""Parts of documents, sent or read: 4 MB each."""
SEARCH_LIMITS = (Limit(30, _MINUTE), Limit(500, _DAY))
DOCUMENT_SEARCH_LIMITS = (Limit(60, _MINUTE), Limit(1000, _DAY))
ANSWER_LIMITS = (Limit(60, _HOUR), Limit(200, _DAY))
"""Searches with the AI: several requests to it each."""
SYNC_LIMITS = (Limit(30, _HOUR), Limit(200, _DAY))
ANALYSIS_LIMITS = (Limit(5, _HOUR), Limit(15, _DAY))
INVESTIGATION_LIMITS = (Limit(30, _HOUR), Limit(100, _DAY))
"""Runs of the agent: several requests to the AI each."""
READ_LIMITS = (Limit(60, _HOUR), Limit(200, _DAY))
"""Documents read by the AI."""
ADMIN_LIMITS = (Limit(30, _MINUTE), Limit(500, _DAY))
"""Lists of users: each one measures the data of many."""
SENSITIVE_LIMITS = (Limit(5, _HOUR), Limit(20, _DAY))

Dependency = Callable[..., Coroutine[Any, Any, None]]


async def _hit(
    request: Request, container: Container, key: str, limits: tuple[Limit, ...]
) -> None:
    digest = container.secrets.digest("rate-limit", key)
    wait = await container.limiter.hit(digest, limits, container.clock.now())
    if wait:
        log_security(request, "rate_limited", actor=digest.hex()[:16])
        raise RateLimited(wait)


def limit_by_ip(name: str, limits: tuple[Limit, ...]) -> Dependency:
    async def dependency(request: Request, container: ContainerDep) -> None:
        await _hit(
            request, container, f"{name}:{_client_ip(request, container)}", limits
        )

    return dependency


def limit_by_account(name: str, limits: tuple[Limit, ...]) -> Dependency:
    async def dependency(
        request: Request, container: ContainerDep, caller: CallerDep
    ) -> None:
        await _hit(request, container, f"{name}:{caller.account.id}", limits)

    return dependency


async def check_limit(
    request: Request,
    container: Container,
    caller: SignedIn,
    name: str,
    limits: tuple[Limit, ...],
) -> None:
    """Like ``limit_by_account``, for what only the body of a request tells."""
    await _hit(request, container, f"{name}:{caller.account.id}", limits)


def _client_ip(request: Request, container: Container) -> str:
    """Trust the proxy header only where the proxy (Vercel) overwrites it."""
    if container.settings.vercel:
        return request.headers.get("x-real-ip", "unknown")
    return request.client.host if request.client else "unknown"
