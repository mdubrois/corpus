"""Discussions with the health agent about a symptom, a condition or an
appointment."""

# system imports
from collections.abc import AsyncIterator
from dataclasses import asdict
from uuid import UUID

# third-party imports
from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel

# local imports
from app.adapters.inbound.dependencies import (
    INVESTIGATION_LIMITS,
    WRITE_LIMITS,
    CallerDep,
    ContainerDep,
    TwinDep,
    limit_by_account,
    require_ai_consent,
)
from app.adapters.inbound.ndjson import NdjsonResponse, lines
from app.adapters.inbound.schemas import (
    ExploreRequest,
    InvestigationLine,
    InvestigationRequest,
    InvestigationResponse,
    InvestigationSummaryResponse,
    MergeRequest,
    NoteDraftRequest,
    NoteDraftResponse,
    ProgressLine,
    QuestionRequest,
    StepLine,
    StepResponse,
    ThoughtLine,
    TurnTextLine,
)
from app.domain.investigation import AnswerWritten, Progress, StepDone, ThoughtWritten
from app.domain.records import HealthRecord, Investigation

router = APIRouter(prefix="/investigations", tags=["investigations"])
_asks = [
    Depends(require_ai_consent),
    Depends(limit_by_account("write", WRITE_LIMITS)),
]


@router.get(
    "",
    response_model=list[InvestigationSummaryResponse],
    status_code=status.HTTP_200_OK,
)
async def list_investigations(twin_id: TwinDep, container: ContainerDep) -> object:
    """The last changed first."""
    return [
        {
            **_values(record),
            "question": data.turns[0].question,
            "turn_count": len(data.turns),
            "urgent": any(turn.urgent for turn in data.turns),
        }
        for record in await container.investigations.all(twin_id)
        if isinstance(data := record.data, Investigation)
    ]


@router.post(
    "",
    response_model=InvestigationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=_asks,
)
async def start_investigation(
    body: InvestigationRequest, caller: CallerDep, _: TwinDep, container: ContainerDep
) -> object:
    """Start from a symptom, a condition or an appointment. Then ask for the answers."""
    record = await container.investigations.create(
        caller.account, str(body.entry_id), body.question
    )
    return _values(record)


@router.get(
    "/{investigation_id}",
    response_model=InvestigationResponse,
    status_code=status.HTTP_200_OK,
)
async def read_investigation(
    investigation_id: UUID, twin_id: TwinDep, container: ContainerDep
) -> object:
    return _values(await container.investigations.get(twin_id, str(investigation_id)))


@router.post(
    "/{investigation_id}/branches",
    response_model=InvestigationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=_asks,
)
async def explore_options(
    investigation_id: UUID,
    body: ExploreRequest,
    twin_id: TwinDep,
    container: ContainerDep,
) -> object:
    """Open one branch per option. Then ask for the answers."""
    record = await container.investigations.explore(
        twin_id, str(investigation_id), body.turn_id, body.options
    )
    return _values(record)


@router.post(
    "/{investigation_id}/merges",
    response_model=InvestigationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=_asks,
)
async def merge_branch(
    investigation_id: UUID,
    body: MergeRequest,
    twin_id: TwinDep,
    container: ContainerDep,
) -> object:
    """Set a branch aside and tell others that it is no longer relevant. Then ask for
    the answers."""
    record = await container.investigations.merge(
        twin_id, str(investigation_id), body.turn_id, body.into
    )
    return _values(record)


@router.post(
    "/{investigation_id}/questions",
    response_model=InvestigationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=_asks,
)
async def ask_question(
    investigation_id: UUID,
    body: QuestionRequest,
    caller: CallerDep,
    _: TwinDep,
    container: ContainerDep,
) -> object:
    """Ask after a turn: another branch if it already has a follow-up. Then ask for the
    answers."""
    record = await container.investigations.ask(
        caller.account, str(investigation_id), body.turn_id, body.question
    )
    return _values(record)


@router.post(
    "/{investigation_id}/note-draft",
    response_model=NoteDraftResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(require_ai_consent),
        Depends(limit_by_account("note_draft", INVESTIGATION_LIMITS)),
    ],
)
async def draft_note(
    investigation_id: UUID,
    body: NoteDraftRequest,
    caller: CallerDep,
    _: TwinDep,
    container: ContainerDep,
) -> object:
    """Sum up a branch as a note to check. Saves nothing."""
    note, note_id = await container.investigations.draft_note(
        caller.account, str(investigation_id), body.turn_id
    )
    return {**asdict(note), "note_id": note_id}


@router.post(
    "/{investigation_id}/answers",
    response_class=NdjsonResponse,
    responses={200: {"model": ProgressLine}},
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(require_ai_consent),
        Depends(limit_by_account("investigation", INVESTIGATION_LIMITS)),
    ],
)
async def answer_investigation(
    investigation_id: UUID, request: Request, twin_id: TwinDep, container: ContainerDep
) -> NdjsonResponse:
    """Answer every question that has no answer, and tell the reasoning as it goes. The
    last line has the investigation as it was saved. Closing the connection stops it."""
    await container.investigations.get(twin_id, str(investigation_id))
    events = container.investigations.answer(twin_id, str(investigation_id))
    return NdjsonResponse(lines(request, _lines(events)))


async def _lines(
    events: AsyncIterator[Progress | HealthRecord],
) -> AsyncIterator[BaseModel]:
    async for event in events:
        match event:
            case ThoughtWritten(turn_id, text):
                yield ThoughtLine(turn_id=turn_id, text=text)
            case AnswerWritten(turn_id, text):
                yield TurnTextLine(turn_id=turn_id, text=text)
            case StepDone(turn_id, step):
                yield StepLine(turn_id=turn_id, step=StepResponse.model_validate(step))
            case HealthRecord():
                yield InvestigationLine.model_validate(
                    {"investigation": _values(event)}
                )


def _values(record: HealthRecord) -> dict[str, object]:
    """The response model picks the fields. Authors stay out: they hold the twin id."""
    return {"id": record.id, "updated_at": record.updated_at, **asdict(record.data)}
