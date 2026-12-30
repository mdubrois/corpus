"""Which source wins when several give the same metric."""

# system imports
from datetime import UTC, date, datetime, time

# third-party imports
import pytest

# local imports
from app.domain.records import Metric
from app.domain.sources import ImportedValue, preferred

MONDAY, TUESDAY = date(2026, 1, 12), date(2026, 1, 13)


def value(
    metric: Metric, source: str, day: date = MONDAY, amount: float = 1, hour: int = 12
) -> ImportedValue:
    moment = datetime.combine(day, time(hour), UTC)
    return ImportedValue(metric, source, day, moment, amount)


@pytest.mark.parametrize(
    ("metric", "winner"),
    [
        (Metric.WEIGHT, "withings"),
        (Metric.SYSTOLIC_PRESSURE, "withings"),
        (Metric.VASCULAR_AGE, "withings"),
        (Metric.NERVE_HEALTH_SCORE, "withings"),
        (Metric.BODY_TEMPERATURE, "withings"),
        (Metric.STEPS, "garmin"),
        (Metric.SLEEP_HOURS, "garmin"),
        (Metric.RESTING_HEART_RATE, "garmin"),
        (Metric.HRV, "garmin"),
    ],
)
def test_the_best_source_wins_whatever_the_order(metric: Metric, winner: str) -> None:
    found = [value(metric, source) for source in ("garmin", "oura", "withings")]
    assert [item.source for item in preferred(found)] == [winner]
    assert [item.source for item in preferred(found[::-1])] == [winner]


@pytest.mark.parametrize(
    ("metric", "order"),
    [
        (Metric.SLEEP_HOURS, ["garmin", "oura", "withings"]),
        (Metric.VASCULAR_AGE, ["withings", "garmin", "oura"]),
        (Metric.PULSE_WAVE_VELOCITY, ["withings", "garmin", "oura"]),
    ],
)
def test_the_next_source_wins_when_the_best_one_is_missing(
    metric: Metric, order: list[str]
) -> None:
    found = [value(metric, source) for source in sorted(order)]
    for source in order:
        assert [item.source for item in preferred(found)] == [source]
        found = [item for item in found if item.source != source]


def test_another_source_fills_the_days_that_the_best_one_misses() -> None:
    values = [
        value(Metric.WEIGHT, "withings", MONDAY),
        value(Metric.WEIGHT, "garmin", MONDAY),
        value(Metric.WEIGHT, "garmin", TUESDAY),
    ]
    kept = [(item.source, item.day) for item in preferred(values)]
    assert kept == [("withings", MONDAY), ("garmin", TUESDAY)]


def test_every_value_of_the_best_source_is_kept() -> None:
    morning = value(Metric.SYSTOLIC_PRESSURE, "withings", hour=8, amount=120)
    evening = value(Metric.SYSTOLIC_PRESSURE, "withings", hour=20, amount=130)
    assert preferred([morning, evening]) == [morning, evening]


def test_a_night_never_mixes_two_sources() -> None:
    night = [
        value(Metric.SLEEP_HOURS, "garmin"),
        value(Metric.SLEEP_HOURS, "withings"),
        value(Metric.SLEEP_SCORE, "withings"),
    ]
    assert preferred(night) == night[:1]


def test_an_unknown_source_comes_last() -> None:
    known, unknown = value(Metric.STEPS, "withings"), value(Metric.STEPS, "other")
    assert preferred([unknown, known]) == [known]
    assert preferred([unknown]) == [unknown]
