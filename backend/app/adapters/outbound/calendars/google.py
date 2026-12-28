"""Google Calendar, read-only, with an access given apart from the sign-in.

Only the title, the start, the place and the id of an event leave this module:
descriptions and the names of guests are not even asked for.
"""

# system imports
import base64
import binascii
import logging
from datetime import UTC, date, datetime, time
from typing import Any
from urllib.parse import parse_qs, urlsplit

# third-party imports
import httpx
from authlib.integrations.httpx_client import AsyncOAuth2Client

# local imports
from app.adapters.outbound.constants import (
    GOOGLE_AUTHORIZE_URL,
    GOOGLE_CALENDAR_EVENT_PAGE_URL,
    GOOGLE_CALENDAR_EVENTS_URL,
    GOOGLE_CALENDAR_FIELDS,
    GOOGLE_CALENDAR_ID,
    GOOGLE_CALENDAR_MAX_PAGES,
    GOOGLE_CALENDAR_PAGE_SIZE,
    GOOGLE_CALENDAR_SCOPE,
    GOOGLE_CALENDAR_TIMEOUT_SECONDS,
    GOOGLE_REVOKE_URL,
    GOOGLE_TOKEN_URL,
)
from app.application.ports.calendar import CalendarAttempt
from app.domain.calendar import CalendarEvent, CalendarEvents
from app.domain.errors import InvalidState, Unavailable

logger = logging.getLogger(__name__)


class GoogleCalendar:
    id = GOOGLE_CALENDAR_ID

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri
        self._transport = transport

    def _http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=GOOGLE_CALENDAR_TIMEOUT_SECONDS, transport=self._transport
        )

    def authorization_url(self, attempt: CalendarAttempt) -> str:
        client = AsyncOAuth2Client(
            client_id=self._client_id,
            redirect_uri=self._redirect_uri,
            scope=GOOGLE_CALENDAR_SCOPE,
            code_challenge_method="S256",
        )
        url, _ = client.create_authorization_url(
            GOOGLE_AUTHORIZE_URL,
            state=attempt.state,
            code_verifier=attempt.code_verifier,
            access_type="offline",
            prompt="consent",  # otherwise a second connection gets no refresh token
        )
        return str(url)

    async def exchange(self, code: str, attempt: CalendarAttempt) -> str:
        answer = await self._token(
            grant_type="authorization_code",
            code=code,
            code_verifier=attempt.code_verifier,
            redirect_uri=self._redirect_uri,
        )
        if answer is None:
            raise InvalidState("calendar_connection_failed")
        token = answer.get("refresh_token")
        if (
            GOOGLE_CALENDAR_SCOPE not in str(answer.get("scope", "")).split()
            or not token
        ):
            raise InvalidState("calendar_access_refused")
        return str(token)

    async def events(
        self, refresh_token: str, start: datetime, end: datetime
    ) -> CalendarEvents:
        answer = await self._token(
            grant_type="refresh_token", refresh_token=refresh_token
        )
        if answer is None:
            raise InvalidState("calendar_access_expired")
        params: dict[str, Any] = {
            "timeMin": start.isoformat(),
            "timeMax": end.isoformat(),
            "singleEvents": "true",
            "eventTypes": ["default", "fromGmail"],  # no birthday, focus time...
            "maxResults": GOOGLE_CALENDAR_PAGE_SIZE,
            "fields": GOOGLE_CALENDAR_FIELDS,
        }
        headers = {"Authorization": f"Bearer {answer.get('access_token')}"}
        items: list[dict[str, Any]] = []
        async with self._http() as client:
            for _ in range(GOOGLE_CALENDAR_MAX_PAGES):
                page = await _json(
                    client.get(
                        GOOGLE_CALENDAR_EVENTS_URL, params=params, headers=headers
                    )
                )
                items += page.get("items", [])
                if not page.get("nextPageToken"):
                    break
                params["pageToken"] = page["nextPageToken"]
            else:
                # An incomplete list would delete the appointments that are missing.
                logger.error("calendar has too many events")
                raise Unavailable("calendar_unavailable")
        try:
            events = [_event(item) for item in items if _is_wanted(item)]
        except (KeyError, TypeError, ValueError) as error:
            logger.error("calendar sent an unexpected event")
            raise Unavailable("calendar_unavailable") from error
        addresses = (_address(item) for item in items)
        return CalendarEvents(events, next(filter(None, addresses), None))

    async def revoke(self, refresh_token: str) -> None:
        try:
            async with self._http() as client:
                response = await client.post(
                    GOOGLE_REVOKE_URL, data={"token": refresh_token}
                )
            if response.is_error:
                logger.warning("calendar revocation got %s", response.status_code)
        except httpx.HTTPError:
            logger.warning("calendar revocation failed")

    def event_url(self, event_id: str, address: str) -> str:
        eid = base64.urlsafe_b64encode(f"{event_id} {address}".encode()).decode()
        return GOOGLE_CALENDAR_EVENT_PAGE_URL + eid.rstrip("=")

    async def _token(self, **grant: str) -> dict[str, Any] | None:
        """Answer of the token endpoint. None if Google refuses the grant."""
        data = {
            "client_id": self._client_id,
            "client_secret": self._client_secret,
            **grant,
        }
        async with self._http() as client:
            try:
                response = await client.post(GOOGLE_TOKEN_URL, data=data)
                if (
                    response.status_code == httpx.codes.BAD_REQUEST
                    and response.json().get("error") == "invalid_grant"
                ):
                    return None
            except (httpx.HTTPError, ValueError, AttributeError) as error:
                raise Unavailable("calendar_unavailable") from error
        return _body(response)


async def _json(call: Any) -> dict[str, Any]:
    try:
        response = await call
    except httpx.HTTPError as error:
        logger.error("calendar unreachable")
        raise Unavailable("calendar_unavailable") from error
    if response.status_code == httpx.codes.UNAUTHORIZED:
        raise InvalidState("calendar_access_expired")
    return _body(response)


def _body(response: httpx.Response) -> dict[str, Any]:
    """Checked JSON object. Only the status is logged: the rest could be personal."""
    if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
        raise Unavailable("calendar_busy")
    if response.is_error:
        logger.error("calendar failed with status %s", response.status_code)
        raise Unavailable("calendar_unavailable")
    try:
        body = response.json()
    except ValueError as error:
        raise Unavailable("calendar_unavailable") from error
    if not isinstance(body, dict):
        raise Unavailable("calendar_unavailable")
    return body


def _is_wanted(item: dict[str, Any]) -> bool:
    """Has a title, and is neither cancelled nor declined by the user."""
    declined = any(
        guest.get("self") and guest.get("responseStatus") == "declined"
        for guest in item.get("attendees", [])
    )
    return (
        bool(item.get("summary")) and item.get("status") != "cancelled" and not declined
    )


def _event(item: dict[str, Any]) -> CalendarEvent:
    start = item["start"]
    all_day = "date" in start
    moment = (
        datetime.combine(date.fromisoformat(start["date"]), time(12), UTC)
        if all_day
        else datetime.fromisoformat(start["dateTime"])
    )
    if moment.tzinfo is None:
        raise ValueError("no offset")
    return CalendarEvent(
        id=str(item["id"]),
        title=str(item["summary"]),
        date_time=moment.astimezone(UTC),
        all_day=all_day,
        location=str(item.get("location") or ""),
    )


def _address(item: dict[str, Any]) -> str | None:
    """Google's links hold ``<event id> <calendar address>`` in base64."""
    try:
        eid = parse_qs(urlsplit(item["htmlLink"]).query)["eid"][0]
        text = base64.urlsafe_b64decode(eid + "=" * (-len(eid) % 4)).decode()
    except (KeyError, ValueError, binascii.Error):
        return None
    event_id, _, address = text.partition(" ")
    return address if event_id == item.get("id") and address else None
