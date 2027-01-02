"""Test doubles and a small HTTP client that behaves like the frontend."""

# system imports
import io
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

# third-party imports
from fastapi.testclient import TestClient
from httpx import Response
from PIL import Image

from app.adapters.inbound.dependencies import Overrides
from app.adapters.outbound.files.encrypted import FileStorage
from app.application.ai import AiAccess
from app.application.ports.calendar import CalendarAttempt
from app.application.ports.files import DocumentReader
from app.application.ports.identity import SignInAttempt
from app.application.ports.investigation import Investigator
from app.application.ports.trackers import TrackerAccess, TrackerAttempt
from app.config import Settings

# local imports
from app.domain.account import CONSENT_TEXT_VERSION, ExternalIdentity, Language, Picture
from app.domain.ai import KeyStatus, Tokens
from app.domain.calendar import CalendarEvent, CalendarEvents
from app.domain.errors import (
    DomainError,
    InvalidCredential,
    InvalidState,
    NotAllowed,
    NotFound,
    Unavailable,
)
from app.domain.food_supplement import FoodSupplementProduct, SupplementLabel
from app.domain.investigation import (
    Answered,
    AnswerWritten,
    Option,
    Progress,
    Step,
    StepDone,
    Summary,
    ThoughtWritten,
    Turn,
)
from app.domain.medication import Medication, MedicationSource
from app.domain.records import (
    Activity,
    AppointmentCategory,
    DailyHeartRate,
    DailySteps,
    DailySummary,
    DocumentText,
    DocumentType,
    Metric,
    Reading,
)
from app.domain.search import (
    AnswerPiece,
    Excerpt,
    TextWritten,
    Written,
    normalize,
)
from app.domain.tracker import TrackerData, Weighing
from app.main import create_app

ORIGIN = "http://localhost:5173"
AI_KEY = "made-up-openrouter-key"  # gitleaks:allow
T0 = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)


def made_up_access() -> AiAccess:
    """The key of a user, for adapters that ask an AI. Counts nothing."""

    async def count(tokens: Tokens) -> None:
        pass

    return AiAccess("made-up", count)


class FakeOpenRouter:
    """Accepts any key but those in ``refused``."""

    def __init__(self) -> None:
        self.spent = 0.0
        self.refused: set[str] = set()
        self.managers: set[str] = set()
        self.asked: list[str] = []
        self.down = False

    async def status(self, key: str) -> KeyStatus:
        self.asked.append(key)
        if self.down:
            raise Unavailable("openrouter_unavailable")
        if key in self.refused:
            raise NotAllowed("ai_key_refused")
        return KeyStatus(self.spent, key not in self.managers)


class FakeRates:
    """One euro is two dollars."""

    def __init__(self) -> None:
        self.down = False

    async def usd_per_eur(self) -> float:
        if self.down:
            raise Unavailable("exchange_rate_unavailable")
        return 2.0


class FakeClock:
    def __init__(self, start: datetime = T0) -> None:
        self.current = start

    def now(self) -> datetime:
        return self.current

    def tick(self, **delta: float) -> None:
        self.current += timedelta(**delta)


class FakeGoogle:
    """Accepts codes of the form ``name@example.com``."""

    def authorization_url(self, attempt: SignInAttempt) -> str:
        query = {"state": attempt.state, "nonce": attempt.nonce}
        return "https://accounts.google.com/fake?" + urlencode(query)

    async def exchange(self, code: str, attempt: SignInAttempt) -> ExternalIdentity:
        if "@" not in code:
            raise InvalidCredential("sign_in_failed")
        name = code.split("@")[0]
        return ExternalIdentity(f"google:{code}", name, code, f"https://pics/{name}")

    async def picture(self, url: str) -> Picture | None:
        return Picture(url.encode(), "image/png")


class FakeMedications:
    source = MedicationSource(
        id="fr-bdpm",
        country="FR",
        name="Test source",
        licence="Etalab 2.0",
        url="https://example.com",
        language="fr",
        capabilities=frozenset({"search"}),
    )
    item = Medication(
        id="fr-bdpm:60234100",
        name="DOLIPRANE 1000 mg, comprimé",
        form="comprimé",
        routes=["orale"],
        ingredients=["PARACÉTAMOL"],
        strengths=["1000 mg"],
        presentations=[],
        marketed=True,
        source="fr-bdpm",
        country="FR",
        language="fr",
    )

    async def search(self, query: str) -> list[Medication]:
        return [self.item] if query.casefold() in self.item.name.casefold() else []

    async def get(self, medication_id: str) -> Medication | None:
        return self.item if medication_id == self.item.id else None

    async def get_by_code(self, code_type: str, code: str) -> Medication | None:
        return None


class FakeFoodSupplements:
    """Set ``down`` to make the source fail."""

    source = replace(FakeMedications.source, id="fr-complalim")
    item = FoodSupplementProduct(
        id="fr-complalim:175300",
        name="Citrate de Magnésium",
        brand="Solgar",
        form="Comprimé",
        daily_dose="2 comprimés",
        ingredients=["Citrate de magnésium (400 mg)"],
        nutrients=["Magnésium"],
        marketed=True,
        source="fr-complalim",
        country="FR",
        language="fr",
    )

    def __init__(self) -> None:
        self.down = False

    async def search(self, query: str) -> list[FoodSupplementProduct]:
        if self.down:
            raise Unavailable("food_supplements_unavailable")
        return [self.item] if query.casefold() in self.item.name.casefold() else []

    async def get(self, supplement_id: str) -> FoodSupplementProduct | None:
        if self.down:
            raise Unavailable("food_supplements_unavailable")
        return self.item if supplement_id == self.item.id else None


class FakeLabelReader:
    def __init__(self) -> None:
        self.label = SupplementLabel(
            "Magnésium marin", "Marque", "2 gélules", ["Magnésium (300 mg)"]
        )
        self.asked: list[tuple[DocumentType, bytes]] = []

    async def read(self, mime_type: DocumentType, image: bytes) -> SupplementLabel:
        self.asked.append((mime_type, image))
        return self.label


class FakeTracker:
    """A watch with data every day. Set ``error`` to make the source fail."""

    id = "garmin"

    def __init__(self) -> None:
        self.error: DomainError | None = None
        self.asked: list[tuple[str, date, date]] = []
        self.steps = 8000
        self.activities: list[Activity] = []

    async def check_key(self, api_key: str) -> None:
        if self.error:
            raise self.error

    async def read(self, api_key: str, start: date, end: date) -> TrackerData:
        if self.error:
            raise self.error
        self.asked.append((api_key, start, end))
        days = [
            DailySummary(
                date=start + timedelta(days=index),
                source=self.id,
                steps=DailySteps(count=self.steps),
                heart_rate=DailyHeartRate(resting_bpm=55),
            )
            for index in range((end - start).days)  # nothing yet for the last day
        ]
        return TrackerData(days=days, activities=self.activities)


class FakeWithings:
    """An account with several people: the code names who gives access."""

    id = "withings"
    is_shared = True

    def __init__(self) -> None:
        self.error: DomainError | None = None
        self.readings: list[Reading] = []
        self.skipped = 0
        self.renewed: list[str] = []
        self.token = ""
        """The last refresh token given: the only one that works."""
        self.asked: list[tuple[str, date, datetime | None]] = []
        self.revoked: list[str] = []

    def reading(self, ref: str, moment: datetime, **values: float) -> None:
        self.readings.append(
            Reading(
                source=self.id,
                source_ref=ref,
                person_ref="",
                date_time=moment,
                day=moment.date(),
                values={Metric(name): value for name, value in values.items()},
            )
        )

    def authorization_url(self, attempt: TrackerAttempt) -> str:
        return f"https://{self.id}.example/fake?" + urlencode({"state": attempt.state})

    async def exchange(self, code: str, code_verifier: str) -> TrackerAccess:
        assert len(code_verifier) >= 43  # what PKCE asks for
        if code == "forged":
            raise InvalidState(f"{self.id}_connection_failed")
        self.token = "refresh-0"
        return TrackerAccess(f"user-{code}", "access", self.token)

    async def renew(self, refresh_token: str) -> TrackerAccess:
        self.renewed.append(refresh_token)
        self.token = f"refresh-{len(self.renewed)}"
        return TrackerAccess("ignored", "access", self.token)

    async def last_weighing(self, access_token: str, oldest: date) -> Weighing | None:
        return Weighing(T0, 70.5)

    async def read(
        self, access_token: str, oldest: date, updated_since: datetime | None
    ) -> TrackerData:
        if self.error:
            raise self.error
        self.asked.append((access_token, oldest, updated_since))
        return TrackerData(readings=list(self.readings), skipped=self.skipped)

    async def revoke(self, user_id: str, refresh_token: str) -> None:
        assert refresh_token == self.token
        self.revoked.append(user_id)


class FakeOura(FakeWithings):
    """A ring: one person per account, with days and activities."""

    id = "oura"
    is_shared = False

    def __init__(self) -> None:
        super().__init__()
        self.days: list[DailySummary] = []
        self.activities: list[Activity] = []

    async def last_weighing(self, access_token: str, oldest: date) -> Weighing | None:
        raise AssertionError("nobody to confirm")

    async def read(
        self, access_token: str, oldest: date, updated_since: datetime | None
    ) -> TrackerData:
        await super().read(access_token, oldest, updated_since)
        return TrackerData(days=list(self.days), activities=list(self.activities))


class FakeCalendar:
    """A calendar with the events of ``items``. Set ``error`` to make it fail."""

    id = "google_calendar"
    address = "marie.private@example.com"

    def __init__(self) -> None:
        self.error: DomainError | None = None
        self.items: list[CalendarEvent] = []
        self.asked: list[tuple[str, datetime, datetime]] = []
        self.revoked: list[str] = []

    def authorization_url(self, attempt: CalendarAttempt) -> str:
        return "https://accounts.google.com/fake?" + urlencode({"state": attempt.state})

    async def exchange(self, code: str, attempt: CalendarAttempt) -> str:
        if code == "forged":
            raise InvalidState("calendar_connection_failed")
        return f"refresh-{code}"

    async def events(
        self, refresh_token: str, start: datetime, end: datetime
    ) -> CalendarEvents:
        self.asked.append((refresh_token, start, end))
        if self.error:
            raise self.error
        return CalendarEvents(list(self.items), self.address)

    async def revoke(self, refresh_token: str) -> None:
        self.revoked.append(refresh_token)

    def event_url(self, event_id: str, address: str) -> str:
        return f"https://calendar.example/{event_id}/{address}"


class FakeReader:
    """Answers ``text``, and records what it is given."""

    def __init__(self) -> None:
        self.text = "Ménisque interne fissuré"
        self.asked: list[tuple[DocumentType, list[bytes]]] = []

    async def read(self, mime_type: DocumentType, files: list[bytes]) -> DocumentText:
        self.asked.append((mime_type, files))
        return DocumentText(self.text)


class FakePictures:
    """Images of documents, by twin and document."""

    def __init__(self) -> None:
        self.documents: dict[
            tuple[str, str], tuple[DocumentType, dict[int, bytes]]
        ] = {}
        self.asked: list[list[int]] = []
        self.fails = False

    async def pictures(
        self, twin_id: str, record_id: str, numbers: list[int]
    ) -> tuple[DocumentType, dict[int, bytes]]:
        self.asked.append(numbers)
        if self.fails:
            raise Unavailable("documents_unavailable")
        if (twin_id, record_id) not in self.documents:
            raise NotFound("not_found")
        kind, files = self.documents[twin_id, record_id]
        if kind is DocumentType.PDF:
            return kind, files
        return kind, {n: files[n] for n in numbers if n in files}


class FakeEmbedder:
    """One axis per subject: texts about the same one are alike."""

    SUBJECTS = (("genou", "knee", "ménisque"), ("sang", "blood", "cholestérol"))

    def __init__(self, model: str = "fake-embed") -> None:
        self.model = model
        self.asked: list[list[str]] = []
        self.error: Exception | None = None

    async def embed(
        self, texts: list[str], *, query: bool = False
    ) -> list[tuple[float, ...]]:
        self.asked.append(texts)
        if self.error:
            raise self.error
        vectors = []
        for text in texts:
            hits = [
                float(any(word in text.casefold() for word in words))
                for words in self.SUBJECTS
            ]
            vectors.append(normalize([*hits, 0.0 if any(hits) else 1.0]))
        return vectors


class FakeExpander:
    """Knows the words related to a few, and records what it is asked."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.related = {"animal": ["chien", "chat", "dog"]}

    async def expand(self, query: str) -> list[str]:
        self.asked.append(query)
        return self.related.get(query.casefold(), [])


class FakeWriter:
    """Cites the first document, and records what it is given."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, list[Excerpt], Language]] = []
        self.error: Exception | None = None

    async def answer(
        self, question: str, excerpts: list[Excerpt], language: Language
    ) -> AsyncIterator[AnswerPiece]:
        self.asked.append((question, excerpts, language))
        yield TextWritten("Ans")
        if self.error:
            raise self.error
        yield TextWritten("wer")
        yield Written([0, 9], False)


class FakeInvestigator:
    """Answers every turn. The first one gets two options."""

    model = "made-up/model"

    def __init__(self) -> None:
        self.created: list[tuple[str, str]] = []
        self.fails = False
        self.count = 0
        self.summarized: list[str] = []

    async def summarize(
        self, twin_id: str, investigation_id: str, turns: list[Turn], turn_id: str
    ) -> Summary:
        self.summarized.append(turn_id)
        return Summary("Knee: summary", "What was discussed.")

    async def create(
        self, twin_id: str, entry_id: str, question: str, language: Language
    ) -> str:
        self.created.append((question, language))
        self.count += 1
        return f"44444444-4444-4444-8444-{self.count:012}"

    async def delete(self, twin_id: str, investigation_id: str) -> None:
        raise AssertionError

    async def answer(
        self, twin_id: str, investigation_id: str, turns: list[Turn]
    ) -> AsyncIterator[Progress | Answered]:
        if self.fails:
            raise Unavailable("agent_unavailable")
        options = [
            Option(name, "Explanation", [], [], "", [], [])
            for name in ("Tendinopathy", "Meniscus")
        ]
        answered = []
        for turn in turns:
            if turn.answer is None:
                yield ThoughtWritten(turn.id, "Thinking")
                yield StepDone(turn.id, Step("read", tool="list_entries"))
                yield AnswerWritten(turn.id, "Answer")
                first = turn.parent_id is None
                turn = replace(
                    turn,
                    answer="Answer",
                    steps=[Step("thought", "Thinking")],
                    options=options if first else [],
                )
            answered.append(turn)
        yield Answered(answered)


class FakeCategorizer:
    """Knows a few words, and records what it is asked."""

    def __init__(self) -> None:
        self.asked: list[list[str]] = []

    async def categorize(self, titles: list[str]) -> list[AppointmentCategory | None]:
        self.asked.append(titles)
        words = {
            "kiné": AppointmentCategory.PHYSIOTHERAPIST,
            "dr": AppointmentCategory.DOCTOR,
            "vol": AppointmentCategory.TRAVEL,
        }
        return [words.get(title.casefold().split()[0]) for title in titles]


def make_app(
    clock: FakeClock | None = None,
    tracker: FakeTracker | None = None,
    calendar: FakeCalendar | None = None,
    categorizer: FakeCategorizer | None = None,
    files: FileStorage | None = None,
    reader: DocumentReader | None = None,
    embedder: FakeEmbedder | None = None,
    expander: FakeExpander | None = None,
    writer: FakeWriter | None = None,
    investigator: Investigator | None = None,
    withings: FakeWithings | None = None,
    oura: FakeOura | None = None,
    openrouter: FakeOpenRouter | None = None,
    rates: FakeRates | None = None,
    food_supplements: FakeFoodSupplements | None = None,
    label_reader: FakeLabelReader | None = None,
    **settings: Any,
) -> Any:
    overrides = Overrides(
        identity_provider=FakeGoogle(),
        medications=[FakeMedications()],
        food_supplements=[food_supplements or FakeFoodSupplements()],
        label_reader=label_reader or FakeLabelReader(),
        clock=clock or FakeClock(),
        trackers=[tracker or FakeTracker()],
        oauth_trackers=[source for source in (withings, oura) if source] or None,
        calendar=calendar or FakeCalendar(),
        categorizer=categorizer or FakeCategorizer(),
        files=files,
        reader=reader,
        embedder=embedder or FakeEmbedder(),
        expander=expander or FakeExpander(),
        writer=writer,
        investigator=investigator,
        ai_provider=openrouter or FakeOpenRouter(),
        rates=rates or FakeRates(),
    )
    return create_app(Settings(_env_file=None, **settings), overrides=overrides)


class Browser:
    """One browser: keeps cookies, sends the origin and the CSRF token."""

    def __init__(self, app: Any) -> None:
        self.http = TestClient(
            app,
            base_url=ORIGIN,
            headers={"Origin": ORIGIN},
            follow_redirects=False,
            raise_server_exceptions=False,
        )
        self.csrf = ""

    def call(self, method: str, path: str, **kwargs: Any) -> Response:
        headers = {"X-CSRF-Token": self.csrf, **kwargs.pop("headers", {})}
        return self.http.request(method, f"/api{path}", headers=headers, **kwargs)

    def sign_in(self, name: str = "Marie", *, consent: bool = True) -> "Browser":
        assert self.call("POST", "/auth/dev", json={"name": name}).status_code == 204
        self.csrf = self.call("GET", "/session").json()["csrf_token"]
        if consent:
            assert self.consent("health_storage").status_code == 204
        return self

    def consent(self, purpose: str, granted: bool = True) -> Response:
        body = {
            "purpose": purpose,
            "granted": granted,
            "version": CONSENT_TEXT_VERSION,
        }
        return self.call("POST", "/consents", json=body)

    def save_key(self, key: str = AI_KEY) -> Response:
        return self.call("PUT", "/ai/key", json={"api_key": key})

    def connect_calendar(self, code: str = "code") -> Response:
        started = self.call("POST", "/calendar/authorization").json()
        state = parse_qs(urlsplit(started["url"]).query)["state"][0]
        return self.call("PUT", "/calendar", json={"code": code, "state": state})

    def connect_withings(self, code: str = "marie") -> Response:
        return self.connect_oauth("withings", code)

    def connect_oauth(self, source: str, code: str = "marie") -> Response:
        path = f"/trackers/{source}/authorization"
        started = self.call("POST", path).json()
        state = parse_qs(urlsplit(started["url"]).query)["state"][0]
        return self.call("PUT", path, json={"code": code, "state": state})

    def add(self, **entry: Any) -> Response:
        """Add an entry. Its name and its date, if not given, are filled in."""
        kind = entry.get("kind")
        if kind in {"condition", "medication", "food_supplement"}:
            when = {"start_date": T0.date().isoformat()}
        elif kind == "activity":
            start = T0 - timedelta(hours=1)
            when = {"start_time": start.isoformat(), "end_time": T0.isoformat()}
        else:
            when = {"date_time": T0.isoformat()}
        return self.call("POST", "/entries", json={"name": "Entrée", **when, **entry})


def png(*chunks: tuple[bytes, bytes], size: int = 60) -> bytes:
    """A PNG as far as the checks go, of ``size`` bytes at least."""
    parts = [(b"IHDR", b"\0" * 13), *chunks, (b"IDAT", b"\1" * size), (b"IEND", b"")]
    return b"\x89PNG\r\n\x1a\n" + b"".join(
        len(data).to_bytes(4) + name + data + b"\0" * 4 for name, data in parts
    )


def picture(
    width: int = 8, height: int = 8, kind: str = "PNG", shade: int = 0
) -> bytes:
    """An image that can be opened."""
    output = io.BytesIO()
    Image.new("L", (width, height), shade).save(output, kind)
    return output.getvalue()


SYMPTOM = {
    "kind": "symptom",
    "name": "Douleur au genou",
    "zone": "left_knee",
    "severity": 4,
    "description": "Gêne après une marche",
}

TRACKER_KEY = "test-tracker-key-for-tests-xyz"  # gitleaks:allow
