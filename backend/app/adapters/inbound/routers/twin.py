"""Health data of the signed-in user. The twin always comes from the session."""

# system imports
from dataclasses import fields
from typing import Annotated
from uuid import UUID

# third-party imports
from fastapi import APIRouter, Body, Depends, Query, status

# local imports
from app.adapters.inbound.dependencies import (
    ANALYSIS_LIMITS,
    SEARCH_LIMITS,
    WRITE_LIMITS,
    CallerDep,
    Container,
    ContainerDep,
    TwinDep,
    limit_by_account,
    require_ai_consent,
)
from app.adapters.inbound.schemas import (
    ActivityRequest,
    AnalysisRequest,
    AnalysisResponse,
    AppointmentCorrectionRequest,
    AppointmentRequest,
    AppointmentResponse,
    BodyPinRequest,
    ConditionRequest,
    EntryKind,
    EntryPageResponse,
    EntryRequest,
    EntryResponse,
    EntrySearchRequest,
    FoodSupplementRequest,
    HiddenRequest,
    MeasurementRequest,
    MedicationRequest,
    MedicationResponse,
    MedicationSearchRequest,
    MedicationSearchResponse,
    MedicationSourceResponse,
    MetricSeriesResponse,
    NoteRequest,
    SymptomRequest,
)
from app.application.accounts import SignedIn
from app.domain.errors import InvalidInput
from app.domain.records import (
    METRIC_UNITS,
    Activity,
    Appointment,
    BodyPin,
    Condition,
    Document,
    FoodSupplement,
    HealthRecord,
    Measurement,
    MedicationIntake,
    Note,
    Symptom,
    UserEntry,
)

router = APIRouter(tags=["twin"])
_write = Depends(limit_by_account("write", WRITE_LIMITS))


def unique_ids(links: list[UUID]) -> list[str]:
    return list(dict.fromkeys(str(link) for link in links))  # without duplicates


def _pin(pin: BodyPinRequest | None) -> BodyPin | None:
    return BodyPin(pin.position, pin.normal) if pin else None


async def _to_domain(body: EntryRequest, container: Container) -> UserEntry:
    match body:
        case ConditionRequest():
            return Condition(
                name=body.name,
                description=body.description,
                start_date=body.start_date,
                end_date=body.end_date,
                zone=body.zone,
                pin=_pin(body.pin),
            )
        case FoodSupplementRequest():
            return FoodSupplement(**body.model_dump())
        case ActivityRequest():
            return Activity(**body.model_dump())
        case SymptomRequest():
            return Symptom(
                name=body.name,
                description=body.description,
                date_time=body.date_time,
                zone=body.zone,
                severity=body.severity,
                pin=_pin(body.pin),
                condition_ids=unique_ids(body.condition_ids),
                activity_ids=unique_ids(body.activity_ids),
            )
        case NoteRequest():
            return Note(
                name=body.name,
                description=body.description,
                date_time=body.date_time,
                zone=body.zone,
                pin=_pin(body.pin),
                condition_ids=unique_ids(body.condition_ids),
                activity_ids=unique_ids(body.activity_ids),
                medication_ids=unique_ids(body.medication_ids),
                food_supplement_ids=unique_ids(body.food_supplement_ids),
                analysis_ids=unique_ids(body.analysis_ids),
                appointment_ids=unique_ids(body.appointment_ids),
                symptom_ids=unique_ids(body.symptom_ids),
                document_ids=unique_ids(body.document_ids),
                investigation_ids=unique_ids(body.investigation_ids),
                turn_id=body.turn_id,
            )
        case MeasurementRequest():
            unit = METRIC_UNITS[body.metric] if body.metric else body.unit
            if unit is None:
                raise InvalidInput("invalid_input")
            return Measurement(
                name=body.name,
                description=body.description,
                date_time=body.date_time,
                metric=body.metric,
                value=body.value,
                unit=unit,
            )
        case AppointmentRequest():
            return Appointment(
                name=body.name,
                description=body.description,
                date_time=body.date_time,
                condition_ids=unique_ids(body.condition_ids),
                category=body.category,
            )
        case MedicationRequest():
            return await _medication(body, container)


async def _medication(
    body: MedicationRequest, container: Container
) -> MedicationIntake:
    if body.medication_id:
        return await container.twins.resolve_medication(
            body.medication_id,
            start_date=body.start_date,
            end_date=body.end_date,
            posology=body.posology.strip(),
            description=body.description,
            condition_ids=unique_ids(body.condition_ids),
        )
    if not body.name:
        raise InvalidInput("invalid_input")
    return MedicationIntake(
        medication_id="manual",
        source="manual",
        name=body.name,
        description=body.description,
        start_date=body.start_date,
        end_date=body.end_date,
        posology=body.posology.strip(),
        condition_ids=unique_ids(body.condition_ids),
    )


def to_response(
    record: HealthRecord, caller: SignedIn, container: Container
) -> dict[str, object]:
    """Flatten a record; the response model then picks and validates the fields.
    Authors stay out: they hold the twin id."""
    values = {f.name: getattr(record.data, f.name) for f in fields(record.data)}
    if isinstance(record.data, Document):  # the text itself stays on the server
        values["text_read"] = container.documents.is_searchable(record.data)
    return {
        "id": record.id,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
        "calendar_url": container.calendars.event_url(caller.account, record.data),
        **values,
    }


@router.get(
    "/entries", response_model=EntryPageResponse, status_code=status.HTTP_200_OK
)
async def list_entries(
    caller: CallerDep,
    twin_id: TwinDep,
    container: ContainerDep,
    kind: EntryKind | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
    include_hidden: bool = False,
) -> object:
    """Most recent first."""
    page = await container.twins.list_records(
        twin_id, kind=kind, limit=limit, offset=offset, include_hidden=include_hidden
    )
    items = [to_response(record, caller, container) for record in page.items]
    return {"items": items, "total": page.total}


@router.post(
    "/entries/search", response_model=EntryPageResponse, status_code=status.HTTP_200_OK
)
async def search_entries(
    body: EntrySearchRequest,
    caller: CallerDep,
    twin_id: TwinDep,
    container: ContainerDep,
) -> object:
    """Entries with a name, in a range of dates or linked to a condition, most recent
    first."""
    page = await container.twins.list_records(
        twin_id,
        kind=body.kind,
        limit=body.limit,
        offset=body.offset,
        include_hidden=body.include_hidden,
        name=body.name,
        start=body.start,
        end=body.end,
        condition_id=str(body.condition_id) if body.condition_id else None,
    )
    items = [to_response(record, caller, container) for record in page.items]
    return {"items": items, "total": page.total}


@router.post(
    "/entries",
    response_model=EntryResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_write],
)
async def add_entry(
    body: Annotated[EntryRequest, Body()],
    caller: CallerDep,
    twin_id: TwinDep,
    container: ContainerDep,
) -> object:
    data = await _to_domain(body, container)
    record = await container.twins.add_record(twin_id, data)
    return to_response(record, caller, container)


@router.put(
    "/entries/{entry_id}",
    response_model=EntryResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_write],
)
async def update_entry(
    entry_id: UUID,
    body: Annotated[EntryRequest, Body()],
    caller: CallerDep,
    twin_id: TwinDep,
    container: ContainerDep,
) -> object:
    data = await _to_domain(body, container)
    record = await container.twins.update_record(twin_id, str(entry_id), data)
    return to_response(record, caller, container)


@router.put(
    "/appointments/{entry_id}/hidden",
    response_model=AppointmentResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_write],
)
async def hide_appointment(
    entry_id: UUID,
    body: HiddenRequest,
    caller: CallerDep,
    twin_id: TwinDep,
    container: ContainerDep,
) -> object:
    """Hide an appointment that is not relevant, or show it again."""
    record = await container.twins.set_hidden(twin_id, str(entry_id), body.hidden)
    return to_response(record, caller, container)


@router.put(
    "/appointments/{entry_id}/correction",
    response_model=AppointmentResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_write],
)
async def correct_appointment(
    entry_id: UUID,
    body: AppointmentCorrectionRequest,
    caller: CallerDep,
    twin_id: TwinDep,
    container: ContainerDep,
) -> object:
    """Correct the category and the conditions of an appointment, imported or not."""
    record = await container.twins.correct_appointment(
        twin_id,
        str(entry_id),
        category=body.category,
        condition_ids=unique_ids(body.condition_ids),
    )
    return to_response(record, caller, container)


@router.delete(
    "/entries/{entry_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[_write],
)
async def delete_entry(
    entry_id: UUID, twin_id: TwinDep, container: ContainerDep
) -> None:
    await container.twins.delete_record(twin_id, str(entry_id))


@router.get(
    "/metrics",
    response_model=list[MetricSeriesResponse],
    status_code=status.HTTP_200_OK,
)
async def metrics(
    twin_id: TwinDep,
    container: ContainerDep,
    days: Annotated[int, Query(ge=1, le=365)] = 7,
) -> object:
    return await container.twins.metrics(twin_id, days)


@router.get(
    "/medication-sources",
    response_model=list[MedicationSourceResponse],
    status_code=status.HTTP_200_OK,
)
async def medication_sources(_: TwinDep, container: ContainerDep) -> object:
    """Attribution of the reference data, to display in the app."""
    return container.twins.medication_sources


@router.post(
    "/medications/search",
    response_model=MedicationSearchResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(limit_by_account("search", SEARCH_LIMITS))],
)
async def search_medications(
    body: MedicationSearchRequest, _: TwinDep, container: ContainerDep
) -> MedicationSearchResponse:
    found = await container.twins.search_medications(body.query)
    return MedicationSearchResponse(
        items=[MedicationResponse.model_validate(item) for item in found]
    )


@router.post(
    "/analyses",
    response_model=AnalysisResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(require_ai_consent),
        Depends(limit_by_account("analysis", ANALYSIS_LIMITS)),
    ],
)
async def analyze(
    body: AnalysisRequest, caller: CallerDep, twin_id: TwinDep, container: ContainerDep
) -> object:
    """Ask the health agent about recent entries. Needs the AI consent."""
    record = await container.twins.analyze(twin_id, body.language)
    return to_response(record, caller, container)
