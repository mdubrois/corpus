"""What the health agent can read by itself: the journal of one twin, read-only."""

# system imports
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

# local imports
from app.application.ports.health import HealthRepository
from app.application.twin import TwinService
from app.domain.errors import InvalidInput, NotFound
from app.domain.records import (
    LINK_KINDS,
    MAX_RECORDS_PER_TWIN,
    METRIC_UNITS,
    Analysis,
    DailySummary,
    Document,
    DocumentType,
    HealthRecord,
    Investigation,
    Note,
    Reading,
)
from app.domain.search import find_terms, passage_at

TEXT_PAGE = 8000
"""Characters of a document given at once."""
VIEW_TOOL = "view_document"
"""Tool that shows images. They are attached to its answer when it is sent."""
MAX_VIEWED = 8
"""Images of a document seen at once."""
_SHARED = (
    *("name", "description", "category", "zone", "severity"),
    *("date_time", "start_date", "end_date", "start_time", "end_time"),
    *("value", "unit", "metric", "sport", "distance_m", "calories_kcal"),
    *("duration_s", "average_speed_mps", "max_speed_mps", "elevation_gain_m"),
    *("average_heart_rate_bpm", "max_heart_rate_bpm", "heart_rate_zones_s"),
    *("vo2_max", "aerobic_effect", "anaerobic_effect", "training_load"),
    *("moderate_minutes", "vigorous_minutes", "body_battery_change"),
    *("average_hrv_ms", "mood"),
    *("brand", "ingredients", "nutrients", "posology"),
    *(
        name
        for name, kind in LINK_KINDS.items()
        if kind not in {"analysis", "investigation"}
    ),
)
"""The only fields that the agent sees: a field added later stays out until it is
listed. Left out on purpose: authors (they hold the twin id), locations, source ids,
3D pins and file names in the storage."""
_LEFT_OUT = (Analysis, DailySummary, Investigation, Reading)
"""Its own past answers are no evidence, and what a tracker measured is given as
metrics."""


@dataclass(frozen=True)
class JournalPage:
    items: list[dict[str, Any]]
    total: int


class JournalReader:
    """The twin is fixed when it is created: no caller can ask for another one."""

    def __init__(
        self, *, twins: TwinService, health: HealthRepository, twin_id: str
    ) -> None:
        self._twins = twins
        self._health = health
        self._twin_id = twin_id

    async def entry(self, record_id: str) -> dict[str, Any]:
        record = await self._health.get(self._twin_id, record_id)
        if record is None or not _is_shared(record):
            raise NotFound("not_found")
        return describe(record)

    async def entries(
        self,
        *,
        kind: str | None = None,
        words: str = "",
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> JournalPage:
        """Most recent first, without documents unless ``kind`` asks for them."""
        page = await self._twins.list_records(
            self._twin_id,
            kind=kind,
            limit=MAX_RECORDS_PER_TWIN,
            offset=0,
            name=words,
            start=start,
            end=end,
        )
        found = [record for record in page.items if _is_shared(record)]
        items = [describe(record) for record in found[offset : offset + limit]]
        return JournalPage(items, len(found))

    async def metrics(self, days: int) -> list[dict[str, Any]]:
        """Only the metrics that have values."""
        return [
            {
                "metric": series.metric,
                "unit": METRIC_UNITS[series.metric],
                "average": round(series.average, 1),
                "change": series.change,
                "points": [[_day(p.occurred_at), p.value] for p in series.points],
            }
            for series in await self._twins.metrics(self._twin_id, days)
            if series.average is not None
        ]

    async def search_documents(self, terms: list[str]) -> list[dict[str, Any]]:
        """Documents with at least one of the terms, and where the first one is."""
        page = await self.entries(kind="document", limit=MAX_RECORDS_PER_TWIN)
        found = []
        for item in page.items:
            text = (await self._document(item["id"])).text or ""
            position = find_terms(text, terms)
            if position is not None:
                found.append({**item, "passage": passage_at(text, position)})
            elif find_terms(item["name"], terms) is not None:
                found.append(item)
        return found

    async def document_text(self, record_id: str, start: int = 0) -> dict[str, Any]:
        """A part of the text, and where the next one starts, if there is one."""
        document = await self._document(record_id)
        text = document.text or ""
        end = start + TEXT_PAGE
        return {
            "name": document.name,
            "text": text[start:end],
            "next_start": end if end < len(text) else None,
            "partly_unreadable": document.text is None or document.text_partial,
        }

    async def document_images(
        self, record_id: str, numbers: list[int] | None = None
    ) -> dict[str, Any]:
        """Which images are to be seen, not the images themselves. By default, some of
        a sequence, from its first to its last, or the first pages of a PDF."""
        document = await self._document(record_id)
        answer = {"id": record_id, "name": document.name}
        if document.mime_type is DocumentType.PDF:
            # How many pages it has is only known once it is opened.
            return {**answer, "images": numbers or list(range(1, MAX_VIEWED + 1))}
        total = len(document.sizes)
        chosen = [n for n in numbers if n <= total] if numbers else spread(total)
        if not chosen:
            raise InvalidInput("no_such_image")
        return {**answer, "images": chosen, "total": total}

    async def _document(self, record_id: str) -> Document:
        record = await self._health.get(self._twin_id, record_id)
        if record is None or not isinstance(record.data, Document):
            raise NotFound("not_found")
        if not _is_shared(record):
            raise NotFound("not_found")
        return record.data


def spread(total: int, count: int = MAX_VIEWED) -> list[int]:
    """At most ``count`` numbers from 1 to ``total``, evenly spaced, both included."""
    if total <= count:
        return list(range(1, total + 1))
    return [1 + round(n * (total - 1) / (count - 1)) for n in range(count)]


def _is_shared(record: HealthRecord) -> bool:
    data = record.data
    return (
        not isinstance(data, _LEFT_OUT)
        and getattr(data, "ready", True)
        and not getattr(data, "hidden", False)
    )


def describe(record: HealthRecord) -> dict[str, Any]:
    """A record as the agent sees it: dates without the time, nothing empty."""
    values = {name: getattr(record.data, name, None) for name in _SHARED}
    shared = {
        name: _day(value) if isinstance(value, date) else value
        for name, value in values.items()
        if value not in (None, "", [])
    }
    if isinstance(record.data, Document):
        shared["added_on"] = _day(record.moment)
        shared["characters"] = len(record.data.text or "")
        if record.data.mime_type is not DocumentType.PDF:
            shared["images"] = len(record.data.sizes)
    if isinstance(record.data, Note) and (
        record.data.turn_id or record.data.investigation_ids
    ):
        shared["from_discussion"] = True
        shared["written_on"] = _day(record.moment)
    return {"id": record.id, "kind": record.data.kind, **shared}


def _day(value: date) -> str:
    return (value.date() if isinstance(value, datetime) else value).isoformat()
