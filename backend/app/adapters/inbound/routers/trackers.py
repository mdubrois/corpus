"""Trackers of the signed-in user. The twin always comes from the session, and the key
only ever goes in."""

# system imports
from typing import Annotated

# third-party imports
from fastapi import APIRouter, Depends, Path, Request, status

# local imports
from app.adapters.inbound.dependencies import (
    SYNC_LIMITS,
    WRITE_LIMITS,
    CallerDep,
    ContainerDep,
    TwinDep,
    actor,
    limit_by_account,
)
from app.adapters.inbound.schemas import (
    ConnectTrackerRequest,
    TrackerSourceId,
    TrackerStatusResponse,
)
from app.adapters.inbound.security import log_security

router = APIRouter(prefix="/trackers", tags=["trackers"])
SourceDep = Annotated[TrackerSourceId, Path()]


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
    dependencies=[Depends(limit_by_account("tracker-key", SYNC_LIMITS))],
)
async def connect_tracker(
    source: SourceDep,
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
    log_security(
        request, "tracker_connected", actor=actor(container, caller.account.id)
    )
    return connected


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
    """Forget the key. What was already imported stays."""
    await container.trackers.disconnect(twin_id, source)
    log_security(
        request, "tracker_disconnected", actor=actor(container, caller.account.id)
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
