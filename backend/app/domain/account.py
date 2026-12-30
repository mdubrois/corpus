"""Identity side of the app. Nothing in this module may carry health data."""

# system imports
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import StrEnum

# local imports
from app.domain.ai import Currency, Money

SESSION_IDLE_TTL = timedelta(hours=1)
SESSION_ABSOLUTE_TTL = timedelta(hours=12)
RECENT_SIGN_IN = timedelta(minutes=10)
OLDEST_BIRTH_DATE = date(1900, 1, 1)

CONSENT_TEXT_VERSION = "2026-12-30.1"
"""Version of the consent texts shown by the frontend. Change it whenever they change:
users are then asked again."""


class ConsentPurpose(StrEnum):
    HEALTH_STORAGE = "health_storage"
    AI_ANALYSIS = "ai_analysis"


class Language(StrEnum):
    """Display languages of the app. English until the user picks another."""

    ENGLISH = "en"
    FRENCH = "fr"


class BodyModel(StrEnum):
    """Figure shown on the body map. Female until the user picks another."""

    FEMALE = "female"
    MALE = "male"


class UnitSystem(StrEnum):
    """How measurements are shown and typed. They are always stored in metric units."""

    METRIC = "metric"
    IMPERIAL = "imperial"


@dataclass(frozen=True)
class Picture:
    """Image bytes with their checked type."""

    content: bytes
    media_type: str


@dataclass(frozen=True)
class ExternalIdentity:
    """Who the identity provider says the user is."""

    subject: str
    name: str
    email: str | None = None
    picture_url: str | None = None


@dataclass(frozen=True)
class Account:
    id: str
    name: str
    email: str | None
    twin_id: str
    """Pseudonymous id of the health data. Stored encrypted, resolved server-side."""
    is_dev: bool = False
    picture_url: str | None = None
    language: Language = Language.ENGLISH
    body_model: BodyModel = BodyModel.FEMALE
    unit_system: UnitSystem = UnitSystem.METRIC
    birth_date: date | None = None
    """A direct identifier: stays on the identity side."""
    calendar_address: str | None = None
    """Address of the connected calendar, usually an email: needed to link to its
    events, and kept here because it must never be next to health data."""
    currency: Currency = Currency.EUR
    ai_key: str | None = field(default=None, repr=False)
    """OpenRouter key of the user: every request to an AI is made with it."""
    ai_limit: Money | None = None
    """The most to spend on the AI in a month, in the currency it was typed in."""
    created_at: datetime | None = None
    last_sign_in_at: datetime | None = None
    """None for accounts not used since these dates are kept. Never readable in the
    database: compared with files or records, they could tell whose they are."""


@dataclass(frozen=True)
class Session:
    token_hash: bytes
    account_id: str
    signed_in_at: datetime
    last_seen_at: datetime

    def is_active(self, now: datetime) -> bool:
        """Whether neither the idle nor the absolute limit is reached."""
        return (
            now - self.last_seen_at < SESSION_IDLE_TTL
            and now - self.signed_in_at < SESSION_ABSOLUTE_TTL
        )

    def is_recent(self, now: datetime) -> bool:
        """Whether the sign-in is fresh enough for an export or an erasure."""
        return now - self.signed_in_at < RECENT_SIGN_IN


@dataclass(frozen=True)
class Consent:
    purpose: ConsentPurpose
    granted: bool
    text_version: str
    recorded_at: datetime

    @property
    def is_valid(self) -> bool:
        """Granted, and for the text currently shown."""
        return self.granted and self.text_version == CONSENT_TEXT_VERSION
