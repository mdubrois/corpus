"""Oura, read with an access that the user gives there.

Only what is listed here is kept. The samples taken every few minutes are summed up per
day, and the raw answers, the ids and the email address never leave this module. Neither
the model of the ring nor its battery is asked.
"""

# system imports
import hashlib
import logging
from base64 import urlsafe_b64encode
from collections import defaultdict
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from time import monotonic
from typing import Any, get_args
from urllib.parse import urlencode

# third-party imports
import httpx

# local imports
from app.adapters.outbound.constants import (
    OURA_API_URL,
    OURA_AUTHORIZE_URL,
    OURA_DATA_PATH,
    OURA_HEART_RATE_DAYS,
    OURA_MAX_PAGES,
    OURA_SCOPE,
    OURA_SOURCE_ID,
    OURA_SYNC_SECONDS,
    OURA_TIMEOUT_SECONDS,
    OURA_USER_AGENT,
)
from app.application.ports.trackers import TrackerAccess, TrackerAttempt
from app.domain.errors import InvalidInput, InvalidState, Unavailable
from app.domain.records import (
    MAX_NAME,
    MAX_TEXT,
    Activity,
    BedtimeAdvice,
    BiologicalSex,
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
    DailySleep,
    DailySpo2,
    DailySteps,
    DailyStress,
    DailySummary,
    DailyTag,
    Mood,
    ResilienceLevel,
    Sport,
    StressLevel,
)
from app.domain.tracker import OVERLAP, TrackerData, Weighing

logger = logging.getLogger(__name__)

_DAILY = (
    "daily_sleep",
    "sleep",
    "sleep_time",
    "daily_readiness",
    "daily_resilience",
    "daily_stress",
    "daily_activity",
    "workout",
    "vO2_max",
    "daily_cardiovascular_age",
    "daily_spo2",
    "session",
    "enhanced_tag",
    "rest_mode_period",
)
"""Everything asked by day. The heart rate is asked by time, and the profile once."""
_SPORTS = {
    Sport.RUNNING: "running trail_running treadmill_running indoor_running",
    Sport.WALKING: "walking nordic_walking indoor_walking",
    Sport.HIKING: "hiking",
    Sport.CYCLING: "cycling mountain_biking indoor_cycling spinning road_biking",
    Sport.SWIMMING: "swimming",
    Sport.OPEN_WATER_SWIMMING: "open_water_swimming",
    Sport.STRENGTH: "strength_training weightlifting core_exercise functional_training "
    "bodyweight_exercises crossfit",
    Sport.YOGA: "yoga",
    Sport.PILATES: "pilates",
    Sport.CARDIO: "hiit cardio cardio_training cross_training elliptical "
    "stair_exercise jump_rope aerobics",
    Sport.ROWING: "rowing indoor_rowing",
    Sport.CLIMBING: "climbing rock_climbing indoor_climbing bouldering",
    Sport.WINTER_SPORTS: "cross_country_skiing downhill_skiing skiing snowboarding "
    "ice_skating",
    Sport.RACKET_SPORTS: "tennis badminton squash table_tennis padel pickleball",
    Sport.TEAM_SPORTS: "soccer football basketball volleyball handball rugby baseball "
    "american_football hockey ice_hockey floorball",
    Sport.MARTIAL_ARTS: "martial_arts boxing kickboxing",
    Sport.GOLF: "golf",
    Sport.BREATHWORK: "breathing meditation",
}
_SPORT_OF = {key: sport for sport, keys in _SPORTS.items() for key in keys.split()}
_DAY = 86_400
_REASONS = (*OURA_SCOPE.split(), "scope", "subscription", "membership", "user-agent")
"""The only words of a refusal that are logged: the rest could be personal."""

_Item = dict[str, Any]


class _Refused(Exception):
    """Oura does not accept the code or the token."""


class _NotShared(Exception):
    """The user did not give access to this data, or has no Oura membership."""


class OuraTracker:
    id = OURA_SOURCE_ID
    is_shared = False

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        data_path: str = OURA_DATA_PATH,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri
        self._data_path = data_path
        self._transport = transport

    def _http(self, access_token: str | None = None) -> httpx.AsyncClient:
        headers = {"User-Agent": OURA_USER_AGENT}
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        return httpx.AsyncClient(
            base_url=OURA_API_URL,
            headers=headers,
            timeout=OURA_TIMEOUT_SECONDS,
            transport=self._transport,
        )

    # ------------------------------------------------------------ access

    def authorization_url(self, attempt: TrackerAttempt) -> str:
        digest = hashlib.sha256(attempt.code_verifier.encode()).digest()
        query = {
            "response_type": "code",
            "client_id": self._client_id,
            "scope": OURA_SCOPE,
            "redirect_uri": self._redirect_uri,
            "state": attempt.state,
            "code_challenge": urlsafe_b64encode(digest).decode().rstrip("="),
            "code_challenge_method": "S256",
        }
        return f"{OURA_AUTHORIZE_URL}?{urlencode(query)}"

    async def exchange(self, code: str, code_verifier: str) -> TrackerAccess:
        try:
            access = await self._token(
                grant_type="authorization_code",
                code=code,
                redirect_uri=self._redirect_uri,
                code_verifier=code_verifier,
            )
            async with self._http(access.access_token) as client:
                profile = await _call(client, "GET", f"{self._data_path}/personal_info")
        except _Refused:
            raise InvalidState("oura_connection_failed") from None
        except _NotShared:
            raise InvalidState("oura_access_incomplete") from None
        if not profile.get("id"):
            raise Unavailable("oura_unavailable")
        return replace(access, user_id=str(profile["id"]))

    async def renew(self, refresh_token: str) -> TrackerAccess:
        try:
            return await self._token(
                grant_type="refresh_token", refresh_token=refresh_token
            )
        except (_Refused, _NotShared):
            raise InvalidState("oura_access_expired") from None

    async def _token(self, **grant: str) -> TrackerAccess:
        """An access without its person, whom Oura does not name here."""
        form = {
            **grant,
            "client_id": self._client_id,
            "client_secret": self._client_secret,
        }
        async with self._http() as client:
            body = await _call(
                client, "POST", "/oauth/token", refusals={400, 401}, data=form
            )
        _log_missing_scopes(body.get("scope"))
        try:
            return TrackerAccess(
                user_id="",
                access_token=str(body["access_token"]),
                refresh_token=str(body["refresh_token"]),
            )
        except KeyError:
            raise Unavailable("oura_unavailable") from None

    async def revoke(self, user_id: str, refresh_token: str) -> None:
        """Oura only revokes an access token, so a last one is asked for."""
        try:
            access = await self.renew(refresh_token)
            async with self._http() as client:
                response = await client.post(
                    "/oauth/revoke", params={"access_token": access.access_token}
                )
            revoked = response.is_success
        except (InvalidState, Unavailable, httpx.HTTPError):
            revoked = False
        if not revoked:
            logger.warning("oura revocation failed")

    # ------------------------------------------------------------ data

    async def last_weighing(self, access_token: str, oldest: date) -> Weighing | None:
        """Never needed: an account is of one person."""
        return None

    async def read(
        self, access_token: str, oldest: date, updated_since: datetime | None
    ) -> TrackerData:
        """Oura does not say what changed: the last days are asked again."""
        now = datetime.now(UTC)
        start = max(oldest, updated_since.date() - OVERLAP) if updated_since else oldest
        # The user's day can be one ahead of UTC.
        end = now.date() + timedelta(days=1)
        reader = _Reader(self._data_path, monotonic() + OURA_SYNC_SECONDS)
        async with self._http(access_token) as client:
            try:
                found = await reader.read(client, start, end, now)
            except _Refused:
                raise InvalidState("oura_access_expired") from None
        try:
            return _to_data(found, start, end)
        except (AttributeError, KeyError, TypeError, ValueError):
            logger.error("oura sent unexpected data")
            raise Unavailable("oura_unavailable") from None


@dataclass
class _Found:
    """Answers of Oura, by the name of what was asked."""

    items: dict[str, list[_Item]] = field(default_factory=dict)
    profile: _Item = field(default_factory=dict)


class _Reader:
    """One sync, within a limited time."""

    def __init__(self, data_path: str, deadline: float) -> None:
        self._data_path = data_path
        self._deadline = deadline

    async def read(
        self, client: httpx.AsyncClient, start: date, end: date, now: datetime
    ) -> _Found:
        """What the user shares. The user can leave out some of it at Oura."""
        found = _Found()
        refused = 0
        # The last day is not included in the answers.
        period = {
            "start_date": start.isoformat(),
            "end_date": (end + timedelta(days=1)).isoformat(),
        }
        for name in _DAILY:
            try:
                found.items[name] = await self._pages(client, name, period)
            except _NotShared:
                refused += 1
        if refused == len(_DAILY):
            raise InvalidState("oura_access_incomplete")
        with suppress(_NotShared):
            found.items["heartrate"] = [
                item
                for times in _heart_rate_periods(start, now)
                for item in await self._pages(client, "heartrate", times)
            ]
        with suppress(_NotShared):
            found.profile = await self._ask(client, "personal_info", {})
        return found

    async def _pages(
        self, client: httpx.AsyncClient, name: str, query: dict[str, str]
    ) -> list[_Item]:
        items: list[_Item] = []
        for _ in range(OURA_MAX_PAGES):
            body = await self._ask(client, name, query)
            page = body.get("data")
            if not isinstance(page, list) or not all(
                isinstance(item, dict) for item in page
            ):
                logger.error("oura sent an answer without data")
                raise Unavailable("oura_unavailable")
            items += page
            if not body.get("next_token"):
                return items
            query = {**query, "next_token": str(body["next_token"])}
        logger.error("oura has too much data")
        raise Unavailable("oura_unavailable")

    async def _ask(
        self, client: httpx.AsyncClient, name: str, query: dict[str, str]
    ) -> _Item:
        if monotonic() > self._deadline:
            raise Unavailable("oura_unavailable")
        return await _call(client, "GET", f"{self._data_path}/{name}", params=query)


def _log_missing_scopes(granted: object) -> None:
    """Oura may name the scopes "extapi:daily", or not say which ones it gave."""
    if not isinstance(granted, str) or not granted:
        return
    given = {scope.removeprefix("extapi:") for scope in granted.split()}
    if missing := [scope for scope in OURA_SCOPE.split() if scope not in given]:
        logger.warning("oura did not give the scopes: %s", " ".join(missing))


async def _call(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    *,
    refusals: frozenset[int] | set[int] = frozenset({401}),
    **content: Any,
) -> _Item:
    """The body of an answer. Only the status is logged: the rest could be personal."""
    try:
        response = await client.request(method, path, **content)
        body = response.json() if response.is_success else None
    except (httpx.HTTPError, ValueError):
        logger.error("oura unreachable")
        raise Unavailable("oura_unavailable") from None
    if isinstance(body, dict):
        return body
    if response.status_code in refusals:
        raise _Refused
    if response.status_code == httpx.codes.FORBIDDEN:
        text = response.text.lower()
        reasons = [word for word in _REASONS if word in text]
        logger.warning("oura refused %s: %s", path, " ".join(reasons) or "no reason")
        raise _NotShared
    if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
        raise Unavailable("oura_busy")
    logger.error("oura failed with %s", response.status_code)
    raise Unavailable("oura_unavailable")


def _heart_rate_periods(start: date, now: datetime) -> Iterator[dict[str, str]]:
    """From the day before: it is already the first day in some time zones."""
    first = datetime.combine(start, time.min, UTC) - timedelta(days=1)
    while first < now:
        last = min(first + timedelta(days=OURA_HEART_RATE_DAYS), now)
        yield {
            "start_datetime": first.isoformat(timespec="seconds"),
            "end_datetime": last.isoformat(timespec="seconds"),
        }
        first = last


# ---------------------------------------------------------------- conversion


def _to_data(found: _Found, start: date, end: date) -> TrackerData:
    """One summary per day that has at least one usable value, and the activities."""
    sections: dict[date, dict[str, Any]] = defaultdict(dict)

    def items(name: str, day_field: str = "day") -> Iterator[tuple[date, _Item]]:
        for item in found.items.get(name, []):
            day = _date(item, day_field)
            if day and start <= day <= end:
                yield day, item

    def put(day: date, name: str, section: Any) -> None:
        if section != type(section)():
            sections[day][name] = section

    scores = {day: _integer(i, "score", 0, 100) for day, i in items("daily_sleep")}
    nights: dict[date, list[_Item]] = defaultdict(list)
    for day, item in items("sleep"):
        nights[day].append(item)
    for day in scores.keys() | nights.keys():
        sleep, breaths, lowest = _to_night(nights[day])
        put(day, "sleep", replace(sleep, score=scores.get(day)))
        put(day, "respiration", DailyRespiration(average=breaths))
        put(day, "heart_rate", DailyHeartRate(resting_bpm=lowest))
    for day, item in items("sleep_time"):
        window = item.get("optimal_bedtime")
        put(
            day,
            "bedtime",
            DailyBedtime(
                advice=_one_of(BedtimeAdvice, item, "recommendation"),
                earliest_s=_integer(window, "start_offset", -_DAY, _DAY),
                latest_s=_integer(window, "end_offset", -_DAY, _DAY),
            ),
        )
    for day, item in items("daily_readiness"):
        put(
            day,
            "readiness",
            DailyReadiness(
                score=_integer(item, "score", 0, 100),
                temperature_deviation_c=_decimal(item, "temperature_deviation"),
                temperature_trend_c=_decimal(item, "temperature_trend_deviation"),
            ),
        )
    for day, item in items("daily_resilience"):
        level = _one_of(ResilienceLevel, item, "level")
        put(day, "resilience", DailyResilience(level=level))
    for day, item in items("daily_stress"):
        put(
            day,
            "stress",
            DailyStress(
                high_s=_integer(item, "stress_high", 0, _DAY),
                recovery_s=_integer(item, "recovery_high", 0, _DAY),
                level=_one_of(StressLevel, item, "day_summary"),
            ),
        )
    zones: dict[date, tzinfo] = {}
    for day, item in items("daily_activity"):
        moment = _time(item, "timestamp")
        if moment and moment.tzinfo:
            zones[day] = moment.tzinfo
        for name, section in _to_movement(item).items():
            put(day, name, section)
    ages = dict(items("daily_cardiovascular_age"))
    fitness = dict(items("vO2_max"))
    for day in ages.keys() | fitness.keys():
        put(
            day,
            "cardio",
            DailyCardio(
                vo2_max=_number(fitness.get(day), "vo2_max", 1, 100),
                vascular_age=_integer(ages.get(day), "vascular_age", 1, 150),
                pulse_wave_velocity_mps=_number(
                    ages.get(day), "pulse_wave_velocity", 1, 50
                ),
            ),
        )
    for day, item in items("daily_spo2"):
        put(
            day,
            "spo2",
            DailySpo2(
                average_pct=_integer(item.get("spo2_percentage"), "average", 1, 100),
                breathing_disturbance_index=_integer(
                    item, "breathing_disturbance_index", 0, 100
                ),
            ),
        )
    rates = _heart_rates(found.items.get("heartrate", []), zones)
    for day, values in rates.items():
        if start <= day <= end:
            resting = sections[day].get("heart_rate", DailyHeartRate())
            put(
                day,
                "heart_rate",
                replace(resting, min_bpm=min(values), max_bpm=max(values)),
            )
    for day, item in items("enhanced_tag", "start_day"):
        if tag := _to_tag(item):
            sections[day].setdefault("tags", []).append(tag)
    for item in found.items.get("rest_mode_period", []):
        first = _date(item, "start_day")
        # While it is going on, it covers the days that have something.
        last = _date(item, "end_day") or max(sections, default=None)
        for day in list(sections):
            if first and last and first <= day <= last:
                sections[day]["rest_mode"] = True
    if sections:
        put(max(sections), "profile", _to_profile(found.profile))
    activities = [
        *(_to_workout(item) for _, item in items("workout")),
        *(_to_session(item) for _, item in items("session")),
    ]
    return TrackerData(
        days=[
            DailySummary(date=day, source=OURA_SOURCE_ID, **known)
            for day, known in sorted(sections.items())
            if known
        ],
        activities=[activity for activity in activities if activity],
    )


def _to_night(periods: list[_Item]) -> tuple[DailySleep, int | None, int | None]:
    """The longest sleep of the day, with the breaths and the lowest heart rate during
    it. The other ones are naps. Rests and what the user deleted do not count."""

    def asleep(item: _Item) -> int:
        return _integer(item, "total_sleep_duration", 0, _DAY) or 0

    long = [item for item in periods if item.get("type") == "long_sleep"]
    night = max(long, key=asleep, default=None)
    naps = sum(
        asleep(item)
        for item in periods
        if item is not night and item.get("type") in {"long_sleep", "sleep", "late_nap"}
    )
    if night is None:
        return DailySleep(nap_s=naps or None), None, None
    sleep = DailySleep(
        start_time=_time(night, "bedtime_start"),
        end_time=_time(night, "bedtime_end"),
        duration_s=_integer(night, "total_sleep_duration", 0, _DAY),
        deep_s=_integer(night, "deep_sleep_duration", 0, _DAY),
        light_s=_integer(night, "light_sleep_duration", 0, _DAY),
        rem_s=_integer(night, "rem_sleep_duration", 0, _DAY),
        awake_s=_integer(night, "awake_time", 0, _DAY),
        nap_s=naps or None,
        efficiency_pct=_integer(night, "efficiency", 0, 100),
        latency_s=_integer(night, "latency", 0, _DAY),
        average_heart_rate_bpm=_integer(night, "average_heart_rate", 20, 250),
        average_hrv_ms=_integer(night, "average_hrv", 1, 500),
        restless_periods=_integer(night, "restless_periods", 0, 10_000),
    )
    breaths = _integer(night, "average_breath", 1, 100)
    return sleep, breaths, _integer(night, "lowest_heart_rate", 20, 250)


def _to_movement(item: _Item) -> dict[str, Any]:
    """The distance is left out: Oura gives the walk that would burn as much."""
    active = _integer(item, "active_calories", 0, 50_000)
    total = _integer(item, "total_calories", 0, 50_000)
    medium = _integer(item, "medium_activity_time", 0, _DAY)
    high = _integer(item, "high_activity_time", 0, _DAY)
    return {
        "steps": DailySteps(count=_integer(item, "steps", 0, 200_000)),
        "calories": DailyCalories(
            active_kcal=active,
            resting_kcal=total - active
            if total is not None and active is not None and total >= active
            else None,
        ),
        "intensity_minutes": DailyIntensityMinutes(
            moderate=None if medium is None else round(medium / 60),
            vigorous=None if high is None else round(high / 60),
        ),
        "movement": DailyMovement(
            score=_integer(item, "score", 0, 100),
            sedentary_s=_integer(item, "sedentary_time", 0, _DAY),
        ),
    }


def _heart_rates(
    samples: list[_Item], zones: dict[date, tzinfo]
) -> dict[date, list[int]]:
    """By local day. The samples are in UTC: the activity of the day, or of the last
    day before that has some, tells the time zone."""
    known = sorted(zones)
    rates: dict[date, list[int]] = defaultdict(list)
    for sample in samples:
        moment = _time(sample, "timestamp")
        bpm = _integer(sample, "bpm", 20, 250)
        if moment is None or bpm is None:
            continue
        day = moment.astimezone(UTC).date()
        if day not in zones:
            before = [other for other in known if other < day]
            closest = before[-1] if before else (known[0] if known else None)
            zones[day] = zones[closest] if closest else UTC
        rates[moment.astimezone(zones[day]).date()].append(bpm)
    return rates


def _to_tag(item: _Item) -> DailyTag | None:
    code = _text(item, "tag_type_code", MAX_NAME)
    name = _text(item, "custom_name", MAX_NAME)
    comment = _text(item, "comment", MAX_TEXT)
    if code == "custom":
        code = ""
    if not (code or name or comment):
        return None
    return DailyTag(
        name=name,
        code=code,
        comment=comment,
        start_time=_time(item, "start_time"),
        end_time=_time(item, "end_time"),
    )


def _to_profile(item: _Item) -> DailyProfile:
    height = _number(item, "height", 0.3, 2.8)  # in metres
    return DailyProfile(
        age=_integer(item, "age", 1, 150),
        height_cm=None if height is None else round(height * 100, 1),
        weight_kg=_number(item, "weight", 1, 500),
        biological_sex=_one_of(BiologicalSex, item, "biological_sex"),
    )


def _to_workout(item: _Item) -> Activity | None:
    kind = _key(item, "activity")
    sport = _SPORT_OF.get(kind, Sport.OTHER)
    title = _text(item, "label", MAX_NAME)
    if not title and sport is Sport.OTHER:
        title = _words(kind)
    return _to_activity(
        item,
        "workout",
        sport,
        title,
        distance_m=_number(item, "distance", 0, 2_000_000),
        calories_kcal=_number(item, "calories", 0, 50_000),
    )


def _to_session(item: _Item) -> Activity | None:
    kind = _key(item, "type")
    sport = _SPORT_OF.get(kind, Sport.OTHER)
    return _to_activity(
        item,
        "session",
        sport,
        _words(kind),
        average_heart_rate_bpm=_average(item.get("heart_rate"), 20, 250),
        average_hrv_ms=_average(item.get("heart_rate_variability"), 1, 500),
        mood=_one_of(Mood, item, "mood"),
    )


def _to_activity(
    item: _Item, kind: str, sport: Sport, title: str, **values: Any
) -> Activity | None:
    """None if it has no id or no usable times."""
    start, end = _time(item, "start_datetime"), _time(item, "end_datetime")
    if not item.get("id") or start is None or end is None:
        return None
    try:
        return Activity(
            name="",  # the user's own
            sport=sport,
            start_time=start,
            end_time=end,
            source=OURA_SOURCE_ID,
            source_ref=f"{kind}:{item['id']}",
            source_title=title,
            **values,
        )
    except InvalidInput:  # it ends before it starts
        return None


# ---------------------------------------------------------------- values


def _key(item: _Item, name: str) -> str:
    return "_".join(str(item.get(name) or "").casefold().replace("-", " ").split())


def _words(key: str) -> str:
    return key.replace("_", " ").capitalize()[:MAX_NAME]


def _text(item: _Item, name: str, longest: int) -> str:
    value = item.get(name)
    return " ".join(value.split())[:longest] if isinstance(value, str) else ""


def _one_of(allowed: Any, item: _Item, name: str) -> Any:
    """The value if it is one that we know. ``allowed`` is a ``Literal``."""
    value = item.get(name)
    return value if value in get_args(allowed) else None


def _date(item: _Item, name: str) -> date | None:
    try:
        return date.fromisoformat(item[name])
    except (KeyError, TypeError, ValueError):
        return None


def _time(item: _Item, name: str) -> datetime | None:
    """With the offset of the user's time zone at that time, as Oura gives it."""
    try:
        moment = datetime.fromisoformat(item[name])
    except (KeyError, TypeError, ValueError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _average(sample: Any, low: int, high: int) -> int | None:
    """Of the samples taken during a session, some of which can be missing."""
    items = sample.get("items") if isinstance(sample, dict) else None
    known = [value for value in items or [] if value is not None]
    if not known:
        return None
    average = sum(known) / len(known)
    return round(average) if low <= average <= high else None


def _decimal(item: _Item, name: str) -> float | None:
    value = _number(item, name, -10, 10)
    return None if value is None else round(value, 2)


def _number(item: Any, name: str, low: float, high: float) -> float | None:
    """None if missing or impossible."""
    value = item.get(name) if isinstance(item, dict) else None
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return value if low <= value <= high else None


def _integer(item: Any, name: str, low: int, high: int) -> int | None:
    value = _number(item, name, low, high)
    return None if value is None else round(value)
