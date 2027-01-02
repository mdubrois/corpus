"""HTTP request and response schemas. The OpenAPI schema generated from these is the
contract."""

# system imports
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

# third-party imports
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    RootModel,
    Secret,
    StringConstraints,
    model_validator,
)

# local imports
from app.domain.account import BodyModel, ConsentPurpose, Language, UnitSystem
from app.domain.ai import MAX_AI_LIMIT, Currency
from app.domain.investigation import MAX_QUESTION, MAX_TURNS
from app.domain.records import (
    MAX_DOCUMENT_BYTES,
    MAX_DOCUMENT_TEXT,
    MAX_INGREDIENTS,
    MAX_LINKS,
    MAX_NAME,
    MAX_NOTE,
    MAX_SEQUENCE,
    MAX_SEVERITY,
    MAX_TEXT,
    MAX_UNIT,
    PIN_RANGE,
    AppointmentCategory,
    BedtimeAdvice,
    BiologicalSex,
    BodyZone,
    DocumentType,
    Metric,
    Mood,
    ResilienceLevel,
    Sport,
    StressLevel,
)
from app.domain.security import EventColumn, EventFilter, EventOrder, SecurityEventKind


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Response(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ErrorBody(BaseModel):
    code: str


class ErrorResponse(BaseModel):
    error: ErrorBody


# ---------------------------------------------------------------- account


class AuthConfigResponse(Response):
    google_enabled: bool
    dev_login_enabled: bool


class DevSignInRequest(Request):
    name: str = Field(min_length=1, max_length=40)


class ConsentsResponse(Response):
    health_storage: bool
    ai_analysis: bool


class SessionResponse(Response):
    name: str
    email: str | None
    has_picture: bool = Field(description="Whether /session/picture has an image.")
    language: Language
    body_model: BodyModel
    unit_system: UnitSystem
    currency: Currency
    birth_date: date | None
    csrf_token: str = Field(description="Send as X-CSRF-Token on every change.")
    recent_sign_in: bool = Field(description="Needed to export or delete the data.")
    consent_version: str
    consents: ConsentsResponse
    agent: Literal["claude", "sample", "disabled"] = Field(
        description="claude once the user has saved an API key. Without one: made-up "
        "answers in local development, else nothing."
    )
    documents_enabled: bool = Field(description="Whether files can be stored.")
    investigations_enabled: bool = Field(
        description="Whether discussions with the agent are available."
    )
    is_admin: bool = Field(description="Whether the /admin routes are open to them.")


class PreferencesRequest(Request):
    """What to change. A field left out keeps its saved value; one is needed.
    A null birth date erases it."""

    language: Language | None = None
    body_model: BodyModel | None = None
    unit_system: UnitSystem | None = None
    currency: Currency | None = None
    birth_date: date | None = None

    @model_validator(mode="after")
    def _something_to_save(self) -> "PreferencesRequest":
        if (
            self.language is None
            and self.body_model is None
            and self.unit_system is None
            and self.currency is None
            and "birth_date" not in self.model_fields_set
        ):
            raise ValueError("nothing_to_save")
        return self


class ConsentRequest(Request):
    purpose: ConsentPurpose
    granted: bool
    version: str = Field(max_length=20, description="Version of the text shown.")


# ---------------------------------------------------------------- ai

AiKey = Annotated[
    str,
    StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9_-]{20,200}$"),
]


class AiKeyRequest(Request):
    api_key: Secret[AiKey] = Field(description="OpenRouter API key. Never returned.")


class AiLimitRequest(Request):
    """A null amount removes the limit."""

    amount: float | None = Field(ge=0.01, le=MAX_AI_LIMIT, allow_inf_nan=False)


class MoneyResponse(Response):
    amount: float
    currency: Currency


class AiSettingsResponse(Response):
    key_ending: str | None = Field(description="Last characters. Null without a key.")
    limit: MoneyResponse | None = Field(
        description="Most to spend in a month, in the currency it was typed in."
    )


class AiUsageResponse(Response):
    """Since the start of the month, in UTC."""

    month: date
    currency: Currency
    spent: float = Field(description="By everything that used the key.")
    limit: float | None = Field(description="In the same currency.")
    input_tokens: int = Field(description="Counted by this app only.")
    output_tokens: int


class StorageResponse(Response):
    """Space taken by the data of the caller, in bytes."""

    total: int
    documents: int = Field(description="Documents and imaging.")
    documents_limit: int = Field(description="Most that the documents can take.")
    records: int = Field(description="Entries, imported data and connections.")
    search_index: int = Field(description="To search the text of documents.")
    investigations: int = Field(description="What the agent keeps of them.")


class SecurityEventResponse(Response):
    """Something that happened on the account of the caller."""

    id: UUID
    kind: SecurityEventKind
    at: datetime
    ip: str | None
    device: str | None = Field(description="Browser and system.")


class SecurityEventPageResponse(Response):
    items: list[SecurityEventResponse]
    total: int


class EventOrderRequest(Request):
    """How to sort events."""

    sort: EventColumn = EventColumn.DATE
    descending: bool = True
    kind_order: list[SecurityEventKind] = Field(
        default_factory=list,
        max_length=len(SecurityEventKind),
        description="Kinds in the order of their names in the language shown, to sort "
        "by event.",
    )

    def order(self) -> EventOrder:
        return EventOrder(self.sort, self.descending, tuple(self.kind_order))


class EventPageRequest(EventOrderRequest):
    limit: int = Field(default=20, ge=1, le=50)
    offset: int = Field(default=0, ge=0, le=100_000)


class EventFilterRequest(EventOrderRequest):
    """Filters of the events, for an admin. In a body because names and email addresses
    must not end up in logs."""

    name: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=MAX_NAME)
    ] = Field(
        default="",
        description="Words of the name or of the email address of the user. Case and "
        "accents are ignored.",
    )
    kind: SecurityEventKind | None = None
    start: AwareDatetime | None = Field(default=None, description="Included.")
    end: AwareDatetime | None = Field(default=None, description="Included.")

    def filter(self) -> EventFilter:
        return EventFilter(self.name, self.kind, self.start, self.end)


class EventSearchRequest(EventFilterRequest, EventPageRequest):
    """A page of them."""


class EventUserResponse(Response):
    """Whose event it is."""

    id: UUID
    name: str
    email: str | None


class UserEventResponse(SecurityEventResponse):
    """An event, for an admin."""

    user: EventUserResponse | None = Field(description="None once deleted.")


class UserEventPageResponse(Response):
    items: list[UserEventResponse]
    total: int


class UserResponse(Response):
    """An account, for an admin. Totals only: nothing of what the health data says."""

    id: UUID
    name: str
    email: str | None
    is_admin: bool
    is_self: bool = Field(description="The caller, who cannot be deleted here.")
    created_at: datetime | None = Field(
        description="First consent for older accounts. Null if there is none."
    )
    last_sign_in_at: datetime | None = Field(
        description="Null until the next sign-in of older accounts."
    )
    document_count: int
    documents: int = Field(description="Documents and imaging, in bytes.")
    storage: int = Field(description="All their data, documents included, in bytes.")


class UserPageResponse(Response):
    items: list[UserResponse]
    total: int


# ---------------------------------------------------------------- entries

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_NAME)
]
OptionalName = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=MAX_NAME)
]
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=MAX_TEXT)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=MAX_NOTE)]
Unit = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_UNIT)
]
Links = Annotated[list[UUID], Field(max_length=MAX_LINKS)]
Coordinate = Annotated[float, Field(ge=-PIN_RANGE, le=PIN_RANGE, allow_inf_nan=False)]
Direction = Annotated[float, Field(ge=-1, le=1, allow_inf_nan=False)]


class BodyPinRequest(Request):
    """A point on the 3D body. Model space in metres: y up, the figure faces +z."""

    position: tuple[Coordinate, Coordinate, Coordinate]
    normal: tuple[Direction, Direction, Direction]


class _EntryRequest(Request):
    name: Name
    description: Text = ""


class ConditionRequest(_EntryRequest):
    kind: Literal["condition"]
    start_date: date
    end_date: date | None = None
    zone: BodyZone | None = None
    pin: BodyPinRequest | None = Field(default=None, description="Needs a zone.")


class SymptomRequest(_EntryRequest):
    kind: Literal["symptom"]
    date_time: AwareDatetime
    zone: BodyZone
    severity: int = Field(ge=0, le=MAX_SEVERITY)
    pin: BodyPinRequest | None = None
    condition_ids: Links = []
    activity_ids: Links = []


class NoteRequest(_EntryRequest):
    kind: Literal["note"]
    date_time: AwareDatetime
    zone: BodyZone | None = None
    pin: BodyPinRequest | None = Field(default=None, description="Needs a zone.")
    condition_ids: Links = []
    activity_ids: Links = []
    medication_ids: Links = []
    food_supplement_ids: Links = []
    analysis_ids: Links = []
    appointment_ids: Links = []
    symptom_ids: Links = []
    document_ids: Links = []
    investigation_ids: Links = []
    turn_id: str | None = Field(default=None, pattern=r"^turn_[0-9]{1,3}$")
    description: Note = ""


class MeasurementRequest(_EntryRequest):
    kind: Literal["measurement"]
    date_time: AwareDatetime
    value: float = Field(allow_inf_nan=False)
    metric: Metric | None = None
    unit: Unit | None = Field(
        default=None, description="Required without a metric, which has its own unit."
    )


class MedicationRequest(Request):
    """Either a medication from a source, or a name typed by the user."""

    kind: Literal["medication"]
    medication_id: str | None = Field(
        default=None, max_length=60, pattern=r"^[a-z]+(-[a-z]+)*:[A-Za-z0-9-]+$"
    )
    name: Name | None = None
    description: Text = ""
    start_date: date
    end_date: date | None = None
    posology: str = Field(default="", max_length=200)
    condition_ids: Links = []


class FoodSupplementRequest(Request):
    """Either a product from a source, or what the user typed."""

    kind: Literal["food_supplement"]
    supplement_id: str | None = Field(
        default=None, max_length=60, pattern=r"^[a-z]+(-[a-z]+)*:[A-Za-z0-9-]+$"
    )
    name: Name | None = None
    brand: OptionalName = Field(default="", description="Only without a source.")
    ingredients: list[Name] = Field(
        default=[], max_length=MAX_INGREDIENTS, description="Only without a source."
    )
    nutrients: list[Name] | None = Field(
        default=None,
        max_length=MAX_INGREDIENTS,
        description="With a source, those of the reference when it is left out.",
    )
    description: Text = ""
    start_date: date
    end_date: date | None = None
    posology: OptionalName = ""


class ActivityRequest(_EntryRequest):
    kind: Literal["activity"]
    name: OptionalName = Field(
        default="", description="Only an imported one can have none."
    )
    sport: Sport
    start_time: AwareDatetime
    end_time: AwareDatetime
    distance_m: float | None = Field(
        default=None, ge=0, le=2_000_000, allow_inf_nan=False
    )
    calories_kcal: float | None = Field(
        default=None, ge=0, le=50_000, allow_inf_nan=False
    )


class AppointmentRequest(_EntryRequest):
    kind: Literal["appointment"]
    date_time: AwareDatetime
    condition_ids: Links = []
    category: AppointmentCategory | None = None


EntryRequest = Annotated[
    ConditionRequest
    | SymptomRequest
    | NoteRequest
    | MeasurementRequest
    | MedicationRequest
    | FoodSupplementRequest
    | ActivityRequest
    | AppointmentRequest,
    Field(discriminator="kind"),
]


class _Entry(Response):
    id: UUID
    name: str = Field(description="Empty in old entries: show a default title.")
    description: str
    created_at: datetime | None = Field(description="Unknown for old entries.")
    updated_at: datetime | None


class BodyPinResponse(Response):
    position: tuple[float, float, float]
    normal: tuple[float, float, float]


class ConditionResponse(_Entry):
    kind: Literal["condition"]
    start_date: date
    end_date: date | None
    zone: BodyZone | None = None
    pin: BodyPinResponse | None = None


class SymptomResponse(_Entry):
    kind: Literal["symptom"]
    date_time: datetime
    zone: BodyZone
    severity: int
    pin: BodyPinResponse | None = None
    condition_ids: list[UUID]
    activity_ids: list[UUID]


class NoteResponse(_Entry):
    kind: Literal["note"]
    date_time: datetime
    zone: BodyZone | None = None
    pin: BodyPinResponse | None = None
    condition_ids: list[UUID]
    activity_ids: list[UUID]
    medication_ids: list[UUID]
    food_supplement_ids: list[UUID]
    analysis_ids: list[UUID]
    appointment_ids: list[UUID]
    symptom_ids: list[UUID]
    document_ids: list[UUID]
    investigation_ids: list[UUID] = Field(description="Discussions it sums up.")
    turn_id: str | None = Field(
        default=None, description="Set if made from a discussion: its last turn."
    )


class NoteDraftResponse(Response):
    """A note proposed from a discussion. Not saved: add it as an entry once checked."""

    name: str
    description: str
    date_time: datetime
    condition_ids: list[UUID]
    symptom_ids: list[UUID]
    appointment_ids: list[UUID]
    document_ids: list[UUID]
    activity_ids: list[UUID]
    medication_ids: list[UUID]
    food_supplement_ids: list[UUID]
    investigation_ids: list[UUID]
    turn_id: str
    note_id: UUID | None = Field(
        description="Note that this branch already has: update it, do not add one."
    )


class MeasurementResponse(_Entry):
    kind: Literal["measurement"]
    date_time: datetime
    metric: Metric | None
    value: float
    unit: str


class MedicationEntryResponse(_Entry):
    kind: Literal["medication"]
    medication_id: str
    source: str
    country: str | None
    ingredients: list[str]
    start_date: date
    end_date: date | None
    posology: str
    condition_ids: list[UUID]


class FoodSupplementResponse(_Entry):
    kind: Literal["food_supplement"]
    supplement_id: str
    source: str
    country: str | None
    brand: str
    ingredients: list[str]
    nutrients: list[str]
    posology: str
    start_date: date
    end_date: date | None


TrackerSourceId = Literal["garmin", "oura", "withings"]
KeyTrackerId = Literal["garmin"]
"""Connected with a key that the user types."""
OAuthTrackerId = Literal["oura", "withings"]
"""Connected by signing in there."""


class ActivityResponse(_Entry):
    kind: Literal["activity"]
    sport: Sport
    start_time: datetime
    end_time: datetime
    distance_m: float | None
    calories_kcal: float | None
    source: TrackerSourceId | None = Field(
        description="Set if imported: only its name and description can be changed."
    )
    source_title: str = Field(description="Its title there; empty if none.")
    source_url: str | None = Field(description="Its page there, if imported.")
    duration_s: float | None = Field(description="Without the pauses.")
    average_speed_mps: float | None
    max_speed_mps: float | None
    elevation_gain_m: float | None
    average_heart_rate_bpm: int | None
    max_heart_rate_bpm: int | None
    heart_rate_zones_s: list[int] | None = Field(
        description="Seconds in each of the five zones, from the easiest."
    )
    vo2_max: float | None
    aerobic_effect: float | None
    anaerobic_effect: float | None
    training_load: float | None
    moderate_minutes: int | None
    vigorous_minutes: int | None
    body_battery_change: int | None
    average_hrv_ms: int | None
    mood: Mood | None


class AppointmentResponse(_Entry):
    kind: Literal["appointment"]
    date_time: datetime
    condition_ids: list[UUID]
    hidden: bool
    all_day: bool = Field(description="Show the UTC day of date_time, without a time.")
    category: AppointmentCategory | None
    source: Literal["google_calendar"] | None = Field(
        description="Set if imported: then change it with /appointments only."
    )
    location: str = Field(description="From the calendar; empty if unknown.")
    calendar_url: str | None = Field(description="Page of the event in the calendar.")


class DocumentResponse(_Entry):
    kind: Literal["document"]
    mime_type: DocumentType
    sizes: list[int] = Field(description="Bytes of each file; several for a sequence.")
    text_read: bool = Field(description="Whether its content can be searched.")
    text_partial: bool = Field(description="Some pages could not be read.")
    appointment_ids: list[UUID]
    condition_ids: list[UUID]


class FindingResponse(Response):
    title: str
    explanation: str
    uncertainty: str
    evidence: list[UUID]


class AnalysisResponse(_Entry):
    kind: Literal["analysis"]
    date_time: datetime
    findings: list[FindingResponse]
    questions: list[str]
    urgent: bool
    urgent_reason: str
    is_sample: bool
    condition_id: UUID | None
    symptom_ids: list[UUID]
    measurement_ids: list[UUID]
    appointment_ids: list[UUID]
    medication_ids: list[UUID]
    food_supplement_ids: list[UUID]
    note_ids: list[UUID]
    activity_ids: list[UUID]


class DailyStepsResponse(Response):
    count: int | None
    distance_m: float | None


class DailyFloorsResponse(Response):
    ascended: int | None
    descended: int | None


class DailyCaloriesResponse(Response):
    resting_kcal: int | None
    active_kcal: int | None


class DailyHeartRateResponse(Response):
    min_bpm: int | None
    max_bpm: int | None
    resting_bpm: int | None


class DailyIntensityMinutesResponse(Response):
    moderate: int | None
    vigorous: int | None


class DailyStressResponse(Response):
    average: int | None
    max: int | None
    high_s: int | None = Field(description="Time in high stress.")
    recovery_s: int | None = Field(description="Time in high recovery.")
    level: StressLevel | None


class DailyBodyBatteryResponse(Response):
    min: int | None
    max: int | None
    charged: int | None
    drained: int | None


class DailyRespirationResponse(Response):
    average: int | None
    min: int | None
    max: int | None


class DailySpo2Response(Response):
    average_pct: int | None
    min_pct: int | None
    breathing_disturbance_index: int | None


class DailySleepResponse(Response):
    start_time: datetime | None
    end_time: datetime | None
    duration_s: int | None
    deep_s: int | None
    light_s: int | None
    rem_s: int | None
    awake_s: int | None
    awake_count: int | None
    nap_s: int | None
    score: int | None
    efficiency_pct: int | None
    latency_s: int | None
    average_heart_rate_bpm: int | None
    average_hrv_ms: int | None
    restless_periods: int | None


class DailyWeightResponse(Response):
    weight_kg: float | None


class DailyBedtimeResponse(Response):
    advice: BedtimeAdvice | None
    earliest_s: int | None = Field(description="From midnight; negative if before.")
    latest_s: int | None


class DailyReadinessResponse(Response):
    score: int | None
    temperature_deviation_c: float | None
    temperature_trend_c: float | None


class DailyResilienceResponse(Response):
    level: ResilienceLevel | None


class DailyMovementResponse(Response):
    score: int | None
    sedentary_s: int | None


class DailyCardioResponse(Response):
    vo2_max: float | None
    vascular_age: int | None
    pulse_wave_velocity_mps: float | None


class DailyProfileResponse(Response):
    age: int | None
    height_cm: float | None
    weight_kg: float | None
    biological_sex: BiologicalSex | None


class DailyTagResponse(Response):
    name: str = Field(description="Empty for a tag of the source, which has a code.")
    code: str
    comment: str
    start_time: datetime | None
    end_time: datetime | None


class DailySummaryResponse(Response):
    """One day imported from a tracker. Read-only."""

    id: UUID
    created_at: datetime | None
    updated_at: datetime | None
    kind: Literal["daily_summary"]
    date: date
    source: TrackerSourceId
    steps: DailyStepsResponse | None
    floors: DailyFloorsResponse | None
    calories: DailyCaloriesResponse | None
    heart_rate: DailyHeartRateResponse | None
    intensity_minutes: DailyIntensityMinutesResponse | None
    stress: DailyStressResponse | None
    body_battery: DailyBodyBatteryResponse | None
    respiration: DailyRespirationResponse | None
    spo2: DailySpo2Response | None
    sleep: DailySleepResponse | None = Field(
        description="The night that ended on that day."
    )
    weight: DailyWeightResponse | None
    bedtime: DailyBedtimeResponse | None
    readiness: DailyReadinessResponse | None
    resilience: DailyResilienceResponse | None
    movement: DailyMovementResponse | None
    cardio: DailyCardioResponse | None
    profile: DailyProfileResponse | None = Field(
        description="What the user declared to the source."
    )
    tags: list[DailyTagResponse]
    rest_mode: bool


class ReadingResponse(Response):
    """What a device measured at once, imported from a tracker. Read-only."""

    id: UUID
    created_at: datetime | None
    updated_at: datetime | None
    kind: Literal["reading"]
    date_time: datetime
    source: TrackerSourceId
    values: dict[Metric, float]


EntryResponse = Annotated[
    ConditionResponse
    | SymptomResponse
    | NoteResponse
    | MeasurementResponse
    | MedicationEntryResponse
    | FoodSupplementResponse
    | ActivityResponse
    | AppointmentResponse
    | DocumentResponse
    | AnalysisResponse
    | DailySummaryResponse
    | ReadingResponse,
    Field(discriminator="kind"),
]
EntryKind = Literal[
    "condition",
    "symptom",
    "note",
    "measurement",
    "medication",
    "food_supplement",
    "activity",
    "appointment",
    "document",
    "analysis",
    "daily_summary",
    "reading",
]


class DocumentUpdateRequest(_EntryRequest):
    appointment_ids: Links = []
    condition_ids: Links = []


class DocumentRequest(DocumentUpdateRequest):
    """Announces a document; its content then comes in parts."""

    mime_type: DocumentType
    sizes: list[Annotated[int, Field(ge=1, le=MAX_DOCUMENT_BYTES)]] = Field(
        min_length=1,
        max_length=MAX_SEQUENCE,
        description="Bytes of each file; several for an image sequence.",
    )
    has_text: bool = Field(
        default=True,
        description="False for the images of a scan: they are not sent to be read.",
    )


class HiddenRequest(Request):
    hidden: bool


class AppointmentCorrectionRequest(Request):
    category: AppointmentCategory
    condition_ids: Links


class EntrySearchRequest(Request):
    """Filters of the timeline. In a body because a name is health data, and addresses
    end up in logs."""

    kind: EntryKind | None = None
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=10_000)
    include_hidden: bool = False
    name: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=MAX_NAME)
    ] = Field(
        default="",
        description="Words of the name, or written in a document. Case and accents "
        "are ignored.",
    )
    start: AwareDatetime | None = Field(
        default=None,
        description="Included, with the offset of the user's time zone. Entries that "
        "have a day only are compared with this day.",
    )
    end: AwareDatetime | None = Field(default=None, description="Like start.")
    condition_id: UUID | None = Field(
        default=None, description="Only the entries linked to this condition."
    )


class EntryPageResponse(Response):
    items: list[EntryResponse]
    total: int


# ---------------------------------------------------------------- metrics


class MetricPointResponse(Response):
    occurred_at: datetime
    value: float
    source: TrackerSourceId | None = Field(description="None if typed.")


class MetricSeriesResponse(Response):
    metric: Metric
    points: list[MetricPointResponse]
    average: float | None
    change: float | None


# ---------------------------------------------------------------- trackers

ApiKey = Annotated[
    str, StringConstraints(min_length=20, max_length=512, pattern=r"^[\x21-\x7e]+$")
]


class ConnectTrackerRequest(Request):
    api_key: Secret[ApiKey] = Field(description="Personal API key. Never returned.")


class WeighingResponse(Response):
    date_time: datetime
    weight_kg: float


class TrackerStatusResponse(Response):
    connected: bool
    key_ending: str | None = Field(description="Last three characters of the key.")
    last_synced_at: datetime | None
    needs_confirmation: bool = Field(
        description="The user must first say that the person who gave access is them."
    )
    last_weighing: WeighingResponse | None = Field(
        description="Helps to answer. Null once they have, or if there is none."
    )
    skipped: int = Field(
        description="Measurements of the last sync that may be of someone else."
    )


class TrackerAuthorizationResponse(Response):
    url: str = Field(description="Address of the source where the user gives access.")


class FinishTrackerRequest(Request):
    """What the source added to the address of the page. In the body, not in the URL."""

    code: Secret[Annotated[str, StringConstraints(min_length=1, max_length=2000)]]
    state: str = Field(max_length=200)


# ---------------------------------------------------------------- calendar


class CalendarAuthorizationResponse(Response):
    url: str = Field(description="Address of Google where the user gives access.")


class ConnectCalendarRequest(Request):
    """What Google added to the address of the page. In the body, not in the URL."""

    code: Secret[Annotated[str, StringConstraints(min_length=1, max_length=2000)]]
    state: str = Field(max_length=200)


class CalendarStatusResponse(Response):
    connected: bool
    last_synced_at: datetime | None


# ---------------------------------------------------------------- medications


class DocumentSearchRequest(Request):
    """In the body rather than the URL: what is searched is health data."""

    query: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ]
    ai: bool = Field(
        default=False,
        description="Also search by meaning. Needs the AI consent.",
    )
    document_ids: list[UUID] | None = Field(
        default=None, max_length=5000, description="Search these documents only."
    )


class DocumentMatchResponse(Response):
    document_id: UUID
    passage: str | None = Field(
        description="Part of the text of the document that was found."
    )
    positions: list[int] = Field(
        description="Where it was found, to send back to have an answer written."
    )


class DocumentSearchResponse(Response):
    items: list[DocumentMatchResponse] = Field(description="Best first.")


class DocumentSource(Request):
    document_id: UUID
    positions: list[Annotated[int, Field(ge=0, le=MAX_DOCUMENT_TEXT)]] = Field(
        max_length=2
    )


class DocumentAnswerRequest(Request):
    query: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ]
    sources: list[DocumentSource] = Field(
        min_length=1, max_length=20, description="What a search found, best first."
    )


class AnswerStartedEvent(Response):
    type: Literal["start"] = "start"
    documents: int = Field(
        description="Documents read to answer. 0: none has a text, nothing follows."
    )


class AnswerUrgentEvent(Response):
    type: Literal["urgent"] = "urgent"


class AnswerTextEvent(Response):
    type: Literal["text"] = "text"
    text: str = Field(description="The next piece of the answer.")


class AnswerDoneEvent(Response):
    type: Literal["done"] = "done"
    source_ids: list[UUID]
    urgent: bool


class AnswerErrorEvent(Response):
    type: Literal["error"] = "error"
    code: str = Field(description="The answer could not be finished.")


class SourceResponse(Response):
    name: str = Field(description="For read_metrics, the code of the metric.")
    id: UUID | None = Field(description="The entry that was read.")
    url: str | None = Field(description="The web page that was read.")


class StepResponse(Response):
    kind: Literal["thought", "read", "search"]
    text: str = Field(description="The thought.")
    tool: str = Field(description="What read the journal.")
    sources: list[SourceResponse]


class OptionResponse(Response):
    name: str
    explanation: str
    supporting: list[str]
    against: list[str]
    uncertainty: str
    evidence: list[UUID]
    questions: list[str]


class TurnResponse(Response):
    id: str
    parent_id: str | None
    question: str = Field(description="Empty for an option or a merge.")
    option: str | None = Field(description="Option of its parent that it looks into.")
    answer: str | None = Field(description="Null: not answered yet, or it failed.")
    steps: list[StepResponse]
    options: list[OptionResponse]
    urgent: bool
    urgent_reason: str
    merged_id: str | None = Field(
        description="First turn of the branch set aside that it takes into account."
    )


class InvestigationSummaryResponse(Response):
    id: UUID
    name: str = Field(description="Of the entry it started from.")
    about: Literal["symptom", "condition", "appointment"]
    question: str
    date_time: datetime
    updated_at: datetime
    turn_count: int
    urgent: bool


class InvestigationResponse(Response):
    id: UUID
    name: str
    about: Literal["symptom", "condition", "appointment"]
    date_time: datetime
    updated_at: datetime
    turns: list[TurnResponse] = Field(description="In the order they were asked.")


QuestionText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION)
]
TurnId = Annotated[str, StringConstraints(pattern=r"^turn_[0-9]{1,3}$")]


class InvestigationRequest(Request):
    entry_id: UUID = Field(description="A symptom, a condition or an appointment.")
    question: QuestionText


class QuestionRequest(Request):
    turn_id: TurnId = Field(description="The turn that the question follows.")
    question: QuestionText


class MergeRequest(Request):
    turn_id: TurnId = Field(description="Where the branch to set aside starts.")
    into: list[TurnId] = Field(
        min_length=1,
        max_length=MAX_TURNS,
        description="Last turn of each branch to tell about it.",
    )


class NoteDraftRequest(Request):
    turn_id: TurnId = Field(description="Last turn of the branch to sum up.")


class ExploreRequest(Request):
    turn_id: TurnId
    options: list[Annotated[int, Field(ge=0, le=50)]] = Field(
        min_length=1, max_length=10, description="Positions in the options of the turn."
    )


class ThoughtLine(Response):
    type: Literal["thought"] = "thought"
    turn_id: str
    text: str = Field(description="The next piece of a thought.")


class StepLine(Response):
    type: Literal["step"] = "step"
    turn_id: str
    step: StepResponse


class TurnTextLine(Response):
    type: Literal["text"] = "text"
    turn_id: str
    text: str = Field(description="The next piece of the answer.")


class InvestigationLine(Response):
    type: Literal["done"] = "done"
    investigation: InvestigationResponse = Field(description="As it was saved.")


class ProgressLine(
    RootModel[
        ThoughtLine | StepLine | TurnTextLine | InvestigationLine | AnswerErrorEvent
    ]
):
    """One line of what the agent is doing, sent as it happens."""


class AnswerLine(
    RootModel[
        AnswerStartedEvent
        | AnswerUrgentEvent
        | AnswerTextEvent
        | AnswerDoneEvent
        | AnswerErrorEvent
    ]
):
    """One line of an answer, sent as it is written."""


class MedicationSearchRequest(Request):
    """In the body rather than the URL, so searches never reach access logs."""

    query: str = Field(min_length=3, max_length=100)


class MedicationResponse(Response):
    id: str
    name: str
    form: str
    ingredients: list[str]
    marketed: bool
    language: str


class MedicationSourceResponse(Response):
    id: str
    country: str
    name: str
    licence: str
    url: str


class MedicationSearchResponse(Response):
    items: list[MedicationResponse]


class FoodSupplementSearchRequest(MedicationSearchRequest):
    pass


class FoodSupplementProductResponse(Response):
    id: str
    name: str
    brand: str
    form: str
    daily_dose: str
    ingredients: list[str]
    nutrients: list[str]
    marketed: bool
    language: str


class FoodSupplementSearchResponse(Response):
    items: list[FoodSupplementProductResponse]


class SupplementLabelResponse(Response):
    """What was read on the photo, for the user to check. Nothing is saved."""

    name: str
    brand: str
    posology: str
    ingredients: list[str]
    nutrients: list[str]


# ---------------------------------------------------------------- agent, export


class AnalysisRequest(Request):
    language: Language = Language.ENGLISH


class ExportResponse(Response):
    url: str = Field(description="Single-use download link, valid five minutes.")
