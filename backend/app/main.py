"""Application factory: builds the FastAPI app and wires the adapters."""

# system imports
import logging

# third-party imports
from fastapi import APIRouter, Depends, FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

# local imports
from app import __version__
from app.adapters.inbound.dependencies import (
    Overrides,
    build_container,
    check_csrf,
    current_caller,
    require_admin,
)
from app.adapters.inbound.errors import register_error_handlers
from app.adapters.inbound.routers import (
    account,
    admin,
    ai,
    calendar,
    documents,
    investigations,
    public,
    trackers,
    twin,
)
from app.adapters.inbound.schemas import ErrorResponse
from app.adapters.inbound.security import install_security
from app.config import Settings


def create_app(
    settings: Settings | None = None, *, overrides: Overrides | None = None
) -> FastAPI:
    settings = settings or Settings()  # values come from the environment
    app = FastAPI(
        title="corpus API",
        version=__version__,
        openapi_url=None if settings.vercel else "/api/openapi.json",
        docs_url=None if settings.vercel else "/api/docs",
        redoc_url=None,
    )
    app.state.container = build_container(settings, overrides or Overrides())
    register_error_handlers(app)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    install_security(app, settings)

    error = {"model": ErrorResponse}
    api = APIRouter(
        prefix="/api",
        responses=dict.fromkeys([401, 403, 404, 409, 422, 429, 503], error),
    )
    private = [Depends(current_caller), Depends(check_csrf)]
    api.include_router(public.router)
    api.include_router(account.router, dependencies=private)
    api.include_router(ai.router, dependencies=private)
    api.include_router(twin.router, dependencies=private)
    api.include_router(documents.router, dependencies=private)
    api.include_router(investigations.router, dependencies=private)
    api.include_router(trackers.router, dependencies=private)
    api.include_router(calendar.router, dependencies=private)
    api.include_router(admin.router, dependencies=[*private, Depends(require_admin)])
    app.include_router(api)
    return app


logging.basicConfig(level=logging.INFO, format="%(message)s")
# httpx logs full URLs at INFO: they would show medication searches.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpx2").setLevel(logging.WARNING)
logging.getLogger("garmin_personal_api").setLevel(logging.WARNING)
app = create_app()
