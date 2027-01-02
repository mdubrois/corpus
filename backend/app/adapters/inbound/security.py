"""Transport-level controls: headers, origin check, body size, correlation id, cookies
and the security log."""

# system imports
import json
import logging
import re
import traceback
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

# third-party imports
import jwt
from fastapi import FastAPI, Request, Response, status

# local imports
from app.adapters.inbound.errors import error_response
from app.application.ports.calendar import CalendarAttempt
from app.application.ports.identity import SignInAttempt
from app.application.ports.trackers import TrackerAttempt
from app.config import Settings
from app.domain.account import SESSION_ABSOLUTE_TTL
from app.domain.records import PART_BYTES

logger = logging.getLogger("corpus")
security_logger = logging.getLogger("corpus.security")

MAX_BODY_BYTES = 64 * 1024
_PART_PATH = re.compile(r"/api/documents/[0-9a-fA-F-]{32,36}/parts/\d{1,4}")
"""Takes more than the others: a part of a document."""
_LABEL_PATH = "/api/food-supplements/label"
"""Takes one photo."""
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cache-Control": "no-store",
}
_ATTEMPT_TTL = timedelta(minutes=10)
_ATTEMPT_AUDIENCE = "corpus:sign-in"
_CALENDAR_AUDIENCE = "corpus:calendar"
_TRACKER_AUDIENCE = "corpus:tracker"
_ALGORITHM = "HS256"


def install_security(app: FastAPI, settings: Settings) -> None:
    """Wrap every request. No CORS middleware: the API is same-origin only, so no
    cross-origin caller is ever granted access."""
    docs = {app.docs_url, app.openapi_url} - {None}

    @app.middleware("http")
    async def guard(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request.state.correlation_id = uuid.uuid4().hex
        response = _reject(request, settings)
        if response is None:
            try:
                response = await call_next(request)
            except Exception as error:
                log_exception(request, error)
                response = error_response(500, "internal_error")
        for name, value in _HEADERS.items():
            if name == "Content-Security-Policy" and request.url.path in docs:
                continue  # local only: the docs page loads scripts from a CDN
            response.headers[name] = value
        response.headers["X-Correlation-ID"] = request.state.correlation_id
        return response


def _reject(request: Request, settings: Settings) -> Response | None:
    """Refuse oversized bodies and cross-site state changes before any route runs."""
    if request.method in _SAFE_METHODS:
        return None
    length = request.headers.get("content-length")
    if length is None and "transfer-encoding" in request.headers:
        return error_response(status.HTTP_411_LENGTH_REQUIRED, "length_required")
    part = request.method == "PUT" and _PART_PATH.fullmatch(request.url.path)
    label = request.method == "POST" and request.url.path == _LABEL_PATH
    limit = PART_BYTES if part or label else MAX_BODY_BYTES
    if length is not None and (not length.isdigit() or int(length) > limit):
        return error_response(status.HTTP_413_CONTENT_TOO_LARGE, "body_too_large")
    if request.headers.get("origin") not in settings.allowed_origins:
        return error_response(status.HTTP_403_FORBIDDEN, "bad_origin")
    return None


def log_exception(request: Request, error: BaseException) -> None:
    """Log where it failed, not the message: that could quote user data."""
    frames = traceback.extract_tb(error.__traceback__)
    logger.error(
        json.dumps(
            {
                "event": "unhandled_error",
                "correlation_id": request.state.correlation_id,
                "type": type(error).__name__,
                "trace": [f"{f.filename}:{f.lineno} {f.name}" for f in frames[-8:]],
            }
        )
    )


def log_security(
    request: Request,
    event: str,
    *,
    actor: str | None = None,
    ip: str | None = None,
    reason: str | None = None,
    target: str | None = None,
) -> None:
    """One JSON line per security event. ``actor``, ``ip`` and ``target`` (the account
    an admin acted on) must already be keyed hashes."""
    security_logger.info(
        json.dumps(
            {
                "event": event,
                "at": datetime.now(UTC).isoformat(),
                "correlation_id": request.state.correlation_id,
                "actor": actor,
                "ip": ip,
                "reason": reason,
                "target": target,
            }
        )
    )


class Cookies:
    """The cookies of the app. All are out of reach of JavaScript."""

    def __init__(self, settings: Settings) -> None:
        self._secure = settings.secure_cookies
        self._key = settings.session_secret.get_secret_value()
        prefix = "__Host-" if self._secure else ""
        self.session_name = f"{prefix}corpus-session"
        self.attempt_name = f"{prefix}corpus-sign-in"
        self.calendar_name = f"{prefix}corpus-calendar"
        self.tracker_name = f"{prefix}corpus-tracker"

    def set_session(self, response: Response, token: str) -> None:
        response.set_cookie(
            self.session_name,
            token,
            max_age=int(SESSION_ABSOLUTE_TTL.total_seconds()),
            httponly=True,
            secure=self._secure,
            samesite="strict",
        )

    def clear_session(self, response: Response) -> None:
        response.delete_cookie(
            self.session_name, httponly=True, secure=self._secure, samesite="strict"
        )

    def set_attempt(self, response: Response, attempt: SignInAttempt) -> None:
        """Lax, not Strict: Google sends the browser back from another site."""
        claims = {
            "state": attempt.state,
            "nonce": attempt.nonce,
            "verifier": attempt.code_verifier,
            "next": attempt.next_path,
        }
        response.set_cookie(
            self.attempt_name,
            self._sign(claims, _ATTEMPT_AUDIENCE),
            max_age=int(_ATTEMPT_TTL.total_seconds()),
            httponly=True,
            secure=self._secure,
            samesite="lax",
        )

    def read_attempt(self, request: Request) -> SignInAttempt | None:
        claims = self._read(request.cookies.get(self.attempt_name), _ATTEMPT_AUDIENCE)
        if claims is None:
            return None
        return SignInAttempt(
            state=claims["state"],
            nonce=claims["nonce"],
            code_verifier=claims["verifier"],
            next_path=claims["next"],
        )

    def clear_attempt(self, response: Response) -> None:
        response.delete_cookie(
            self.attempt_name, httponly=True, secure=self._secure, samesite="lax"
        )

    def set_calendar_attempt(
        self, response: Response, attempt: CalendarAttempt
    ) -> None:
        """Strict: Google sends the browser back to a page, which then calls the API."""
        claims = {
            "state": attempt.state,
            "verifier": attempt.code_verifier,
            "owner": attempt.owner,
        }
        response.set_cookie(
            self.calendar_name,
            self._sign(claims, _CALENDAR_AUDIENCE),
            max_age=int(_ATTEMPT_TTL.total_seconds()),
            httponly=True,
            secure=self._secure,
            samesite="strict",
        )

    def read_calendar_attempt(self, request: Request) -> CalendarAttempt | None:
        cookie = request.cookies.get(self.calendar_name)
        claims = self._read(cookie, _CALENDAR_AUDIENCE)
        if claims is None:
            return None
        return CalendarAttempt(
            state=claims["state"],
            code_verifier=claims["verifier"],
            owner=claims["owner"],
        )

    def clear_calendar_attempt(self, response: Response) -> None:
        response.delete_cookie(
            self.calendar_name, httponly=True, secure=self._secure, samesite="strict"
        )

    def set_tracker_attempt(self, response: Response, attempt: TrackerAttempt) -> None:
        """Strict, like the one of the calendar."""
        response.set_cookie(
            self.tracker_name,
            self._sign(
                {
                    "state": attempt.state,
                    "owner": attempt.owner,
                    "verifier": attempt.code_verifier,
                },
                _TRACKER_AUDIENCE,
            ),
            max_age=int(_ATTEMPT_TTL.total_seconds()),
            httponly=True,
            secure=self._secure,
            samesite="strict",
        )

    def read_tracker_attempt(self, request: Request) -> TrackerAttempt | None:
        claims = self._read(request.cookies.get(self.tracker_name), _TRACKER_AUDIENCE)
        if claims is None:
            return None
        return TrackerAttempt(
            state=claims["state"],
            owner=claims["owner"],
            code_verifier=claims.get("verifier", ""),
        )

    def clear_tracker_attempt(self, response: Response) -> None:
        response.delete_cookie(
            self.tracker_name, httponly=True, secure=self._secure, samesite="strict"
        )

    def _sign(self, claims: dict[str, str], audience: str) -> str:
        now = datetime.now(UTC)
        standard = {
            "iss": audience,
            "aud": audience,
            "nbf": now,
            "exp": now + _ATTEMPT_TTL,
        }
        return jwt.encode({**standard, **claims}, self._key, algorithm=_ALGORITHM)

    def _read(self, token: str | None, audience: str) -> dict[str, Any] | None:
        try:
            return jwt.decode(
                token or "",
                self._key,
                algorithms=[_ALGORITHM],
                audience=audience,
                issuer=audience,
                options={"require": ["exp", "nbf", "iss", "aud"]},
            )
        except jwt.PyJWTError:
            return None
