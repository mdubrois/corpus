"""Session, security events, consents, storage, export and erasure. Works without the
storage consent, so that withdrawing it never blocks access to one's own data."""

# system imports
from typing import Annotated
from uuid import UUID

# third-party imports
from fastapi import APIRouter, Depends, Path, Request, Response, status
from fastapi.responses import StreamingResponse

# local imports
from app.adapters.inbound.dependencies import (
    MAX_EXPORTED_EVENTS,
    PICTURE_LIMITS,
    SENSITIVE_LIMITS,
    WRITE_LIMITS,
    CallerDep,
    ContainerDep,
    limit_by_account,
    log_event,
    record_erasure,
    record_event,
)
from app.adapters.inbound.schemas import (
    ConsentRequest,
    ConsentsResponse,
    EventOrderRequest,
    EventPageRequest,
    ExportResponse,
    PreferencesRequest,
    SecurityEventPageResponse,
    SecurityEventResponse,
    SessionResponse,
    StorageResponse,
)
from app.domain.account import CONSENT_TEXT_VERSION, ConsentPurpose
from app.domain.security import SecurityEvent, SecurityEventKind

router = APIRouter(tags=["account"])


@router.get("/session", response_model=SessionResponse, status_code=status.HTTP_200_OK)
async def session(caller: CallerDep, container: ContainerDep) -> SessionResponse:
    """Who is signed in, and what the frontend needs to act for them."""
    consents = await container.accounts.consents(caller.account)
    return SessionResponse(
        name=caller.account.name,
        email=caller.account.email,
        has_picture=caller.account.picture_url is not None,
        language=caller.account.language,
        body_model=caller.account.body_model,
        unit_system=caller.account.unit_system,
        currency=caller.account.currency,
        birth_date=caller.account.birth_date,
        csrf_token=container.accounts.csrf_token(caller.session),
        recent_sign_in=caller.session.is_recent(container.clock.now()),
        consent_version=CONSENT_TEXT_VERSION,
        consents=ConsentsResponse(
            health_storage=consents[ConsentPurpose.HEALTH_STORAGE],
            ai_analysis=consents[ConsentPurpose.AI_ANALYSIS],
        ),
        agent=container.agent_mode(caller.account),
        investigations_enabled=container.investigations.enabled,
        is_admin=container.accounts.is_admin(caller.account),
        documents_enabled=container.documents.enabled,
    )


@router.get(
    "/session/picture",
    status_code=status.HTTP_200_OK,
    response_class=Response,
    responses={200: {"content": {"image/*": {}}}},
    dependencies=[Depends(limit_by_account("picture", PICTURE_LIMITS))],
)
async def picture(caller: CallerDep, container: ContainerDep) -> Response:
    """The caller's Google picture. Relayed, so the browser only talks to this app."""
    image = await container.accounts.picture(caller.account)
    return Response(image.content, media_type=image.media_type)


@router.put(
    "/preferences",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(limit_by_account("write", WRITE_LIMITS))],
)
async def save_preferences(
    body: PreferencesRequest, caller: CallerDep, container: ContainerDep
) -> None:
    """Remember what the caller chose, and their birth date."""
    await container.accounts.set_preferences(
        caller.account,
        language=body.language,
        body_model=body.body_model,
        unit_system=body.unit_system,
        currency=body.currency,
        birth_date=body.birth_date,
        clear_birth_date="birth_date" in body.model_fields_set
        and body.birth_date is None,
    )


@router.delete("/session", status_code=status.HTTP_204_NO_CONTENT)
async def sign_out(
    request: Request, response: Response, caller: CallerDep, container: ContainerDep
) -> None:
    """Invalidate the session server-side, then drop the cookie."""
    await container.accounts.sign_out(request.cookies[container.cookies.session_name])
    container.cookies.clear_session(response)
    await record_event(
        request, container, SecurityEventKind.SIGN_OUT, caller.account.id
    )


@router.delete(
    "/sessions",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(limit_by_account("write", WRITE_LIMITS))],
)
async def sign_out_everywhere(
    request: Request, response: Response, caller: CallerDep, container: ContainerDep
) -> None:
    """End every session of the caller, this one included. Needs no recent sign-in:
    nothing must slow down someone who throws an intruder out."""
    await container.accounts.sign_out_everywhere(caller.account)
    container.cookies.clear_session(response)
    await record_event(
        request,
        container,
        SecurityEventKind.SIGN_OUT_EVERYWHERE,
        caller.account.id,
    )


@router.post(
    "/security-events/search",
    response_model=SecurityEventPageResponse,
    status_code=status.HTTP_200_OK,
)
async def search_own_events(
    body: EventPageRequest, caller: CallerDep, container: ContainerDep
) -> SecurityEventPageResponse:
    """What happened on the account of the caller."""
    page = await container.security_log.own_events(
        caller.account, body.order(), body.limit, body.offset
    )
    return _to_page(*page)


@router.post(
    "/security-events/export",
    response_model=SecurityEventPageResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(limit_by_account("events-export", SENSITIVE_LIMITS))],
)
async def export_own_events(
    body: EventOrderRequest,
    request: Request,
    caller: CallerDep,
    container: ContainerDep,
) -> SecurityEventPageResponse:
    """All of them at once, for a file. Needs a recent sign-in."""
    container.accounts.require_recent_sign_in(caller.session)
    await record_event(
        request, container, SecurityEventKind.EVENTS_EXPORTED, caller.account.id
    )
    page = await container.security_log.own_events(
        caller.account, body.order(), MAX_EXPORTED_EVENTS, 0
    )
    return _to_page(*page)


def _to_page(events: list[SecurityEvent], total: int) -> SecurityEventPageResponse:
    return SecurityEventPageResponse(
        items=[
            SecurityEventResponse(
                id=UUID(event.id),
                kind=event.kind,
                at=event.at,
                ip=event.ip,
                device=event.device,
            )
            for event in events
        ],
        total=total,
    )


@router.post(
    "/consents",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(limit_by_account("write", WRITE_LIMITS))],
)
async def record_consent(
    body: ConsentRequest, request: Request, caller: CallerDep, container: ContainerDep
) -> None:
    """Give or withdraw a consent. Each decision is kept with its date and text."""
    await container.accounts.record_consent(
        caller.account, body.purpose, body.granted, body.version
    )
    await record_event(
        request,
        container,
        SecurityEventKind.CONSENT_GRANTED
        if body.granted
        else SecurityEventKind.CONSENT_WITHDRAWN,
        caller.account.id,
        reason=body.purpose.value,
    )


@router.get("/storage", response_model=StorageResponse, status_code=status.HTTP_200_OK)
async def storage(caller: CallerDep, container: ContainerDep) -> StorageResponse:
    """The space that the data of the caller takes."""
    usage = await container.storage.usage(caller.account.twin_id)
    return StorageResponse(
        total=usage.total,
        documents=usage.documents,
        documents_limit=usage.documents_limit,
        records=usage.database.records,
        search_index=usage.database.search_index,
        investigations=usage.database.investigations,
    )


@router.post(
    "/exports",
    response_model=ExportResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_by_account("export", SENSITIVE_LIMITS))],
)
async def request_export(
    request: Request, caller: CallerDep, container: ContainerDep
) -> ExportResponse:
    """Create a single-use download link. Needs a recent sign-in."""
    ticket = await container.exports.request(caller)
    await record_event(
        request, container, SecurityEventKind.EXPORT_REQUESTED, caller.account.id
    )
    return ExportResponse(url=f"/api/exports/{ticket}")


@router.get(
    "/exports/{ticket}",
    status_code=status.HTTP_200_OK,
    response_class=Response,
    responses={200: {"content": {"application/zip": {}}}},
)
async def download_export(
    ticket: Annotated[str, Path(max_length=64)],
    request: Request,
    caller: CallerDep,
    container: ContainerDep,
) -> Response:
    """Consume the link and send the archive while it is built."""
    archive = await container.exports.download(caller, ticket)
    await record_event(
        request, container, SecurityEventKind.EXPORT_DOWNLOADED, caller.account.id
    )
    return StreamingResponse(
        archive,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="corpus-export.zip"'},
    )


@router.delete(
    "/account",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(limit_by_account("erase", SENSITIVE_LIMITS))],
)
async def delete_account(
    request: Request, response: Response, caller: CallerDep, container: ContainerDep
) -> None:
    """Erase the health data, then the identity. Needs a recent sign-in."""
    await container.erasure.erase(caller, caller.account)
    container.cookies.clear_session(response)
    log_event(request, container, SecurityEventKind.ACCOUNT_DELETED, caller.account.id)
    await record_erasure(request, container)
