"""Management of the site, for the accounts of ``AUTH_ADMIN_EMAILS`` only. The whole
router depends on ``require_admin``: see ``main.py``."""

# system imports
from typing import Annotated
from uuid import UUID

# third-party imports
from fastapi import APIRouter, Depends, Query, Request, status

# local imports
from app.adapters.inbound.dependencies import (
    ADMIN_LIMITS,
    MAX_EXPORTED_EVENTS,
    SENSITIVE_LIMITS,
    CallerDep,
    ContainerDep,
    limit_by_account,
    record_erasure,
    record_event,
)
from app.adapters.inbound.schemas import (
    EventFilterRequest,
    EventSearchRequest,
    EventUserResponse,
    UserEventPageResponse,
    UserEventResponse,
    UserPageResponse,
    UserResponse,
)
from app.application.security_log import OwnedEvent
from app.domain.security import SecurityEventKind

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get(
    "/users",
    response_model=UserPageResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(limit_by_account("admin", ADMIN_LIMITS))],
)
async def users(
    request: Request,
    caller: CallerDep,
    container: ContainerDep,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> UserPageResponse:
    """The accounts, last signed in first, with the space that their data takes."""
    page, total = await container.admin.users(limit, offset)
    await record_event(
        request,
        container,
        SecurityEventKind.ADMIN_USERS_LISTED,
        caller.account.id,
        once_in=caller.session,
    )
    return UserPageResponse(
        items=[
            UserResponse(
                id=UUID(user.account.id),
                name=user.account.name,
                email=user.account.email,
                is_admin=user.is_admin,
                is_self=user.account.id == caller.account.id,
                created_at=user.created_at,
                last_sign_in_at=user.account.last_sign_in_at,
                document_count=user.storage.document_count,
                documents=user.storage.documents,
                storage=user.storage.total,
            )
            for user in page
        ],
        total=total,
    )


@router.post(
    "/security-events/search",
    response_model=UserEventPageResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(limit_by_account("admin-events", ADMIN_LIMITS))],
)
async def search_security_events(
    body: EventSearchRequest,
    request: Request,
    caller: CallerDep,
    container: ContainerDep,
) -> UserEventPageResponse:
    """What happened on the accounts."""
    # Before reading, so that the page already shows it.
    await record_event(
        request,
        container,
        SecurityEventKind.ADMIN_EVENTS_OPENED,
        caller.account.id,
        once_in=caller.session,
    )
    page = await container.security_log.all_events(
        body.filter(), body.order(), body.limit, body.offset
    )
    return _to_page(*page)


@router.post(
    "/security-events/export",
    response_model=UserEventPageResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(limit_by_account("admin-export", SENSITIVE_LIMITS))],
)
async def export_security_events(
    body: EventFilterRequest,
    request: Request,
    caller: CallerDep,
    container: ContainerDep,
) -> UserEventPageResponse:
    """All those that match at once, for a file. Needs a recent sign-in."""
    container.accounts.require_recent_sign_in(caller.session)
    await record_event(
        request, container, SecurityEventKind.ADMIN_EVENTS_EXPORTED, caller.account.id
    )
    page = await container.security_log.all_events(
        body.filter(), body.order(), MAX_EXPORTED_EVENTS, 0
    )
    return _to_page(*page)


def _to_page(events: list[OwnedEvent], total: int) -> UserEventPageResponse:
    return UserEventPageResponse(
        items=[
            UserEventResponse(
                id=UUID(event.id),
                kind=event.kind,
                at=event.at,
                ip=event.ip,
                device=event.device,
                user=EventUserResponse(
                    id=UUID(account.id), name=account.name, email=account.email
                )
                if account
                else None,
            )
            for account, event in events
        ],
        total=total,
    )


@router.delete(
    "/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(limit_by_account("admin-erase", SENSITIVE_LIMITS))],
)
async def delete_user(
    user_id: UUID, request: Request, caller: CallerDep, container: ContainerDep
) -> None:
    """Erase the account of a user and all their data. Needs a recent sign-in."""
    await container.admin.delete_user(caller, str(user_id))
    await record_erasure(request, container)
    await record_event(
        request,
        container,
        SecurityEventKind.ACCOUNT_DELETED_BY_ADMIN,
        caller.account.id,
        target_id=str(user_id),
    )
