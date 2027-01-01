"""Documents of the signed-in user: anonymised in the browser, sent in parts."""

# system imports
from typing import Annotated
from uuid import UUID

# third-party imports
from fastapi import APIRouter, Depends, Path, Request, Response, status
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
    allow_ai,
    check_limit,
    limit_by_account,
    record_event,
)
from app.adapters.inbound.ndjson import NdjsonResponse, lines
from app.adapters.inbound.routers.twin import to_response, unique_ids
from app.adapters.inbound.schemas import (
    AnswerDoneEvent,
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

# local imports
from app.domain.search import (
    AnswerDone,
    AnswerEvent,
    AnswerStarted,
    TextWritten,
    UrgentFound,
)
from app.domain.security import SecurityEventKind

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
        has_text=body.has_text,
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
        await allow_ai(container, caller)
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


@router.post(
    "/answer",
    response_class=NdjsonResponse,
    responses={200: {"model": AnswerLine}},
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(allow_ai),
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
    return NdjsonResponse(lines(request, (_line(event) async for event in events)))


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
    dependencies=[Depends(allow_ai), _read],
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
    document_id: UUID,
    number: PartNumber,
    request: Request,
    caller: CallerDep,
    twin_id: TwinDep,
    container: ContainerDep,
) -> Response:
    """Never displayed from here: the page puts the parts together."""
    content = await container.documents.part(twin_id, str(document_id), number)
    # One event per session, which never says which document.
    await record_event(
        request,
        container,
        SecurityEventKind.DOCUMENTS_OPENED,
        caller.account.id,
        once_in=caller.session,
    )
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
