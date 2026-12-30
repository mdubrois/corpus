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
    SENSITIVE_LIMITS,
    CallerDep,
    ContainerDep,
    actor,
    limit_by_account,
)
from app.adapters.inbound.schemas import UserPageResponse, UserResponse
from app.adapters.inbound.security import log_security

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
    log_security(
        request, "admin_users_listed", actor=actor(container, caller.account.id)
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
    log_security(
        request,
        "account_deleted_by_admin",
        actor=actor(container, caller.account.id),
        target=actor(container, str(user_id)),
    )
