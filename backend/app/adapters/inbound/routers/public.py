"""The only routes that work without a session. Everything else is denied by default."""

# system imports
import hmac
from typing import Annotated
from urllib.parse import urlencode

# third-party imports
from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

# local imports
from app.adapters.inbound.dependencies import (
    SIGN_IN_LIMITS,
    ContainerDep,
    limit_by_ip,
    log_event,
    record_event,
)
from app.adapters.inbound.schemas import AuthConfigResponse, DevSignInRequest
from app.domain.errors import DomainError, InvalidCredential
from app.domain.security import SecurityEventKind

router = APIRouter(tags=["public"])
_limited = Depends(limit_by_ip("sign-in", SIGN_IN_LIMITS))


class HealthResponse(BaseModel):
    status: str


@router.get("/health", response_model=HealthResponse, status_code=status.HTTP_200_OK)
async def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get(
    "/auth/config", response_model=AuthConfigResponse, status_code=status.HTTP_200_OK
)
async def auth_config(container: ContainerDep) -> AuthConfigResponse:
    """Which sign-in methods the frontend should offer."""
    return AuthConfigResponse(
        google_enabled=container.accounts.google_enabled,
        dev_login_enabled=container.accounts.dev_login_enabled,
    )


@router.get(
    "/auth/google/start",
    status_code=status.HTTP_303_SEE_OTHER,
    response_class=RedirectResponse,
    dependencies=[_limited],
)
async def start_google_sign_in(
    container: ContainerDep,
    next_path: Annotated[
        str,
        Query(
            alias="next",
            max_length=60,
            pattern=r"^/[a-z-]*(\?settings=[a-z]+|\?tab=[a-z-]+(&settings=[a-z]+)?)?$",
        ),
    ] = "/",
) -> RedirectResponse:
    """Send the browser to Google. ``next`` can only be a page of this app."""
    url, attempt = container.accounts.begin_sign_in(next_path)
    response = RedirectResponse(url, status_code=status.HTTP_303_SEE_OTHER)
    container.cookies.set_attempt(response, attempt)
    return response


@router.get(
    "/auth/google/callback",
    status_code=status.HTTP_303_SEE_OTHER,
    response_class=RedirectResponse,
    dependencies=[_limited],
)
async def finish_google_sign_in(
    request: Request,
    container: ContainerDep,
    state: Annotated[str, Query(max_length=200)] = "",
    code: Annotated[str, Query(max_length=2000)] = "",
) -> RedirectResponse:
    """Where Google sends the browser back. Any doubt ends on the sign-in page."""
    attempt = container.cookies.read_attempt(request)
    try:
        if attempt is None or not code:
            raise InvalidCredential("sign_in_failed")
        if not hmac.compare_digest(state.encode(), attempt.state.encode()):
            raise InvalidCredential("sign_in_failed")
        opened = await container.accounts.finish_sign_in(code, attempt)
    except DomainError as error:
        log_event(request, container, "sign_in_failed", reason=error.code)
        target = "/login?" + urlencode({"error": error.code})
        response = RedirectResponse(target, status_code=status.HTTP_303_SEE_OTHER)
    else:
        await _drop_previous_session(request, container)
        await record_event(
            request, container, SecurityEventKind.SIGN_IN, opened.account_id
        )
        response = RedirectResponse(
            attempt.next_path, status_code=status.HTTP_303_SEE_OTHER
        )
        container.cookies.set_session(response, opened.token)
    container.cookies.clear_attempt(response)
    return response


@router.post(
    "/auth/dev", status_code=status.HTTP_204_NO_CONTENT, dependencies=[_limited]
)
async def sign_in_for_development(
    body: DevSignInRequest,
    request: Request,
    response: Response,
    container: ContainerDep,
) -> None:
    """Sign in with just a name. Only when AUTH_DEV_LOGIN is set, never on Vercel."""
    opened = await container.accounts.sign_in_for_development(body.name)
    await _drop_previous_session(request, container)
    await record_event(
        request,
        container,
        SecurityEventKind.SIGN_IN,
        opened.account_id,
        reason="development",
    )
    container.cookies.set_session(response, opened.token)


async def _drop_previous_session(request: Request, container: ContainerDep) -> None:
    previous = request.cookies.get(container.cookies.session_name)
    if previous:
        await container.accounts.sign_out(previous)
