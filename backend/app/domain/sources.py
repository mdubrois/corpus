"""Which source to believe when several give the same metric.

Garmin, Oura and Withings can measure the same thing, and copy each other. Everything
imported is kept, as each source gave it, and the choice is made when it is read:
changing an order here is enough, without importing anything again.
"""

# system imports
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

# local imports
from app.domain.records import Activity, HealthRecord, Metric, links

GARMIN = "garmin"
OURA = "oura"
WITHINGS = "withings"

_ORDER = (GARMIN, OURA, WITHINGS)
"""From the most to the least trusted, unless the metric is listed below."""
_WITHINGS_FIRST = (WITHINGS, GARMIN, OURA)
_BODY_COMPOSITION = {
    Metric.WEIGHT,
    Metric.FAT_RATIO,
    Metric.FAT_MASS,
    Metric.FAT_FREE_MASS,
    Metric.MUSCLE_MASS,
    Metric.BONE_MASS,
    Metric.BODY_WATER,
    Metric.EXTRACELLULAR_WATER,
    Metric.INTRACELLULAR_WATER,
    Metric.VISCERAL_FAT,
    Metric.BASAL_METABOLIC_RATE,
    Metric.METABOLIC_AGE,
}
_BLOOD_PRESSURE = {Metric.SYSTOLIC_PRESSURE, Metric.DIASTOLIC_PRESSURE, Metric.PULSE}
_CARDIOVASCULAR = {Metric.PULSE_WAVE_VELOCITY, Metric.VASCULAR_AGE}
_NERVES = {
    Metric.NERVE_HEALTH_SCORE,
    Metric.NERVE_RESPONSE_SCORE,
    Metric.SKIN_CONDUCTANCE,
}
_TEMPERATURE = {Metric.BODY_TEMPERATURE, Metric.SKIN_TEMPERATURE}
_SLEEP = {
    Metric.SLEEP_HOURS,
    Metric.DEEP_SLEEP_HOURS,
    Metric.REM_SLEEP_HOURS,
    Metric.AWAKE_MINUTES,
    Metric.SLEEP_SCORE,
}
_ORDERS: dict[Metric, tuple[str, ...]] = dict.fromkeys(
    _BODY_COMPOSITION | _BLOOD_PRESSURE | _CARDIOVASCULAR | _NERVES | _TEMPERATURE,
    _WITHINGS_FIRST,
)
_TOGETHER: dict[Metric, str] = {
    **dict.fromkeys(_BLOOD_PRESSURE, "blood_pressure"),
    **dict.fromkeys(_SLEEP, "sleep"),
}
"""Metrics that only make sense from the same source: half a night from one watch and
half from another would add up to nothing."""


@dataclass(frozen=True)
class ImportedValue:
    metric: Metric
    source: str
    day: date
    moment: datetime
    value: float


def preferred(values: Iterable[ImportedValue]) -> list[ImportedValue]:
    """For each metric and day, only the values of the best source that has some. The
    others fill the days that it misses."""
    values = list(values)
    best: dict[tuple[str, date], int] = {}
    for item in values:
        key, rank = _place(item), _rank(item)
        best[key] = min(rank, best.get(key, rank))
    return [item for item in values if _rank(item) == best[_place(item)]]


def without_copies(records: list[HealthRecord]) -> list[HealthRecord]:
    """Without the activities that a better source also has: the same run, seen by the
    watch and by the ring. One that the user wrote on or linked is always kept."""
    activities = [
        (record, record.data)
        for record in records
        if isinstance(record.data, Activity) and record.data.source in _ORDER
    ]
    if len({data.source for _, data in activities}) < 2:
        return records
    linked = {target for record in records for target, _ in links(record.data)}
    copies = {
        record.id
        for record, data in activities
        if not (data.name or data.description or record.id in linked)
        and any(
            _ORDER.index(other.source or "") < _ORDER.index(data.source or "")
            and _is_same_session(data, other)
            for _, other in activities
        )
    }
    return [record for record in records if record.id not in copies]


def _is_same_session(one: Activity, other: Activity) -> bool:
    """Whether they share more than half of the shorter one."""
    shared = min(one.end_time, other.end_time) - max(one.start_time, other.start_time)
    shorter = min(one.end_time - one.start_time, other.end_time - other.start_time)
    return shared > timedelta() and shared > shorter / 2


def _place(item: ImportedValue) -> tuple[str, date]:
    return _TOGETHER.get(item.metric, item.metric), item.day


def _rank(item: ImportedValue) -> int:
    order = _ORDERS.get(item.metric, _ORDER)
    return order.index(item.source) if item.source in order else len(order)
