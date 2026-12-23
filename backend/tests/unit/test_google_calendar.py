"""Google Calendar connector, against recorded shapes of its answers."""

# system imports
import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, urlsplit

# third-party imports
import httpx
import pytest

# local imports
from app.adapters.outbound.calendars.google import GoogleCalendar
from app.application.ports.calendar import CalendarAttempt
from app.domain.calendar import clean_location, without_identity
from app.domain.errors import DomainError

START, END = datetime(2025, 1, 15, tzinfo=UTC), datetime(2026, 7, 17, tzinfo=UTC)
ATTEMPT = CalendarAttempt(state="state", code_verifier="v" * 50, owner="o")
SCOPE = "https://www.googleapis.com/auth/calendar.events.owned.readonly"
ADDRESS = "marie@example.com"
Answer = Callable[[httpx.Request], httpx.Response]


def connector(answer: Answer) -> GoogleCalendar:
    return GoogleCalendar(
        client_id="id",
        client_secret="made-up",
        redirect_uri="http://localhost:5173/google-calendar",
        transport=httpx.MockTransport(answer),
    )


def item(id: str, start: dict[str, str], **more: Any) -> dict[str, Any]:
    link = connector(lambda _: httpx.Response(500)).event_url(id, ADDRESS)
    return {"id": id, "summary": id, "start": start, "htmlLink": link, **more}


def google(*pages: dict[str, Any], seen: list[httpx.Request] | None = None) -> Answer:
    remaining = list(pages)

    def answer(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "access"})
        return httpx.Response(200, json=remaining.pop(0))

    return answer


def test_asks_for_the_narrowest_offline_access() -> None:
    url = connector(google()).authorization_url(ATTEMPT)
    query = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    assert query["scope"] == SCOPE
    assert query["access_type"] == "offline"
    assert query["state"] == "state"
    assert query["code_challenge_method"] == "S256"
    assert "v" * 50 not in url
    assert query["redirect_uri"] == "http://localhost:5173/google-calendar"


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (200, {"refresh_token": "r", "scope": SCOPE}, "r"),
        (200, {"refresh_token": "r", "scope": "openid"}, "calendar_access_refused"),
        (200, {"scope": SCOPE}, "calendar_access_refused"),
        (400, {"error": "invalid_grant"}, "calendar_connection_failed"),
        (401, {"error": "invalid_client"}, "calendar_unavailable"),
        (500, {}, "calendar_unavailable"),
    ],
)
async def test_exchange(status: int, body: dict[str, str], expected: str) -> None:
    source = connector(lambda _: httpx.Response(status, json=body))
    try:
        result = await source.exchange("code", ATTEMPT)
    except DomainError as error:
        result = error.code
    assert result == expected


async def test_reads_every_page_and_keeps_only_real_appointments() -> None:
    day, me = {"date": "2026-02-01"}, {"self": True, "responseStatus": "declined"}
    seen: list[httpx.Request] = []
    pages = (
        {
            "items": [
                item("timed", {"dateTime": "2026-02-01T09:30:00+01:00"}),
                item("day", day),
            ],
            "nextPageToken": "next",
        },
        {
            "items": [
                item("declined", day, attendees=[me]),
                item("cancelled", day, status="cancelled"),
                item("untitled", day, summary=""),
                item("other", day, attendees=[{"responseStatus": "declined"}]),
            ]
        },
    )
    found = await connector(google(*pages, seen=seen)).events("refresh", START, END)
    assert [(e.id, e.date_time.isoformat(), e.all_day) for e in found.items] == [
        ("timed", "2026-02-01T08:30:00+00:00", False),
        ("day", "2026-02-01T12:00:00+00:00", True),
        ("other", "2026-02-01T12:00:00+00:00", True),
    ]
    assert found.address == ADDRESS
    first, second = seen[1].url.params, seen[2].url.params
    assert first["timeMin"] == "2025-01-15T00:00:00+00:00"
    assert first.get_list("eventTypes") == ["default", "fromGmail"]
    assert first["singleEvents"] == "true"
    assert "description" not in first["fields"] and "location" in first["fields"]
    assert second["pageToken"] == "next"


@pytest.mark.parametrize(
    ("token_answer", "events_answer", "code"),
    [
        ((400, {"error": "invalid_grant"}), (200, {}), "calendar_access_expired"),
        ((400, {"error": "other"}), (200, {}), "calendar_unavailable"),
        ((200, {"access_token": "a"}), (401, {}), "calendar_access_expired"),
        ((200, {"access_token": "a"}), (403, {}), "calendar_unavailable"),
        ((200, {"access_token": "a"}), (429, {}), "calendar_busy"),
        ((200, {"access_token": "a"}), (200, []), "calendar_unavailable"),
        (
            (200, {"access_token": "a"}),
            (200, {"items": [{"id": "x", "summary": "x", "start": {}}]}),
            "calendar_unavailable",
        ),
        # Never ends: importing a part would delete the rest.
        (
            (200, {"access_token": "a"}),
            (200, {"nextPageToken": "again"}),
            "calendar_unavailable",
        ),
    ],
)
async def test_failures_have_a_stable_code(
    token_answer: tuple[int, Any], events_answer: tuple[int, Any], code: str
) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        is_token = request.url.host == "oauth2.googleapis.com"
        status, body = token_answer if is_token else events_answer
        return httpx.Response(status, content=json.dumps(body))

    with pytest.raises(DomainError) as raised:
        await connector(answer).events("refresh", START, END)
    assert raised.value.code == code


async def test_unreachable_google() -> None:
    def answer(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    source = connector(answer)
    with pytest.raises(DomainError) as raised:
        await source.events("refresh", START, END)
    assert raised.value.code == "calendar_unavailable"
    await source.revoke("refresh")  # best effort


async def test_an_unknown_link_format_gives_no_address() -> None:
    odd = item("a", {"date": "2026-02-01"})
    odd["htmlLink"] = "https://calendar.google.com/event?eid=%%%"
    found = await connector(google({"items": [odd]})).events("refresh", START, END)
    assert (len(found.items), found.address) == (1, None)


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Marc Dubrois - Kiné", "Kiné"),
        ("RDV dentiste marc", "RDV dentiste"),
        ("Dr Martin (marc.d@example.com)", "Dr Martin"),
        ("IRM Marcel", "IRM Marcel"),
        ("Marc", ""),
    ],
)
def test_titles_lose_the_identity_of_the_user(title: str, expected: str) -> None:
    assert without_identity(title, "Marc Dubrois") == expected


@pytest.mark.parametrize(
    ("location", "expected"),
    [
        ("12 rue de la Paix,\n75002 Paris", "12 rue de la Paix, 75002 Paris"),
        ("Chez Marc Dubrois, 3 rue Saint-Marc", "Chez , 3 rue Saint-Marc"),
        ("DUBROIS Marc, Lyon", "Lyon"),
        ("https://zoom.example/j/1?pwd=secret", ""),
        ("Cabinet, www.example.com/x", "Cabinet"),
        ("Lyon (marc@example.com)", "Lyon"),
        ("", ""),
    ],
)
def test_a_location_keeps_no_identity_nor_link(location: str, expected: str) -> None:
    assert clean_location(location, "Marc Dubrois") == expected


async def test_the_location_of_an_event_is_read() -> None:
    start = {"dateTime": "2026-01-20T09:00:00+01:00"}
    page = {"items": [item("a", start, location="Lyon"), item("b", start)]}
    found = await connector(google(page)).events("refresh", START, END)
    assert [event.location for event in found.items] == ["Lyon", ""]
