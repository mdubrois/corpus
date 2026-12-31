"""Oura connector, against the shapes of its OpenAPI specification (1.44)."""

# system imports
import hashlib
from base64 import urlsafe_b64encode
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta, timezone
from itertools import pairwise
from typing import Any
from urllib.parse import parse_qs, urlsplit

# third-party imports
import httpx
import pytest

# local imports
from app.adapters.outbound.trackers.oura import OuraTracker
from app.application.ports.trackers import TrackerAttempt
from app.domain.errors import DomainError
from app.domain.records import (
    DailyBedtime,
    DailyCalories,
    DailyCardio,
    DailyHeartRate,
    DailyIntensityMinutes,
    DailyMovement,
    DailyProfile,
    DailyReadiness,
    DailyResilience,
    DailyRespiration,
    DailySpo2,
    DailySteps,
    DailyStress,
    DailyTag,
    Metric,
    Sport,
)
from app.domain.tracker import TrackerData

TODAY = datetime.now(UTC).date()
DAY = TODAY - timedelta(days=2)
OLDEST = TODAY - timedelta(days=20)
PARIS = timezone(timedelta(hours=2))
TOKEN = {"access_token": "access", "refresh_token": "next"}
PROFILE = {
    "id": "person-1",
    "age": 40,
    "weight": 70.5,
    "height": 1.75,
    "biological_sex": "female",
    "email": "marie.private@example.com",
}
Answer = Callable[[httpx.Request], httpx.Response]


def connector(answer: Answer) -> OuraTracker:
    return OuraTracker(
        client_id="id",
        client_secret="made-up",
        redirect_uri="http://localhost:5173/oura",
        transport=httpx.MockTransport(answer),
    )


def oura(
    data: dict[str, Any] | None = None,
    *,
    refused: frozenset[str] = frozenset(),
    seen: list[httpx.Request] | None = None,
) -> Answer:
    """An account that has ``data``, by the name of what is asked."""

    def answer(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        name = request.url.path.rsplit("/", 1)[-1]
        if name in refused:
            return httpx.Response(403)
        if name == "token":
            return httpx.Response(200, json=TOKEN)
        if name == "personal_info":
            return httpx.Response(200, json=PROFILE)
        return httpx.Response(200, json={"data": (data or {}).get(name, [])})

    return answer


async def read(data: dict[str, Any], **options: Any) -> TrackerData:
    return await connector(oura(data, **options)).read("access", OLDEST, None)


def at(hour: int, minute: int = 0, day: date = DAY) -> str:
    return datetime(
        day.year, day.month, day.day, hour, minute, tzinfo=PARIS
    ).isoformat()


def night(**more: Any) -> dict[str, Any]:
    return {
        "id": "night",
        "day": DAY.isoformat(),
        "type": "long_sleep",
        "bedtime_start": at(0, 10),
        "bedtime_end": at(7, 40),
        "total_sleep_duration": 25_200,
        "deep_sleep_duration": 5400,
        "light_sleep_duration": 14_400,
        "rem_sleep_duration": 5400,
        "awake_time": 1800,
        "efficiency": 93,
        "latency": 600,
        "average_heart_rate": 54.6,
        "lowest_heart_rate": 48,
        "average_hrv": 62,
        "average_breath": 14.4,
        "restless_periods": 12,
        **more,
    }


def of_day(**values: Any) -> list[dict[str, Any]]:
    return [{"id": "x", "day": DAY.isoformat(), **values}]


# ---------------------------------------------------------------- access


def test_asks_for_no_email_and_proves_who_started() -> None:
    url = connector(oura()).authorization_url(TrackerAttempt("abc", "owner", "secret"))
    query = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    assert url.startswith("https://cloud.ouraring.com/oauth/authorize?")
    assert "email" not in query["scope"].split()
    assert query["state"] == "abc"
    digest = hashlib.sha256(b"secret").digest()
    expected = urlsafe_b64encode(digest).decode().rstrip("=")
    assert query["code_challenge"] == expected
    assert "secret" not in url


async def test_the_profile_says_who_gave_the_access() -> None:
    seen: list[httpx.Request] = []
    access = await connector(oura(seen=seen)).exchange("code", "verifier")
    assert (access.user_id, access.refresh_token) == ("person-1", "next")
    assert "next" not in repr(access)
    form = parse_qs(seen[0].content.decode())
    assert form["code_verifier"] == ["verifier"]
    assert all(request.headers["User-Agent"] == "Corpus/1.0" for request in seen)


async def test_without_the_profile_the_access_is_incomplete() -> None:
    source = connector(oura(refused=frozenset({"personal_info"})))
    with pytest.raises(DomainError) as raised:
        await source.exchange("code", "verifier")
    assert raised.value.code == "oura_access_incomplete"


async def test_a_refusal_is_explained_in_the_log_without_personal_data(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth/token":
            given = "extapi:daily extapi:heartrate"
            return httpx.Response(200, json={**TOKEN, "scope": given})
        return httpx.Response(403, json={"detail": "Marie: subscription expired"})

    with pytest.raises(DomainError):
        await connector(answer).exchange("code", "verifier")
    assert "scopes: personal workout tag" in caplog.text
    assert "personal_info: subscription" in caplog.text
    assert "Marie" not in caplog.text


async def test_a_refused_grant_is_not_an_outage() -> None:
    refused = connector(lambda _: httpx.Response(400, json={"error": "invalid"}))
    with pytest.raises(DomainError) as raised:
        await refused.exchange("code", "verifier")
    assert raised.value.code == "oura_connection_failed"
    with pytest.raises(DomainError) as raised:
        await refused.renew("old")
    assert raised.value.code == "oura_access_expired"


async def test_revoking_uses_a_last_access_token_and_never_fails() -> None:
    seen: list[httpx.Request] = []
    await connector(oura(seen=seen)).revoke("person-1", "last")
    assert parse_qs(seen[0].content.decode())["refresh_token"] == ["last"]
    assert (seen[1].method, seen[1].url.path) == ("POST", "/oauth/revoke")
    assert seen[1].url.params["access_token"] == "access"
    await connector(lambda _: httpx.Response(500)).revoke("person-1", "last")


# ---------------------------------------------------------------- what is asked


async def test_the_ring_itself_is_never_asked() -> None:
    seen: list[httpx.Request] = []
    await read({}, seen=seen)
    asked = {request.url.path.rsplit("/", 1)[-1] for request in seen}
    assert asked == {
        *("daily_sleep", "sleep", "sleep_time"),
        *("daily_readiness", "daily_resilience", "daily_stress"),
        *("daily_activity", "workout"),
        *("heartrate", "vO2_max", "daily_cardiovascular_age"),
        "daily_spo2",
        *("personal_info", "session", "enhanced_tag", "rest_mode_period"),
    }


async def test_only_the_last_days_are_asked_again() -> None:
    seen: list[httpx.Request] = []
    since = datetime.now(UTC) - timedelta(days=1)
    await connector(oura(seen=seen)).read("access", OLDEST, since)
    params = seen[0].url.params
    assert params["start_date"] == (since.date() - timedelta(days=7)).isoformat()
    # Oura leaves the last day out, and the user's day can be one ahead of UTC.
    assert params["end_date"] == (TODAY + timedelta(days=2)).isoformat()


async def test_the_heart_rate_is_asked_thirty_days_at_a_time() -> None:
    seen: list[httpx.Request] = []
    await connector(oura(seen=seen)).read("a", TODAY - timedelta(days=365), None)
    periods = [
        [
            datetime.fromisoformat(request.url.params[name])
            for name in ("start_datetime", "end_datetime")
        ]
        for request in seen
        if request.url.path.endswith("heartrate")
    ]
    assert len(periods) == 13
    assert all(end - start <= timedelta(days=30) for start, end in periods)
    assert all(a[1] == b[0] for a, b in pairwise(periods))


async def test_reads_every_page() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        if not request.url.path.endswith("/daily_readiness"):
            return oura()(request)
        second = request.url.params.get("next_token") == "two"
        day = DAY if second else DAY - timedelta(days=1)
        item = {"day": day.isoformat(), "score": 80}
        more = {} if second else {"next_token": "two"}
        return httpx.Response(200, json={"data": [item], **more})

    found = await connector(answer).read("access", OLDEST, None)
    assert [day.date for day in found.days] == [DAY - timedelta(days=1), DAY]


# ---------------------------------------------------------------- conversion


async def test_a_night_with_its_naps() -> None:
    nap = night(id="nap", type="sleep", total_sleep_duration=1200)
    rest = night(id="rest", type="rest", total_sleep_duration=999)
    deleted = night(id="deleted", type="deleted", total_sleep_duration=90_000)
    found = await read(
        {"sleep": [nap, night(), rest, deleted], "daily_sleep": of_day(score=81)}
    )
    [day] = found.days
    assert day.sleep is not None
    assert (day.sleep.duration_s, day.sleep.nap_s, day.sleep.score) == (
        25_200,
        1200,
        81,
    )
    assert day.sleep.start_time == datetime.fromisoformat(at(0, 10))
    assert day.respiration == DailyRespiration(average=14)
    assert day.heart_rate == DailyHeartRate(resting_bpm=48)
    assert day.metrics == {
        Metric.SLEEP_HOURS: 7,
        Metric.DEEP_SLEEP_HOURS: 1.5,
        Metric.REM_SLEEP_HOURS: 1.5,
        Metric.AWAKE_MINUTES: 30,
        Metric.SLEEP_SCORE: 81,
        Metric.SLEEP_EFFICIENCY: 93,
        Metric.SLEEP_LATENCY: 10,
        Metric.SLEEPING_HEART_RATE: 55,
        Metric.HRV: 62,
        Metric.RESPIRATION: 14,
        Metric.RESTING_HEART_RATE: 48,
    }


async def test_every_section_of_a_day() -> None:
    found = await read(
        {
            "sleep_time": of_day(
                recommendation="earlier_bedtime",
                optimal_bedtime={
                    "day_tz": 7200,
                    "start_offset": -3600,
                    "end_offset": 0,
                },
            ),
            "daily_readiness": of_day(
                score=77, temperature_deviation=-0.234, temperature_trend_deviation=0.1
            ),
            "daily_resilience": of_day(level="solid"),
            "daily_stress": of_day(
                stress_high=3600, recovery_high=1800, day_summary="normal"
            ),
            "daily_activity": of_day(
                score=88,
                steps=9000,
                active_calories=450,
                total_calories=2300,
                medium_activity_time=1800,
                high_activity_time=600,
                sedentary_time=30_000,
                equivalent_walking_distance=9999,
                timestamp=at(4),
            ),
            "vO2_max": of_day(vo2_max=44),
            "daily_cardiovascular_age": of_day(
                vascular_age=38, pulse_wave_velocity=6.8
            ),
            "daily_spo2": of_day(
                spo2_percentage={"average": 97.4}, breathing_disturbance_index=3
            ),
        }
    )
    [day] = found.days
    assert (day.date, day.source) == (DAY, "oura")
    assert day.bedtime == DailyBedtime(
        advice="earlier_bedtime", earliest_s=-3600, latest_s=0
    )
    assert day.readiness == DailyReadiness(
        score=77, temperature_deviation_c=-0.23, temperature_trend_c=0.1
    )
    assert day.resilience == DailyResilience(level="solid")
    assert day.stress == DailyStress(high_s=3600, recovery_s=1800, level="normal")
    assert day.movement == DailyMovement(score=88, sedentary_s=30_000)
    assert day.steps == DailySteps(count=9000)  # no distance: it is not the one walked
    assert day.calories == DailyCalories(active_kcal=450, resting_kcal=1850)
    assert day.intensity_minutes == DailyIntensityMinutes(moderate=30, vigorous=10)
    assert day.cardio == DailyCardio(
        vo2_max=44, vascular_age=38, pulse_wave_velocity_mps=6.8
    )
    assert day.spo2 == DailySpo2(average_pct=97, breathing_disturbance_index=3)
    assert day.profile == DailyProfile(
        age=40, height_cm=175, weight_kg=70.5, biological_sex="female"
    )
    assert "marie" not in repr(found)
    # A weight that was typed is no weighing.
    assert Metric.WEIGHT not in day.metrics and Metric.HEIGHT not in day.metrics


async def test_the_heart_rate_is_summed_up_per_local_day() -> None:
    late = datetime(DAY.year, DAY.month, DAY.day, 22, 30, tzinfo=UTC)
    samples = [
        {"timestamp": (late - timedelta(hours=hours)).isoformat(), "bpm": bpm}
        for hours, bpm in ((0, 50), (2, 150), (5, 60), (6, 0))
    ]
    found = await read(
        {"daily_activity": of_day(timestamp=at(4)), "heartrate": samples}
    )
    rates = {day.date: day.heart_rate for day in found.days}
    assert rates == {
        DAY: DailyHeartRate(min_bpm=60, max_bpm=150),
        # 22:30 in UTC is already the next day in Paris.
        DAY + timedelta(days=1): DailyHeartRate(min_bpm=50, max_bpm=50),
    }


async def test_tags_and_rest_mode() -> None:
    tags = [
        {"start_day": DAY.isoformat(), "tag_type_code": "tag_generic_coffee"},
        {
            "start_day": DAY.isoformat(),
            "tag_type_code": "custom",
            "custom_name": "Kiné",
            "comment": "  dos\nmieux ",
            "start_time": at(18),
        },
        {"start_day": DAY.isoformat()},
    ]
    rest = [{"start_day": DAY.isoformat(), "end_day": None, "episodes": []}]
    before = {"day": (DAY - timedelta(days=1)).isoformat(), "score": 70}
    found = await read(
        {"enhanced_tag": tags, "rest_mode_period": rest, "daily_readiness": [before]}
    )
    first, second = found.days
    assert (first.rest_mode, second.rest_mode) == (False, True)
    assert second.tags == [
        DailyTag(name="", code="tag_generic_coffee"),
        DailyTag(
            name="Kiné", comment="dos mieux", start_time=datetime.fromisoformat(at(18))
        ),
    ]


async def test_workouts_and_sessions_are_activities() -> None:
    times = {"start_datetime": at(18), "end_datetime": at(19)}
    found = await read(
        {
            "workout": [
                *of_day(activity="running", distance=9500.0, calories=600, **times),
                *of_day(activity="houseWork", label=None, **times),
                *of_day(activity="cycling", label="Vélotaf", **times),
                *of_day(activity="running"),  # no times
            ],
            "session": of_day(
                type="meditation",
                mood="good",
                heart_rate={"items": [60, None, 70]},
                heart_rate_variability=None,
                **times,
            ),
        }
    )
    assert [(a.sport, a.source_title) for a in found.activities] == [
        (Sport.RUNNING, ""),
        (Sport.OTHER, "Housework"),
        (Sport.CYCLING, "Vélotaf"),
        (Sport.BREATHWORK, "Meditation"),
    ]
    run, *_, session = found.activities
    assert (run.distance_m, run.calories_kcal, run.source_ref) == (
        9500,
        600,
        "workout:x",
    )
    assert (session.average_heart_rate_bpm, session.mood) == (65, "good")


async def test_impossible_values_and_other_days_are_left_out() -> None:
    old = (OLDEST - timedelta(days=1)).isoformat()
    found = await read(
        {
            "daily_readiness": [
                {"day": old, "score": 70},
                *of_day(score=700, temperature_deviation=None),
            ],
            "daily_resilience": of_day(level="unheard_of"),
            "daily_stress": of_day(stress_high=-1),
        }
    )
    assert found.days == []


# ---------------------------------------------------------------- failures


async def test_what_the_user_does_not_share_is_left_out() -> None:
    data = {"daily_readiness": of_day(score=77), "workout": of_day()}
    hidden = frozenset({"heartrate", "daily_spo2", "workout", "personal_info"})
    [day] = (await read(data, refused=hidden)).days
    assert day.readiness == DailyReadiness(score=77)
    assert day.profile is None


@pytest.mark.parametrize(
    ("answer", "code"),
    [
        (httpx.Response(401), "oura_access_expired"),
        (httpx.Response(403), "oura_access_incomplete"),
        (httpx.Response(429), "oura_busy"),
        (httpx.Response(400), "oura_unavailable"),
        (httpx.Response(502), "oura_unavailable"),
        (httpx.Response(200, text="<html>"), "oura_unavailable"),
        (httpx.Response(200, json=[]), "oura_unavailable"),
        (httpx.Response(200, json={}), "oura_unavailable"),
        (httpx.Response(200, json={"data": ["odd"]}), "oura_unavailable"),
    ],
)
async def test_failures_have_a_stable_code(answer: httpx.Response, code: str) -> None:
    with pytest.raises(DomainError) as raised:
        await connector(lambda _: answer).read("access", OLDEST, None)
    assert raised.value.code == code
