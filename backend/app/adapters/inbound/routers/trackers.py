"""Trackers of the signed-in user. The twin always comes from the session, and the key
only ever goes in."""

# system imports
from typing import Annotated

# third-party imports
from fastapi import APIRouter, Depends, Path, Request, Response, status

# local imports
from app.adapters.inbound.dependencies import (
    SYNC_LIMITS,
    WRITE_LIMITS,
    CallerDep,
    ContainerDep,
    TwinDep,
    limit_by_account,
    record_event,
)
from app.adapters.inbound.schemas import (
    ConnectTrackerRequest,
    FinishTrackerRequest,
    KeyTrackerId,
    OAuthTrackerId,
    TrackerAuthorizationResponse,
    TrackerSourceId,
    TrackerStatusResponse,
)
from app.domain.security import SecurityEventKind

router = APIRouter(prefix="/trackers", tags=["trackers"])
SourceDep = Annotated[TrackerSourceId, Path()]
OAuthSourceDep = Annotated[OAuthTrackerId, Path()]
_connect = Depends(limit_by_account("tracker-key", SYNC_LIMITS))


@router.get(
    "/{source}", response_model=TrackerStatusResponse, status_code=status.HTTP_200_OK
)
async def tracker_status(
    source: SourceDep, twin_id: TwinDep, container: ContainerDep
) -> object:
    return await container.trackers.status(twin_id, source)


@router.put(
    "/{source}",
    response_model=TrackerStatusResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_connect],
)
async def connect_tracker(
    source: Annotated[KeyTrackerId, Path()],
    body: ConnectTrackerRequest,
    request: Request,
    caller: CallerDep,
    twin_id: TwinDep,
    container: ContainerDep,
) -> object:
    """Check the key with the source, then store it encrypted. Replaces the last one."""
    connected = await container.trackers.connect(
        twin_id, source, body.api_key.get_secret_value()
    )
    await record_event(
        request, container, SecurityEventKind.TRACKER_CONNECTED, caller.account.id
    )
    return connected


@router.post(
    "/{source}/authorization",
    response_model=TrackerAuthorizationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_connect],
)
async def authorize_tracker(
    source: OAuthSourceDep,
    response: Response,
    caller: CallerDep,
    _: TwinDep,
    container: ContainerDep,
) -> TrackerAuthorizationResponse:
    """Start the connection: the browser then goes to the source with this address."""
    url, attempt = container.trackers.begin(caller.account.id, source)
    container.cookies.set_tracker_attempt(response, attempt)
    return TrackerAuthorizationResponse(url=url)


@router.put(
    "/{source}/authorization",
    response_model=TrackerStatusResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_connect],
)
async def finish_tracker_authorization(
    source: OAuthSourceDep,
    body: FinishTrackerRequest,
    request: Request,
    response: Response,
    caller: CallerDep,
    twin_id: TwinDep,
    container: ContainerDep,
) -> object:
    """Finish the connection with what the source gave to the browser."""
    connected = await container.trackers.finish(
        twin_id,
        caller.account.id,
        source,
        body.code.get_secret_value(),
        body.state,
        container.cookies.read_tracker_attempt(request),
    )
    container.cookies.clear_tracker_attempt(response)
    await record_event(
        request, container, SecurityEventKind.TRACKER_CONNECTED, caller.account.id
    )
    return connected


@router.post(
    "/{source}/confirmation",
    response_model=TrackerStatusResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(limit_by_account("write", WRITE_LIMITS))],
)
async def confirm_tracker(
    source: OAuthSourceDep, twin_id: TwinDep, container: ContainerDep
) -> object:
    """The user says that the person who gave access is them: imports can start."""
    return await container.trackers.confirm(twin_id, source)


@router.delete(
    "/{source}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(limit_by_account("write", WRITE_LIMITS))],
)
async def disconnect_tracker(
    source: SourceDep,
    request: Request,
    caller: CallerDep,
    twin_id: TwinDep,
    container: ContainerDep,
) -> None:
    """Forget the key or the access. What was already imported stays."""
    await container.trackers.disconnect(twin_id, source)
    await record_event(
        request, container, SecurityEventKind.TRACKER_DISCONNECTED, caller.account.id
    )


@router.delete(
    "/{source}/data",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(limit_by_account("write", WRITE_LIMITS))],
)
async def delete_tracker_data(
    source: OAuthSourceDep,
    request: Request,
    caller: CallerDep,
    twin_id: TwinDep,
    container: ContainerDep,
) -> None:
    """Delete everything imported, for instance if it was of someone else. Disconnects
    too: the next sync would bring it back."""
    await container.trackers.disconnect(twin_id, source, delete_data=True)
    await record_event(
        request, container, SecurityEventKind.TRACKER_DATA_DELETED, caller.account.id
    )


@router.post(
    "/{source}/sync",
    response_model=TrackerStatusResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(limit_by_account("sync", SYNC_LIMITS))],
)
async def sync_tracker(
    source: SourceDep, caller: CallerDep, twin_id: TwinDep, container: ContainerDep
) -> object:
    """Import what is new or still changing; the last year the first time."""
    return await container.trackers.sync(twin_id, source, caller.account.name)
