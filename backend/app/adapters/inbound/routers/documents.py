"""Documents of the signed-in user: anonymised in the browser, sent in parts."""

# system imports
from typing import Annotated
from uuid import UUID

# third-party imports
from fastapi import APIRouter, Depends, Path, Request, Response, status

# local imports
from app.adapters.inbound.dependencies import (
    PART_LIMITS,
    READ_LIMITS,
    WRITE_LIMITS,
    CallerDep,
    ContainerDep,
    TwinDep,
    limit_by_account,
    require_ai_consent,
)
from app.adapters.inbound.routers.twin import to_response, unique_ids
from app.adapters.inbound.schemas import (
    DocumentRequest,
    DocumentResponse,
    DocumentUpdateRequest,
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
