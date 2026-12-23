"""Garmin Connect, read with the user's own Personal API key.

Only daily totals are kept: the profile and device ids, the feedback codes and the raw
answer never leave this module.
"""

# system imports
import asyncio
import os
from collections.abc import Callable
from datetime import date, timedelta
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
from app.domain.errors import InvalidState, Unavailable
from app.domain.records import (
    DailyBodyBattery,
    DailyCalories,
    DailyFloors,
    DailyHeartRate,
    DailyIntensityMinutes,
    DailyRespiration,
    DailySpo2,
    DailySteps,
    DailyStress,
    DailySummary,
)

_SOURCE_ID = "garmin"
_DAYS_PER_REQUEST = 90
"""Garmin answers a request for a whole year with an error 500."""
_TIMEOUT_SECONDS = 15
"""Per request. A first sync makes six: all of them fit in the 120 s of the Vercel
function."""


class GarminTracker:
    id = _SOURCE_ID

    def __init__(
        self, session_factory: Callable[[], requests.Session] = requests.Session
    ) -> None:
        self._session_factory = session_factory

    async def check_key(self, api_key: str) -> None:
        await asyncio.to_thread(self._call, api_key, None)

    async def daily_summaries(
        self, api_key: str, start: date, end: date
    ) -> list[DailySummary]:
        # The library is synchronous: keep it off the event loop.
        days = await asyncio.to_thread(self._call, api_key, (start, end))
        return [summary for day in days if (summary := to_summary(day))]

    def _call(self, api_key: str, period: tuple[date, date] | None) -> list[Any]:
        """Exchange the key for a token, then read the days of the period, if any."""
        try:
            with self._session_factory() as session:
                session.max_redirects = 0  # the key only ever goes to Garmin
                token = PersonalApiAuthenticator(
                    session=session,
                    timeout=_TIMEOUT_SECONDS,
                    # The library insists on saving the token, in clear, in a file.
                    bearer_token_cache_file=os.devnull,
                ).obtain_token(api_key, force_refresh=True)
                if period is None:
                    return []
                client = GarminPersonalApiClient(
                    token.access_token, session=session, timeout=_TIMEOUT_SECONDS
                )
                return _read(client, *period)
        except HttpError as error:
            # ``from None``: the message of the original error quotes Garmin's answer.
            raise _refusal(error.status_code) from None
        except (GarminPersonalApiError, requests.RequestException, ValueError):
            raise Unavailable("garmin_unavailable") from None


def _read(client: GarminPersonalApiClient, start: date, end: date) -> list[Any]:
    days: list[Any] = []
    while start <= end:
        last = min(start + timedelta(days=_DAYS_PER_REQUEST - 1), end)
        answer = client.get_daily_summaries(start, last)
        # No content at all is a valid way to say that there is nothing.
        found = [] if answer is None else _section(answer, "data")
        if not isinstance(found, list):
            raise ValueError("unexpected answer")
        days += found
        start = last + timedelta(days=1)
    return days


def _refusal(status_code: int) -> InvalidState | Unavailable:
    if status_code in {401, 403}:
        return InvalidState("garmin_key_refused")
    return Unavailable("garmin_busy" if status_code == 429 else "garmin_unavailable")


def to_summary(day: Any) -> DailySummary | None:
    """Convert one day of Garmin. None if it has no date or no usable value."""
    try:
        day_date = date.fromisoformat(_section(day, "calendarDate"))
    except (TypeError, ValueError):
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
    return DailySummary(date=day_date, source=_SOURCE_ID, **known) if known else None


def _section(parent: Any, name: str) -> Any:
    return parent.get(name) if isinstance(parent, dict) else None


def _number(section: Any, name: str, low: float, high: float) -> float | None:
    """None if missing or impossible: Garmin says "not enough data" with a negative."""
    value = _section(section, name)
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return value if low <= value <= high else None


def _integer(section: Any, name: str, low: int, high: int) -> int | None:
    value = _number(section, name, low, high)
    return None if value is None else round(value)
