"""Security events of an account. Nothing in this module may carry health data."""

# system imports
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

# local imports
from app.domain.ai import month_of


class SecurityEventKind(StrEnum):
    """What is kept, and shown to the owner of the account."""

    SIGN_IN = "sign_in"
    SIGN_OUT = "sign_out"
    SIGN_OUT_EVERYWHERE = "sign_out_everywhere"
    CONSENT_GRANTED = "consent_granted"
    CONSENT_WITHDRAWN = "consent_withdrawn"
    DOCUMENTS_OPENED = "documents_opened"
    EXPORT_REQUESTED = "export_requested"
    EXPORT_DOWNLOADED = "export_downloaded"
    TRACKER_CONNECTED = "tracker_connected"
    TRACKER_DISCONNECTED = "tracker_disconnected"
    TRACKER_DATA_DELETED = "tracker_data_deleted"
    CALENDAR_CONNECTED = "calendar_connected"
    CALENDAR_DISCONNECTED = "calendar_disconnected"
    AI_KEY_SAVED = "ai_key_saved"
    AI_KEY_DELETED = "ai_key_deleted"
    EVENTS_EXPORTED = "events_exported"
    PERMISSION_DENIED = "permission_denied"
    RATE_LIMITED = "rate_limited"
    ADMIN_USERS_LISTED = "admin_users_listed"
    ADMIN_EVENTS_OPENED = "admin_events_opened"
    ADMIN_EVENTS_EXPORTED = "admin_events_exported"
    ACCOUNT_DELETED_BY_ADMIN = "account_deleted_by_admin"
    """On the side of the admin who did it."""
    ACCOUNT_DELETED = "account_deleted"
    """Outlives the account: kept without owner, address nor device."""


@dataclass(frozen=True)
class SecurityEvent:
    id: str
    kind: SecurityEventKind
    at: datetime
    ip: str | None = None
    device: str | None = None
    """Browser and system, such as ``Firefox, Windows``."""


@dataclass(frozen=True)
class EventFilter:
    """Which events to list. Empty: all of them."""

    name: str = ""
    """Part of the name or of the email address of the owner."""
    kind: SecurityEventKind | None = None
    start: datetime | None = None
    end: datetime | None = None
    """Both included."""

    @property
    def on_content(self) -> bool:
        """Whether events must be read to know which ones match."""
        return bool(self.kind or self.start or self.end)

    def keeps(self, event: SecurityEvent) -> bool:
        """Whether the kind and the time match. The name is not in the event."""
        return (
            (self.kind is None or event.kind is self.kind)
            and (self.start is None or event.at >= self.start)
            and (self.end is None or event.at <= self.end)
        )


class EventColumn(StrEnum):
    """What events can be sorted by."""

    EVENT = "event"
    USER = "user"
    DEVICE = "device"
    DATE = "date"


@dataclass(frozen=True)
class EventOrder:
    """Latest first, unless asked otherwise."""

    column: EventColumn = EventColumn.DATE
    descending: bool = True
    kinds: tuple[SecurityEventKind, ...] = ()
    """Kinds in the order of their names, which depends on the language shown."""

    @property
    def is_stored(self) -> bool:
        """Whether events are already stored in this order."""
        return self.column is EventColumn.DATE and self.descending


def expired_month(now: datetime) -> date:
    """Events of this month and of those before it are deleted: none is kept for more
    than 12 months."""
    month = month_of(now)
    return month.replace(year=month.year - 1)


# The first match wins: most browsers also name those they descend from.
_BROWSERS = (
    ("Edg", "Edge"),
    ("OPR/", "Opera"),
    ("SamsungBrowser", "Samsung Internet"),
    ("Firefox", "Firefox"),
    ("FxiOS", "Firefox"),
    ("Chrome", "Chrome"),
    ("CriOS", "Chrome"),
    ("Safari", "Safari"),
)
_SYSTEMS = (
    ("iPhone", "iPhone"),
    ("iPad", "iPad"),
    ("Android", "Android"),
    ("Windows", "Windows"),
    ("CrOS", "ChromeOS"),
    ("Mac OS X", "macOS"),
    ("Linux", "Linux"),
)


def describe_device(user_agent: str) -> str | None:
    """Names of the browser and the system only: enough to recognise a device, less
    than what the browser says. None if neither is known."""
    found = [
        next((name for mark, name in names if mark in user_agent), None)
        for names in (_BROWSERS, _SYSTEMS)
    ]
    return ", ".join(filter(None, found)) or None
