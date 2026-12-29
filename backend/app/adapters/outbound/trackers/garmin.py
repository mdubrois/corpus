"""Garmin Connect, read with the user's own Personal API key.

Only what is listed here is kept. The profile and device ids, the feedback codes, the
owner of an activity, its places and the raw answers never leave this module. Only the
title of an activity can name a place.
"""

# system imports
import asyncio
import os
from collections.abc import Callable, Iterable, Iterator
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, timezone
from time import monotonic
from typing import Any

# third-party imports
import requests
from garmin_personal_api import (
    GarminPersonalApiClient,
    GarminPersonalApiError,
    HttpError,
    PersonalApiAuthenticator,
)

# local imports
from app.adapters.outbound.constants import (
    GARMIN_ACTIVITIES_PER_REQUEST,
    GARMIN_ACTIVITY_URL,
    GARMIN_DAYS_PER_REQUEST,
    GARMIN_NIGHTS_PER_REQUEST,
    GARMIN_SOURCE_ID,
    GARMIN_SYNC_SECONDS,
    GARMIN_TIMEOUT_SECONDS,
)
from app.domain.errors import InvalidInput, InvalidState, Unavailable
from app.domain.records import (
    MAX_NAME,
    Activity,
    DailyBodyBattery,
    DailyCalories,
    DailyFloors,
    DailyHeartRate,
    DailyIntensityMinutes,
    DailyRespiration,
    DailySleep,
    DailySpo2,
    DailySteps,
    DailyStress,
    DailySummary,
    DailyWeight,
    Sport,
)
from app.domain.tracker import TrackerData

_SPORTS = {
    Sport.RUNNING: "running street_running track_running trail_running "
    "treadmill_running indoor_running virtual_run ultra_run obstacle_run",
    Sport.WALKING: "walking casual_walking speed_walking indoor_walking",
    Sport.HIKING: "hiking rucking",
    Sport.CYCLING: "cycling road_biking mountain_biking gravel_cycling cyclocross "
    "downhill_biking indoor_cycling virtual_ride track_cycling recumbent_cycling bmx "
    "e_bike_fitness e_bike_mountain hand_cycling indoor_hand_cycling",
    Sport.SWIMMING: "swimming lap_swimming",
    Sport.OPEN_WATER_SWIMMING: "open_water_swimming",
    Sport.STRENGTH: "strength_training",
    Sport.YOGA: "yoga",
    Sport.PILATES: "pilates",
    Sport.CARDIO: "indoor_cardio hiit elliptical stair_climbing fitness_equipment "
    "jump_rope",
    Sport.ROWING: "rowing rowing_v2 indoor_rowing",
    Sport.CLIMBING: "rock_climbing indoor_climbing bouldering mountaineering",
    Sport.WINTER_SPORTS: "winter_sports resort_skiing resort_skiing_snowboarding_ws "
    "resort_snowboarding backcountry_skiing backcountry_skiing_snowboarding_ws "
    "backcountry_snowboarding cross_country_skiing_ws skate_skiing_ws skating_ws "
    "snow_shoe_ws",
    Sport.RACKET_SPORTS: "racket_sports tennis tennis_v2 badminton squash "
    "table_tennis padel paddelball pickleball platform_tennis racquetball",
    Sport.TEAM_SPORTS: "team_sports soccer basketball volleyball rugby "
    "american_football baseball softball cricket field_hockey ice_hockey lacrosse "
    "ultimate_disc",
    Sport.MARTIAL_ARTS: "boxing mixed_martial_arts",
    Sport.GOLF: "golf",
    Sport.BREATHWORK: "breathwork meditation",
    Sport.MULTISPORT: "multi_sport",
}
_SPORT_OF = {key: sport for sport, keys in _SPORTS.items() for key in keys.split()}
_SPORT_OF_PARENT = {1: Sport.RUNNING, 2: Sport.CYCLING, 26: Sport.SWIMMING}
"""For the variants that are not listed: the id of the type they belong to."""
_DAY = 86_400
_LONGEST = 30 * _DAY
"""Seconds of an activity: some last for days."""
_LAST_TIMESTAMP = 4_102_444_800_000
"""Year 2100, in milliseconds."""


class GarminTracker:
    id = GARMIN_SOURCE_ID

    def __init__(
        self, session_factory: Callable[[], requests.Session] = requests.Session
    ) -> None:
        self._session_factory = session_factory

    async def check_key(self, api_key: str) -> None:
        await asyncio.to_thread(self._call, api_key, None)

    async def read(self, api_key: str, start: date, end: date) -> TrackerData:
        # The library is synchronous: keep it off the event loop.
        return await asyncio.to_thread(self._call, api_key, (start, end))

    def _call(self, api_key: str, period: tuple[date, date] | None) -> TrackerData:
        """Exchange the key for a token, then read the data of the period, if any."""
        try:
            with self._session_factory() as session:
                session.max_redirects = 0  # the key only ever goes to Garmin
                token = PersonalApiAuthenticator(
                    session=session,
                    timeout=GARMIN_TIMEOUT_SECONDS,
                    # The library insists on saving the token, in clear, in a file.
                    bearer_token_cache_file=os.devnull,
                ).obtain_token(api_key, force_refresh=True)
                if period is None:
                    return TrackerData()
                client = GarminPersonalApiClient(
                    token.access_token, session=session, timeout=GARMIN_TIMEOUT_SECONDS
                )
                return _read(client, *period)
        except HttpError as error:
            # ``from None``: the message of the original error quotes Garmin's answer.
            raise _refusal(error.status_code) from None
        except (GarminPersonalApiError, requests.RequestException, ValueError):
            raise Unavailable("garmin_unavailable") from None


def _read(client: GarminPersonalApiClient, start: date, end: date) -> TrackerData:
    deadline = monotonic() + GARMIN_SYNC_SECONDS

    def ask(request: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        if monotonic() > deadline:
            raise Unavailable("garmin_unavailable")
        return request(*args, **kwargs)

    summaries: list[Any] = []
    weighings: list[Any] = []
    for first, last in _periods(start, end, GARMIN_DAYS_PER_REQUEST):
        summaries += _items(ask(client.get_daily_summaries, first, last), "data")
        answer = ask(client.get_weight_measurements, first, last)
        weighings += _items(answer, "dailyWeightSummaries")
    nights: list[Any] = []
    for first, last in _periods(start, end, GARMIN_NIGHTS_PER_REQUEST):
        nights += _items(ask(client.get_daily_sleep_summaries, first, last))
    activities: dict[str, Activity | None] = {}
    count = 0
    while True:
        page = _items(
            ask(
                client.search_activities,
                start=count,
                limit=GARMIN_ACTIVITIES_PER_REQUEST,
                start_date=start,
                end_date=end,
            )
        )
        # Until there is nothing new: Garmin may give less than what is asked.
        new = [item for item in page if _reference(item) not in activities]
        if not new:
            break
        activities |= {_reference(item): to_activity(item) for item in new}
        count += len(page)
    return TrackerData(
        days=to_days(summaries, nights, weighings),
        activities=[activity for activity in activities.values() if activity],
    )


def _periods(start: date, end: date, days: int) -> Iterator[tuple[date, date]]:
    while start <= end:
        last = min(start + timedelta(days=days - 1), end)
        yield start, last
        start = last + timedelta(days=1)


def _items(answer: Any, name: str | None = None) -> list[Any]:
    """The list of an answer. No content at all is a valid way to say nothing."""
    if answer is None:
        return []
    found = _section(answer, name) if name else answer
    if not isinstance(found, list):
        raise ValueError("unexpected answer")
    return found


def _refusal(status_code: int) -> InvalidState | Unavailable:
    if status_code in {401, 403}:
        return InvalidState("garmin_key_refused")
    return Unavailable("garmin_busy" if status_code == 429 else "garmin_unavailable")


def to_days(
    summaries: Iterable[Any], nights: Iterable[Any], weighings: Iterable[Any]
) -> list[DailySummary]:
    """One summary per date that has at least one usable value."""
    days = {day.date: day for item in summaries if (day := to_summary(item))}

    def day_of(day_date: date) -> DailySummary:
        empty = DailySummary(date=day_date, source=GARMIN_SOURCE_ID)
        return days.get(day_date, empty)

    for night in nights:
        day_date, sleep = _date(night, "calendarDate"), to_sleep(night)
        if day_date and sleep:
            days[day_date] = replace(day_of(day_date), sleep=sleep)
    for weighing in weighings:
        day_date, weight = _date(weighing, "summaryDate"), to_weight(weighing)
        if day_date and weight:
            days[day_date] = replace(day_of(day_date), weight=weight)
    return list(days.values())


def to_sleep(night: Any) -> DailySleep | None:
    """Convert one night of Garmin. None if it has no sleep, not even a nap."""
    nap = _integer(night, "napTimeSeconds", 1, _DAY)
    duration = _integer(night, "sleepTimeSeconds", 1, _DAY)
    if duration is None:
        return DailySleep(nap_s=nap) if nap else None
    scores = _section(night, "sleepScores")
    return DailySleep(
        start_time=_local_time(night, "sleepStartTimestamp"),
        end_time=_local_time(night, "sleepEndTimestamp"),
        duration_s=duration,
        deep_s=_integer(night, "deepSleepSeconds", 0, _DAY),
        light_s=_integer(night, "lightSleepSeconds", 0, _DAY),
        rem_s=_integer(night, "remSleepSeconds", 0, _DAY),
        awake_s=_integer(night, "awakeSleepSeconds", 0, _DAY),
        awake_count=_integer(night, "awakeCount", 0, 1000),
        nap_s=nap,
        score=_integer(_section(scores, "overall"), "value", 0, 100),
    )


def to_weight(day: Any) -> DailyWeight | None:
    """The last weighing of a day. Garmin gives grams."""
    grams = _number(_section(day, "latestWeight"), "weight", 1000, 500_000)
    return None if grams is None else DailyWeight(weight_kg=round(grams / 1000, 2))


def to_activity(item: Any) -> Activity | None:
    """Convert an activity. None if it has no id or no usable times."""
    start = _time(item, "startTimeGMT")
    local = _time(item, "startTimeLocal")
    if not _reference(item) or start is None:
        return None
    end = _time(item, "endTimeGMT")
    if end is None:
        length = _number(item, "elapsedDuration", 0, _LONGEST)
        if length is None:
            length = _number(item, "duration", 0, _LONGEST)
        if length is None:
            return None
        end = start + timedelta(seconds=round(length))
    zone = _offset(local - start if local else timedelta())
    zones = [
        _integer(item, f"hrTimeInZone_{number}", 0, _LONGEST) for number in range(1, 6)
    ]
    kind = _section(item, "activityType")
    try:
        return Activity(
            name="",  # the user's own
            sport=_SPORT_OF.get(
                str(_section(kind, "typeKey")),
                _SPORT_OF_PARENT.get(
                    _integer(kind, "parentTypeId", 0, 10_000) or 0, Sport.OTHER
                ),
            ),
            start_time=start.astimezone(zone),
            end_time=end.astimezone(zone),
            source=GARMIN_SOURCE_ID,
            source_ref=_reference(item),
            source_title=_title(item),
            source_url=_page(item),
            distance_m=_number(item, "distance", 0, 2_000_000),
            calories_kcal=_number(item, "calories", 0, 50_000),
            duration_s=_number(item, "duration", 0, _LONGEST),
            average_speed_mps=_number(item, "averageSpeed", 0, 200),
            max_speed_mps=_number(item, "maxSpeed", 0, 200),
            elevation_gain_m=_number(item, "elevationGain", 0, 50_000),
            average_heart_rate_bpm=_integer(item, "averageHR", 20, 250),
            max_heart_rate_bpm=_integer(item, "maxHR", 20, 250),
            heart_rate_zones_s=[seconds or 0 for seconds in zones]
            if any(zones)
            else None,
            vo2_max=_number(item, "vO2MaxValue", 1, 100),
            aerobic_effect=_number(item, "aerobicTrainingEffect", 0, 5),
            anaerobic_effect=_number(item, "anaerobicTrainingEffect", 0, 5),
            training_load=_number(item, "activityTrainingLoad", 0, 10_000),
            moderate_minutes=_integer(item, "moderateIntensityMinutes", 0, 10_000),
            vigorous_minutes=_integer(item, "vigorousIntensityMinutes", 0, 10_000),
            body_battery_change=_integer(item, "differenceBodyBattery", -100, 100),
        )
    except InvalidInput:  # it ends before it starts
        return None


def to_summary(day: Any) -> DailySummary | None:
    """Convert one day of Garmin. None if it has no date or no usable value."""
    day_date = _date(day, "calendarDate")
    if day_date is None:
        return None
    movement = _section(day, "movement")
    steps = _section(movement, "steps")
    calories = _section(day, "calories")
    heart = _section(day, "heartRate")
    intensity = _section(day, "intensityMinutes")
    stress = _section(day, "stress")
    battery = _section(day, "bodyBattery")
    respiration = _section(day, "respiration")
    spo2 = _section(day, "pulseOx")
    sections = {
        "steps": DailySteps(
            count=_integer(steps, "value", 0, 200_000),
            distance_m=_number(steps, "distanceInMeters", 0, 1_000_000),
        ),
        "floors": DailyFloors(
            ascended=_integer(_section(movement, "floorsAscended"), "value", 0, 5000),
            descended=_integer(_section(movement, "floorsDescended"), "value", 0, 5000),
        ),
        "calories": DailyCalories(
            resting_kcal=_integer(calories, "burnedResting", 0, 50_000),
            active_kcal=_integer(calories, "burnedActive", 0, 50_000),
        ),
        "heart_rate": DailyHeartRate(
            min_bpm=_integer(heart, "minValue", 20, 250),
            max_bpm=_integer(heart, "maxValue", 20, 250),
            resting_bpm=_integer(heart, "restingValue", 20, 250),
        ),
        "intensity_minutes": DailyIntensityMinutes(
            moderate=_integer(intensity, "moderate", 0, 1440),
            vigorous=_integer(intensity, "vigorous", 0, 1440),
        ),
        "stress": DailyStress(
            average=_integer(stress, "avgLevel", 0, 100),
            max=_integer(stress, "maxLevel", 0, 100),
        ),
        "body_battery": DailyBodyBattery(
            min=_integer(battery, "minValue", 0, 100),
            max=_integer(battery, "maxValue", 0, 100),
            charged=_integer(battery, "chargedValue", 0, 100),
            drained=_integer(battery, "drainedValue", 0, 100),
        ),
        "respiration": DailyRespiration(
            average=_integer(respiration, "avgValue", 1, 100),
            min=_integer(respiration, "minValue", 1, 100),
            max=_integer(respiration, "maxValue", 1, 100),
        ),
        "spo2": DailySpo2(
            average_pct=_integer(spo2, "avgValue", 1, 100),
            min_pct=_integer(spo2, "minValue", 1, 100),
        ),
    }
    known: dict[str, Any] = {
        name: section
        for name, section in sections.items()
        if section != type(section)()
    }
    return (
        DailySummary(date=day_date, source=GARMIN_SOURCE_ID, **known) if known else None
    )


def _section(parent: Any, name: str) -> Any:
    return parent.get(name) if isinstance(parent, dict) else None


def _reference(item: Any) -> str:
    """Id of an activity. Empty if it has none."""
    value = _section(item, "activityId")
    return str(value) if isinstance(value, int | str) else ""


def _title(item: Any) -> str:
    value = _section(item, "activityName")
    return " ".join(value.split())[:MAX_NAME] if isinstance(value, str) else ""


def _page(item: Any) -> str | None:
    """Page of an activity on the site of Garmin, where its id is a number."""
    reference = _reference(item)
    if not (reference.isascii() and reference.isdigit()):
        return None
    return f"{GARMIN_ACTIVITY_URL}/{reference}"


def _date(section: Any, name: str) -> date | None:
    try:
        return date.fromisoformat(_section(section, name))
    except (TypeError, ValueError):
        return None


def _time(section: Any, name: str) -> datetime | None:
    try:
        return datetime.fromisoformat(_section(section, name)).replace(tzinfo=UTC)
    except (TypeError, ValueError):
        return None


def _local_time(night: Any, name: str) -> datetime | None:
    """From two numbers of milliseconds, the real one and the one of the local clock."""
    moment = _number(night, f"{name}GMT", 0, _LAST_TIMESTAMP)
    if moment is None:
        return None
    local = _number(night, f"{name}Local", 0, _LAST_TIMESTAMP) or moment
    zone = _offset(timedelta(milliseconds=local - moment))
    return datetime.fromtimestamp(moment // 1000, UTC).astimezone(zone)


def _offset(difference: timedelta) -> timezone:
    """The time zone of a local clock, in whole minutes. UTC if it is impossible."""
    minutes = round(difference.total_seconds() / 60)
    return timezone(timedelta(minutes=minutes)) if abs(minutes) <= 14 * 60 else UTC


def _number(section: Any, name: str, low: float, high: float) -> float | None:
    """None if missing or impossible: Garmin says "not enough data" with a negative."""
    value = _section(section, name)
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return value if low <= value <= high else None


def _integer(section: Any, name: str, low: int, high: int) -> int | None:
    value = _number(section, name, low, high)
    return None if value is None else round(value)
