"""Calendar of the signed-in user. Titles of events go to an AI, so connecting and
importing need the AI consent. The token never goes out."""

# third-party imports
from fastapi import APIRouter, Depends, Request, Response, status

# local imports
from app.adapters.inbound.dependencies import (
    SYNC_LIMITS,
    WRITE_LIMITS,
    CallerDep,
    ContainerDep,
    TwinDep,
    allow_ai,
    limit_by_account,
    record_event,
    require_ai_consent,
)
from app.adapters.inbound.schemas import (
    CalendarAuthorizationResponse,
    CalendarStatusResponse,
    ConnectCalendarRequest,
)
from app.domain.security import SecurityEventKind

router = APIRouter(prefix="/calendar", tags=["calendar"])
_ai = Depends(require_ai_consent)


@router.get("", response_model=CalendarStatusResponse, status_code=status.HTTP_200_OK)
async def calendar_status(twin_id: TwinDep, container: ContainerDep) -> object:
    return await container.calendars.status(twin_id)


@router.post(
    "/authorization",
    response_model=CalendarAuthorizationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_ai, Depends(limit_by_account("calendar-connect", SYNC_LIMITS))],
)
async def authorize_calendar(
    response: Response, caller: CallerDep, _: TwinDep, container: ContainerDep
) -> CalendarAuthorizationResponse:
    """Start the connection: the browser then goes to Google with this address."""
    url, attempt = container.calendars.begin(caller.account)
    container.cookies.set_calendar_attempt(response, attempt)
    return CalendarAuthorizationResponse(url=url)


@router.put(
    "",
    response_model=CalendarStatusResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_ai, Depends(limit_by_account("calendar-connect", SYNC_LIMITS))],
)
async def connect_calendar(
    body: ConnectCalendarRequest,
    request: Request,
    response: Response,
    caller: CallerDep,
    _: TwinDep,
    container: ContainerDep,
) -> object:
    """Finish the connection with what Google gave to the browser."""
    connected = await container.calendars.connect(
        caller.account,
        body.code.get_secret_value(),
        body.state,
        container.cookies.read_calendar_attempt(request),
    )
    container.cookies.clear_calendar_attempt(response)
    await record_event(
        request, container, SecurityEventKind.CALENDAR_CONNECTED, caller.account.id
    )
    return connected


@router.delete(
    "",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(limit_by_account("write", WRITE_LIMITS))],
)
async def disconnect_calendar(
    request: Request, caller: CallerDep, _: TwinDep, container: ContainerDep
) -> None:
    """Forget and revoke the access. The appointments already imported stay."""
    await container.calendars.disconnect(caller.account)
    await record_event(
        request, container, SecurityEventKind.CALENDAR_DISCONNECTED, caller.account.id
    )


@router.post(
    "/sync",
    response_model=CalendarStatusResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(allow_ai),
        Depends(limit_by_account("calendar-sync", SYNC_LIMITS)),
    ],
)
async def sync_calendar(
    caller: CallerDep, _: TwinDep, container: ContainerDep
) -> object:
    """Import the appointments of the last year and the next six months."""
    return await container.calendars.sync(caller.account)
