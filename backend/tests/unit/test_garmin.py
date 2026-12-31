"""Garmin connector against a fake HTTP server. Every value here is made up."""

# system imports
import asyncio
import base64
import json
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

# third-party imports
import pytest
import requests
from requests.adapters import BaseAdapter

# local imports
from app.adapters.outbound.trackers.garmin import (
    GarminTracker,
    to_activity,
    to_days,
    to_sleep,
    to_summary,
)
from app.domain.errors import DomainError, InvalidState, Unavailable
from app.domain.records import (
    Activity,
    DailyHeartRate,
    DailySleep,
    DailySteps,
    DailySummary,
    DailyWeight,
    Metric,
    Sport,
)
from app.domain.tracker import TrackerData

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


START_MS = 1_768_430_000_000  # 2026-01-14T22:33:20Z
HOUR_MS = 3_600_000
NIGHT: dict[str, Any] = {
    "id": START_MS,
    "userProfilePK": 123456,
    "calendarDate": "2026-01-15",
    "sleepTimeSeconds": 27_000,
    "napTimeSeconds": 0,
    "sleepStartTimestampGMT": START_MS,
    "sleepStartTimestampLocal": START_MS + HOUR_MS,
    "sleepEndTimestampGMT": START_MS + 8 * HOUR_MS,
    "sleepEndTimestampLocal": START_MS + 9 * HOUR_MS,
    "deepSleepSeconds": 5400,
    "lightSleepSeconds": 16_200,
    "remSleepSeconds": 5400,
    "awakeSleepSeconds": 1800,
    "awakeCount": 2,
    "sleepScoreFeedback": "POSITIVE_DEEP",
    "sleepScores": {"overall": {"value": 81, "qualifierKey": "GOOD"}},
    "sleepNeed": {"deviceId": 987},
}
WEIGHING: dict[str, Any] = {
    "summaryDate": "2026-01-15",
    "latestWeight": {"samplePk": 5, "weight": 70_500.0, "bmi": None},
}
RUN: dict[str, Any] = {
    "activityId": 555,
    "activityName": "Private Village Running",
    "locationName": "Private Village",
    "ownerFullName": "Private Name",
    "startLatitude": 45.5,
    "startTimeLocal": "2026-01-15 18:00:00",
    "startTimeGMT": "2026-01-15 17:00:00",
    "endTimeGMT": "2026-01-15 18:05:00",
    "activityType": {"typeId": 1, "typeKey": "running", "parentTypeId": 17},
    "duration": 3600.4,
    "distance": 10_000.0,
    "averageHR": 150.0,
    "vO2MaxValue": 50.0,
    "hrTimeInZone_1": 60.4,
    "hrTimeInZone_3": 3000.0,
    "differenceBodyBattery": -9,
}


class FakeGarmin(BaseAdapter):
    """Answers like Garmin: a token for the key, then the same data at each request. The
    list of activities has two per page, whatever the limit asked."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[str] = []
        self.token_status = self.data_status = 200
        self.body: Any = None
        """Answer to every request, in place of the usual ones."""
        self.activities: list[Any] = [RUN]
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
            self.calls.append(request.url)
            response.status_code = self.data_status
            body = self.answer(request.url) if self.body is None else self.body
            text = json.dumps(body)
        response.headers["Location"] = "https://evil.example/"
        response._content = text.encode()
        return response

    def answer(self, url: str) -> Any:
        if "/weight-service/" in url:
            return {"dailyWeightSummaries": [WEIGHING], "totalAverage": {}}
        if "/sleep-service/" in url:
            return [NIGHT]
        if "/activitylist-service/" in url:
            start = int(parse_qs(urlsplit(url).query)["start"][0])
            return self.activities[start : start + 2]
        return {"data": [DAY]}

    def asked(self, service: str) -> list[str]:
        """The query, or the end of the path, of the requests to a service."""
        urls = [urlsplit(url) for url in self.calls if f"/{service}/" in url]
        return [url.query for url in urls]

    def close(self) -> None: ...

    def session(self) -> requests.Session:
        session = requests.Session()
        session.mount("https://", self)
        return session


@pytest.fixture
def garmin() -> FakeGarmin:
    return FakeGarmin()


async def fetch(garmin: FakeGarmin, days: int = 1) -> TrackerData:
    end = date(2026, 1, 15)
    start = end - timedelta(days=days - 1)
    return await GarminTracker(garmin.session).read(KEY, start, end)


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
    days = garmin.asked("usersummary-service")
    assert len(days) == len(garmin.asked("weight-service")) == 5
    assert days[0] == "startDate=2025-01-15&endDate=2025-04-14"
    assert days[1].startswith("startDate=2025-04-15&")
    assert days[-1].endswith("endDate=2026-01-15")
    nights = garmin.asked("sleep-service")
    assert len(nights) == 14
    assert nights[0] == "startDate=2025-01-15&endDate=2025-02-11"
    assert nights[-1].endswith("endDate=2026-01-15")


async def test_a_day_has_its_night_and_its_weight(garmin: FakeGarmin) -> None:
    [day] = (await fetch(garmin)).days
    zone = timezone(timedelta(hours=1))
    assert day.steps == DailySteps(count=8000, distance_m=6100.5)
    assert day.weight == DailyWeight(weight_kg=70.5)
    assert day.sleep == DailySleep(
        start_time=datetime(2026, 1, 14, 23, 33, 20, tzinfo=zone),
        end_time=datetime(2026, 1, 15, 7, 33, 20, tzinfo=zone),
        duration_s=27_000,
        deep_s=5400,
        light_s=16_200,
        rem_s=5400,
        awake_s=1800,
        awake_count=2,
        score=81,
    )
    assert day.sleep.start_time and day.sleep.start_time.hour == 23
    assert day.metrics[Metric.SLEEP_HOURS] == 7.5
    assert day.metrics[Metric.AWAKE_MINUTES] == 30
    assert day.metrics[Metric.WEIGHT] == 70.5


def test_a_night_or_a_weight_is_enough_to_make_a_day() -> None:
    other = {**WEIGHING, "summaryDate": "2026-01-10"}
    days = to_days([], [NIGHT], [other])
    assert [(day.date.day, bool(day.sleep), bool(day.weight)) for day in days] == [
        (15, True, False),
        (10, False, True),
    ]


@pytest.mark.parametrize(
    "night", [None, "text", {}, {"sleepTimeSeconds": None}, {"sleepTimeSeconds": 0}]
)
def test_a_night_without_sleep_is_skipped(night: Any) -> None:
    assert to_sleep(night) is None


@pytest.mark.parametrize(
    "weighing",
    [None, {}, {"summaryDate": "2026-01-15"}, {**WEIGHING, "latestWeight": None}],
)
def test_unusable_weights_are_skipped(weighing: Any) -> None:
    assert to_days([], [], [weighing]) == []


def test_an_activity_keeps_its_title_but_no_place_nor_owner() -> None:
    zone = timezone(timedelta(hours=1))
    activity = to_activity(RUN)
    assert activity == Activity(
        name="",
        sport=Sport.RUNNING,
        start_time=datetime(2026, 1, 15, 18, tzinfo=zone),
        end_time=datetime(2026, 1, 15, 19, 5, tzinfo=zone),
        source="garmin",
        source_ref="555",
        source_title="Private Village Running",
        source_url="https://connect.garmin.com/app/activity/555",
        duration_s=3600.4,
        distance_m=10_000,
        average_heart_rate_bpm=150,
        vo2_max=50,
        heart_rate_zones_s=[60, 0, 3000, 0, 0],
        body_battery_change=-9,
    )
    assert activity.start_time.hour == 18  # the user's day
    assert "Private Name" not in repr(activity)
    assert "45.5" not in repr(activity)


@pytest.mark.parametrize("title", [None, 5, "  "])
def test_an_activity_can_have_no_title(title: Any) -> None:
    activity = to_activity({**RUN, "activityName": title})
    assert activity and activity.source_title == ""


def test_only_a_number_leads_to_a_page() -> None:
    activity = to_activity({**RUN, "activityId": "../evil"})
    assert activity and activity.source_url is None


@pytest.mark.parametrize(
    ("kind", "sport"),
    [
        ({"typeKey": "trail_running", "parentTypeId": 1}, Sport.RUNNING),
        ({"typeKey": "new_kind_of_bike", "parentTypeId": 2}, Sport.CYCLING),
        ({"typeKey": "open_water_swimming", "parentTypeId": 26}, "open_water_swimming"),
        ({"typeKey": "unknown", "parentTypeId": 17}, Sport.OTHER),
        (None, Sport.OTHER),
    ],
)
def test_every_sport_is_kept(kind: Any, sport: str) -> None:
    activity = to_activity({**RUN, "activityType": kind})
    assert activity and activity.sport == sport


@pytest.mark.parametrize(
    "change",
    [
        {"activityId": None},
        {"startTimeGMT": None},
        {"endTimeGMT": "2026-01-15 16:00:00"},
        {"endTimeGMT": None, "duration": None},
    ],
)
def test_unusable_activities_are_skipped(change: dict[str, Any]) -> None:
    assert to_activity({**RUN, **change}) is None


def test_an_activity_without_an_end_uses_its_duration() -> None:
    activity = to_activity({**RUN, "endTimeGMT": None, "startTimeLocal": None})
    assert activity
    assert activity.end_time == datetime(2026, 1, 15, 18, tzinfo=UTC)


async def test_activities_are_read_to_the_last_page(garmin: FakeGarmin) -> None:
    garmin.activities = [{**RUN, "activityId": number} for number in range(5)]
    found = (await fetch(garmin)).activities
    assert [activity.source_ref for activity in found] == ["0", "1", "2", "3", "4"]


async def test_a_sync_that_takes_too_long_stops(
    garmin: FakeGarmin, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.adapters.outbound.trackers.garmin.GARMIN_SYNC_SECONDS", -1)
    with pytest.raises(Unavailable):
        await fetch(garmin)
    assert garmin.calls == []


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


@pytest.mark.parametrize("body", [{"data": "text"}, {"other": 1}, "text"])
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
