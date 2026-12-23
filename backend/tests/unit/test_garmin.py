"""Garmin connector against a fake HTTP server. Every value here is made up."""

# system imports
import asyncio
import base64
import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

# third-party imports
import pytest
import requests
from requests.adapters import BaseAdapter

# local imports
from app.adapters.outbound.trackers.garmin import GarminTracker, to_summary
from app.domain.errors import DomainError, InvalidState, Unavailable
from app.domain.records import DailyHeartRate, DailySteps, DailySummary

KEY = "test-key"
_CLAIMS = base64.urlsafe_b64encode(json.dumps({"exp": 4_000_000_000}).encode())
TOKEN = f"head.{_CLAIMS.decode().rstrip('=')}.sig"
DAY: dict[str, Any] = {
    "uuid": "private-id",
    "userProfilePk": 123456,
    "calendarDate": "2026-01-15",
    "source": "garmin",
    "movement": {"steps": {"goal": 9000, "value": 8000, "distanceInMeters": 6100.5}},
    "heartRate": {"minValue": 50, "maxValue": 140, "restingValue": 49},
    "stress": {"avgLevel": -1, "maxLevel": -2, "qualifier": "unknown"},
    "bodyBattery": {"maxValue": None, "activityEvents": [{"deviceId": 987}]},
    "pulseOx": "unexpected",
}


class FakeGarmin(BaseAdapter):
    """Answers like Garmin: a token for the key, then one day per date asked."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[str] = []
        self.token_status = self.data_status = 200
        self.body: Any = None
        self.failure: Exception | None = None

    def send(self, request: requests.PreparedRequest, **_: Any) -> requests.Response:
        if self.failure:
            raise self.failure
        assert request.url and request.url.startswith(
            "https://personal.connectapi.garmin.com/"
        )
        response = requests.Response()
        response.url, response.request = request.url, request
        if request.method == "POST":
            assert request.headers["Authorization"] == f"ApiKey {KEY}"
            response.status_code, text = self.token_status, TOKEN
        else:
            assert request.headers["Authorization"] == f"Bearer {TOKEN}"
            self.calls.append(request.url.partition("?")[2])
            response.status_code = self.data_status
            text = json.dumps({"data": [DAY]} if self.body is None else self.body)
        response.headers["Location"] = "https://evil.example/"
        response._content = text.encode()
        return response

    def close(self) -> None: ...

    def session(self) -> requests.Session:
        session = requests.Session()
        session.mount("https://", self)
        return session


@pytest.fixture
def garmin() -> FakeGarmin:
    return FakeGarmin()


async def fetch(garmin: FakeGarmin, days: int = 1) -> list[DailySummary]:
    end = date(2026, 1, 15)
    start = end - timedelta(days=days - 1)
    return await GarminTracker(garmin.session).daily_summaries(KEY, start, end)


def test_a_day_keeps_only_known_values_and_no_identifier() -> None:
    assert to_summary(DAY) == DailySummary(
        date=date(2026, 1, 15),
        source="garmin",
        steps=DailySteps(count=8000, distance_m=6100.5),
        # Below the minimum: Garmin computes them differently.
        heart_rate=DailyHeartRate(min_bpm=50, max_bpm=140, resting_bpm=49),
    )


@pytest.mark.parametrize(
    "day",
    [
        None,
        "text",
        {},
        {"calendarDate": "soon", "heartRate": {"restingValue": 50}},
        {"calendarDate": None},
        {"calendarDate": "2026-01-15"},
        {"calendarDate": "2026-01-15", "heartRate": {"restingValue": 0}},
        {"calendarDate": "2026-01-15", "heartRate": {"restingValue": True}},
    ],
)
def test_unusable_days_are_skipped(day: Any) -> None:
    assert to_summary(day) is None


async def test_a_year_is_asked_in_several_requests(garmin: FakeGarmin) -> None:
    await fetch(garmin, days=366)
    assert len(garmin.calls) == 5
    assert garmin.calls[0] == "startDate=2025-01-15&endDate=2025-04-14"
    assert garmin.calls[1].startswith("startDate=2025-04-15&")
    assert garmin.calls[-1].endswith("endDate=2026-01-15")


@pytest.mark.parametrize("step", ["token_status", "data_status"])
@pytest.mark.parametrize(
    ("status", "error", "code"),
    [
        (401, InvalidState, "garmin_key_refused"),
        (403, InvalidState, "garmin_key_refused"),
        (429, Unavailable, "garmin_busy"),
        (500, Unavailable, "garmin_unavailable"),
        (302, Unavailable, "garmin_unavailable"),  # redirects are not followed
    ],
)
async def test_refusals(
    garmin: FakeGarmin, step: str, status: int, error: type[DomainError], code: str
) -> None:
    setattr(garmin, step, status)
    with pytest.raises(error) as caught:
        await fetch(garmin)
    assert caught.value.code == code


@pytest.mark.parametrize("body", [[], {"data": "text"}, {"other": 1}, "text"])
async def test_an_unexpected_answer_is_an_outage(garmin: FakeGarmin, body: Any) -> None:
    garmin.body = body
    with pytest.raises(Unavailable):
        await fetch(garmin)


@pytest.mark.parametrize("failure", [requests.ConnectionError(), requests.Timeout()])
async def test_network_failures(garmin: FakeGarmin, failure: Exception) -> None:
    garmin.failure = failure
    with pytest.raises(Unavailable):
        await GarminTracker(garmin.session).check_key(KEY)


def test_the_token_is_not_written_to_disk(
    garmin: FakeGarmin, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    asyncio.run(GarminTracker(garmin.session).check_key(KEY))
    assert garmin.calls == []  # checking a key reads no data
    assert list(tmp_path.rglob("*")) == []
