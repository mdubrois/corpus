"""Documents of the signed-in user: anonymised in the browser, sent in parts."""

# system imports
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

# third-party imports
from fastapi import APIRouter, Depends, Path, Request, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.adapters.inbound.dependencies import (
    ANSWER_LIMITS,
    DOCUMENT_SEARCH_LIMITS,
    PART_LIMITS,
    READ_LIMITS,
    WRITE_LIMITS,
    CallerDep,
    ContainerDep,
    TwinDep,
    check_limit,
    limit_by_account,
    require_ai_consent,
)
from app.adapters.inbound.routers.twin import to_response, unique_ids
from app.adapters.inbound.schemas import (
    AnswerDoneEvent,
    AnswerErrorEvent,
    AnswerLine,
    AnswerStartedEvent,
    AnswerTextEvent,
    AnswerUrgentEvent,
    DocumentAnswerRequest,
    DocumentRequest,
    DocumentResponse,
    DocumentSearchRequest,
    DocumentSearchResponse,
    DocumentUpdateRequest,
)
from app.adapters.inbound.security import log_exception

# local imports
from app.domain.errors import Unavailable
from app.domain.search import (
    AnswerDone,
    AnswerEvent,
    AnswerStarted,
    TextWritten,
    UrgentFound,
)

router = APIRouter(prefix="/documents", tags=["documents"])
_write = Depends(limit_by_account("write", WRITE_LIMITS))
_part = Depends(limit_by_account("part", PART_LIMITS))
_read = Depends(limit_by_account("read", READ_LIMITS))
_BINARY = {
    "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
}
PartNumber = Annotated[int, Path(ge=0, le=1000)]


@router.post(
    "",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_write],
)
async def start_document(
    body: DocumentRequest, caller: CallerDep, twin_id: TwinDep, container: ContainerDep
) -> object:
    """Announce a document. Then send its parts, and complete it."""
    record = await container.documents.start(
        twin_id,
        name=body.name,
        description=body.description,
        mime_type=body.mime_type,
        sizes=body.sizes,
        appointment_ids=unique_ids(body.appointment_ids),
        condition_ids=unique_ids(body.condition_ids),
    )
    return to_response(record, caller, container)


@router.post(
    "/search",
    response_model=DocumentSearchResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(limit_by_account("document-search", DOCUMENT_SEARCH_LIMITS))],
)
async def search_documents(
    body: DocumentSearchRequest,
    request: Request,
    caller: CallerDep,
    twin_id: TwinDep,
    container: ContainerDep,
) -> object:
    """Search the documents by their words. With ``ai``, also by related words and
    meaning."""
    if body.ai:
        await require_ai_consent(container, caller)
        await check_limit(request, container, caller, "ai-search", ANSWER_LIMITS)
    account = caller.account
    matches = await container.documents.search(
        twin_id,
        body.query,
        name=account.name,
        email=account.email,
        birth_date=account.birth_date,
        with_ai=body.ai,
        document_ids=None
        if body.document_ids is None
        else {str(key) for key in body.document_ids},
    )
    return {"items": matches}


class NdjsonResponse(StreamingResponse):
    """One JSON object per line."""

    media_type = "application/x-ndjson"


@router.post(
    "/answer",
    response_class=NdjsonResponse,
    responses={200: {"model": AnswerLine}},
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(require_ai_consent),
        Depends(limit_by_account("answer", ANSWER_LIMITS)),
    ],
)
async def answer_from_documents(
    body: DocumentAnswerRequest,
    request: Request,
    caller: CallerDep,
    twin_id: TwinDep,
    container: ContainerDep,
) -> NdjsonResponse:
    """Write an answer from what a search found, sent as it is written. Separate from
    the search, so that the documents are shown without waiting for it."""
    account = caller.account
    events = await container.documents.answer(
        twin_id,
        body.query,
        [(str(source.document_id), source.positions) for source in body.sources],
        name=account.name,
        email=account.email,
        birth_date=account.birth_date,
        language=account.language,
    )
    return NdjsonResponse(_lines(request, events))


async def _lines(
    request: Request, events: AsyncIterator[AnswerEvent]
) -> AsyncIterator[str]:
    """The status is already sent when a failure happens here: it is told in a line."""
    try:
        async for event in events:
            yield _line(event).model_dump_json() + "\n"
    except Unavailable as error:
        yield AnswerErrorEvent(code=error.code).model_dump_json() + "\n"
    except Exception as error:
        log_exception(request, error)
        yield AnswerErrorEvent(code="internal_error").model_dump_json() + "\n"


def _line(event: AnswerEvent) -> BaseModel:
    match event:
        case AnswerStarted(documents):
            return AnswerStartedEvent(documents=documents)
        case UrgentFound():
            return AnswerUrgentEvent()
        case TextWritten(text):
            return AnswerTextEvent(text=text)
        case AnswerDone(source_ids, urgent):
            return AnswerDoneEvent.model_validate(
                {"source_ids": source_ids, "urgent": urgent}
            )


@router.put(
    "/{document_id}/parts/{number}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[_part],
    openapi_extra={"requestBody": {"required": True, "content": _BINARY}},
)
async def put_part(
    document_id: UUID,
    number: PartNumber,
    request: Request,
    twin_id: TwinDep,
    container: ContainerDep,
) -> None:
    """Send 4 MB of the content; the last part is what remains."""
    content = await request.body()  # its size was checked before the route
    await container.documents.put_part(twin_id, str(document_id), number, content)


@router.post(
    "/{document_id}/completion",
    response_model=DocumentResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_write],
)
async def finish_document(
    document_id: UUID, caller: CallerDep, twin_id: TwinDep, container: ContainerDep
) -> object:
    """Show the document, once all its parts are there."""
    record = await container.documents.finish(twin_id, str(document_id))
    return to_response(record, caller, container)


@router.post(
    "/{document_id}/text",
    response_model=DocumentResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_ai_consent), _read],
)
async def read_document(
    document_id: UUID, caller: CallerDep, twin_id: TwinDep, container: ContainerDep
) -> object:
    """Read the text of a document with an AI, so that it can be searched. The
    anonymised content is sent to it."""
    account = caller.account
    record = await container.documents.read_text(
        twin_id,
        str(document_id),
        name=account.name,
        email=account.email,
        birth_date=account.birth_date,
    )
    return to_response(record, caller, container)


@router.get(
    "/{document_id}/parts/{number}",
    status_code=status.HTTP_200_OK,
    response_class=Response,
    responses={200: {"content": _BINARY}},
    dependencies=[_part],
)
async def get_part(
    document_id: UUID, number: PartNumber, twin_id: TwinDep, container: ContainerDep
) -> Response:
    """Never displayed from here: the page puts the parts together."""
    content = await container.documents.part(twin_id, str(document_id), number)
    return Response(
        content,
        media_type="application/octet-stream",
        headers={"Content-Disposition": "attachment"},
    )


@router.put(
    "/{document_id}",
    response_model=DocumentResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_write],
)
async def update_document(
    document_id: UUID,
    body: DocumentUpdateRequest,
    caller: CallerDep,
    twin_id: TwinDep,
    container: ContainerDep,
) -> object:
    """Correct the name, the description and the links."""
    record = await container.documents.update(
        twin_id,
        str(document_id),
        name=body.name,
        description=body.description,
        appointment_ids=unique_ids(body.appointment_ids),
        condition_ids=unique_ids(body.condition_ids),
    )
    return to_response(record, caller, container)


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[_write],
)
async def delete_document(
    document_id: UUID, twin_id: TwinDep, container: ContainerDep
) -> None:
    """Delete the content, then the record."""
    await container.documents.delete(twin_id, str(document_id))
