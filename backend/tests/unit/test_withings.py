"""Withings connector, against the shapes that its reference documents."""

# system imports
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any
from urllib.parse import parse_qs, urlsplit

# third-party imports
import httpx
import pytest

# local imports
from app.adapters.outbound.trackers.withings import WithingsTracker
from app.application.ports.trackers import TrackerAttempt
from app.domain.errors import DomainError
from app.domain.records import Metric

OLDEST = date(2025, 1, 15)
MOMENT = datetime(2026, 1, 14, 23, 30, tzinfo=UTC)
SINCE = datetime(2026, 1, 10, tzinfo=UTC)
TOKEN = {"userid": 363, "access_token": "access", "refresh_token": "next"}
Answer = Callable[[httpx.Request], httpx.Response]


def connector(answer: Answer) -> WithingsTracker:
    return WithingsTracker(
        client_id="id",
        client_secret="made-up",
        redirect_uri="http://localhost:5173/withings",
        transport=httpx.MockTransport(answer),
    )


def withings(
    *bodies: dict[str, Any], seen: list[dict[str, str]] | None = None
) -> Answer:
    remaining = list(bodies)

    def answer(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            form = parse_qs(request.content.decode())
            seen.append({name: values[0] for name, values in form.items()})
        return httpx.Response(200, json={"status": 0, "body": remaining.pop(0)})

    return answer


def group(id: int, *measures: tuple[int, int, int], **more: Any) -> dict[str, Any]:
    return {
        "grpid": id,
        "attrib": 0,
        "category": 1,
        "date": int(MOMENT.timestamp()),
        "measures": [{"type": t, "value": v, "unit": u} for t, v, u in measures],
        **more,
    }


def page(*groups: dict[str, Any], **more: Any) -> dict[str, Any]:
    return {"timezone": "Europe/Paris", "measuregrps": list(groups), **more}


def test_asks_for_the_measurements_only() -> None:
    url = connector(withings()).authorization_url(TrackerAttempt("abc", "owner"))
    query = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    assert url.startswith("https://account.withings.com/")
    assert (query["scope"], query["state"]) == ("user.metrics", "abc")
    assert query["redirect_uri"] == "http://localhost:5173/withings"


async def test_the_access_says_who_gave_it() -> None:
    seen: list[dict[str, str]] = []
    access = await connector(withings(TOKEN, seen=seen)).exchange("code", "")
    assert (access.user_id, access.refresh_token) == ("363", "next")
    assert "next" not in repr(access)
    assert seen[0]["grant_type"] == "authorization_code"


async def test_values_are_converted_and_dated_in_the_time_zone_of_the_user() -> None:
    scale = group(1, (1, 70500, -3), (6, 182, -1), (167, 71, 0), (999, 1, 0))
    pressure = group(2, (9, 80, 0), (10, 121, 0), (11, 62, 0))
    heat = group(3, (12, 365, -1), (71, 3712, -2), (73, 341, -1))
    found = await connector(withings(page(scale, pressure, heat))).read(
        "access", OLDEST, None
    )
    assert [reading.values for reading in found.readings] == [
        {Metric.WEIGHT: 70.5, Metric.FAT_RATIO: 18.2, Metric.NERVE_HEALTH_SCORE: 71},
        {
            Metric.DIASTOLIC_PRESSURE: 80,
            Metric.SYSTOLIC_PRESSURE: 121,
            Metric.PULSE: 62,
        },
        {Metric.BODY_TEMPERATURE: 37.12, Metric.SKIN_TEMPERATURE: 34.1},
    ]
    assert found.readings[0].date_time == MOMENT
    assert found.readings[0].day == date(2026, 1, 15)  # already tomorrow in Paris


async def test_what_may_be_of_someone_else_is_counted_and_left_out() -> None:
    mine, unsure = group(1, (1, 70, 0)), group(2, (1, 55, 0), attrib=1)
    found = await connector(withings(page(mine, unsure))).read("a", OLDEST, None)
    assert [reading.source_ref for reading in found.readings] == ["1"]
    assert found.skipped == 1
    weighing = await connector(withings(page(unsure))).last_weighing("a", OLDEST)
    assert weighing is None


async def test_objectives_old_and_impossible_values_are_left_out() -> None:
    groups = (
        group(1, (1, 60, 0), category=2),
        group(2, (1, 60, 0), date=1_000_000_000),
        group(3, (1, 9000, 0)),
        group(4, (12, 21, 0)),  # the temperature of a room
    )
    found = await connector(withings(page(*groups))).read("access", OLDEST, SINCE)
    assert (found.readings, found.skipped) == ([], 0)


async def test_reads_every_page_and_then_only_the_changes() -> None:
    seen: list[dict[str, str]] = []
    pages = (page(group(1, (1, 70, 0)), more=1, offset=7), page(group(2, (1, 71, 0))))
    found = await connector(withings(*pages, seen=seen)).read("a", OLDEST, None)
    assert len(found.readings) == 2
    assert "startdate" in seen[0] and "lastupdate" not in seen[0]
    assert seen[1]["offset"] == "7"
    seen.clear()
    await connector(withings(page(), seen=seen)).read("a", OLDEST, SINCE)
    assert seen[0]["lastupdate"] == str(int(SINCE.timestamp()))
    assert "startdate" not in seen[0]


@pytest.mark.parametrize(
    ("answer", "code"),
    [
        (httpx.Response(200, json={"status": 401}), "withings_access_expired"),
        (httpx.Response(200, json={"status": 601}), "withings_busy"),
        (httpx.Response(200, json={"status": 215}), "withings_unavailable"),
        (httpx.Response(200, json={"status": 0}), "withings_unavailable"),
        (httpx.Response(200, json=[]), "withings_unavailable"),
        (httpx.Response(200, text="<html>"), "withings_unavailable"),
        (httpx.Response(502), "withings_unavailable"),
        (httpx.Response(429), "withings_busy"),
    ],
)
async def test_failures_have_a_stable_code(answer: httpx.Response, code: str) -> None:
    with pytest.raises(DomainError) as raised:
        await connector(lambda _: answer).read("access", OLDEST, None)
    assert raised.value.code == code


async def test_a_refused_grant_is_not_an_outage() -> None:
    refused = connector(lambda _: httpx.Response(200, json={"status": 503}))
    with pytest.raises(DomainError) as raised:
        await refused.exchange("code", "")
    assert raised.value.code == "withings_connection_failed"
    with pytest.raises(DomainError) as raised:
        await refused.renew("old")
    assert raised.value.code == "withings_access_expired"


async def test_an_unexpected_measurement_is_an_outage() -> None:
    broken = page({"grpid": 1, "date": int(MOMENT.timestamp())})
    with pytest.raises(DomainError) as raised:
        await connector(withings(broken)).read("access", OLDEST, None)
    assert raised.value.code == "withings_unavailable"


async def test_revoking_is_signed_and_never_fails() -> None:
    seen: list[dict[str, str]] = []
    await connector(withings({"nonce": "n1"}, {}, seen=seen)).revoke("363", "refresh")
    assert [form["action"] for form in seen] == ["getnonce", "revoke"]
    assert (seen[1]["nonce"], seen[1]["userid"]) == ("n1", "363")
    assert len(seen[1]["signature"]) == 64
    assert "client_secret" not in seen[1]
    await connector(lambda _: httpx.Response(500)).revoke("363", "refresh")
