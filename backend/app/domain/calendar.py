"""Connection to the user's calendar, and the events read from it."""

# system imports
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta

IMPORT_PAST = timedelta(days=365)
IMPORT_FUTURE = timedelta(days=183)
_URL = re.compile(r"\b(?:[a-z][a-z0-9+.-]*://|www\.)\S+", re.IGNORECASE)
_EMAIL = re.compile(r"\S+@\S+")
_SEPARATORS = " -–—:;,|/&+"  # noqa: RUF001 (dashes people type in titles)


@dataclass(frozen=True, kw_only=True)
class CalendarConnection:
    """What is needed to read the calendar, and what is already known about it."""

    refresh_token: str = field(repr=False)
    last_synced_at: datetime | None = None
    ignored: list[str] = field(default_factory=list)
    """Keyed hashes of the titles found irrelevant, so they are categorized once."""


@dataclass(frozen=True, kw_only=True)
class CalendarEvent:
    """One event, or one occurrence of a recurring event."""

    id: str
    title: str
    date_time: datetime
    all_day: bool = False
    """The day is then the UTC one of ``date_time``, set at noon."""
    location: str = ""


@dataclass(frozen=True)
class CalendarEvents:
    items: list[CalendarEvent]
    address: str | None
    """Address of the calendar, needed to link to an event. It is an email address:
    it belongs to the identity side, never next to health data."""


def import_window(now: datetime) -> tuple[datetime, datetime]:
    """The last year and the next six months, in whole days."""
    today = datetime.combine(now.date(), time.min, UTC)
    return today - IMPORT_PAST, today + IMPORT_FUTURE


def without_identity(title: str, name: str) -> str:
    """Title without email addresses nor the words of the user's own name."""
    clean = _EMAIL.sub(" ", title)
    words = [re.escape(word) for word in re.findall(r"\w{2,}", name)]
    if words:
        clean = re.sub(rf"\b(?:{'|'.join(words)})\b", " ", clean, flags=re.IGNORECASE)
    return " ".join(clean.split()).strip(_SEPARATORS)


def clean_location(location: str, name: str) -> str:
    """Place without email addresses, links nor the user's full name. Links are those of
    video calls, which can hold a password. A single word of the name stays: it is more
    often part of the address, as in "rue Saint-Marc"."""
    clean = _EMAIL.sub(" ", _URL.sub(" ", location))
    words = [re.escape(word) for word in re.findall(r"\w+", name)]
    if len(words) > 1:
        orders = (r"\W+".join(order) for order in (words, [words[-1], *words[:-1]]))
        clean = re.sub(rf"\b(?:{'|'.join(orders)})\b", " ", clean, flags=re.IGNORECASE)
    return " ".join(clean.split()).strip(_SEPARATORS)
