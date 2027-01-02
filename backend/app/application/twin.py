"""Use cases on the digital twin: records, metrics, medications, analyses."""

# system imports
import asyncio
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

# local imports
from app.application.ports.health import (
    AgentRequest,
    FoodSupplementProvider,
    HealthAgent,
    HealthRepository,
    MedicationProvider,
    SupplementLabelReader,
)
from app.application.ports.system import Clock, Secrets
from app.domain.errors import InvalidInput, InvalidState, NotFound, Unavailable
from app.domain.file_check import check_part
from app.domain.food_supplement import FoodSupplementProduct, SupplementLabel
from app.domain.investigation import branch_of
from app.domain.medication import Medication, MedicationSource
from app.domain.records import (
    AGENT,
    DAY_TOTALS,
    LINK_KINDS,
    MAX_INGREDIENTS,
    MAX_NAME,
    MAX_RECORDS_PER_TWIN,
    Activity,
    Analysis,
    Appointment,
    AppointmentCategory,
    DailySummary,
    Document,
    DocumentType,
    FoodSupplement,
    HealthRecord,
    Investigation,
    Measurement,
    MedicationIntake,
    Metric,
    Note,
    Reading,
    RecordData,
    UserEntry,
    check_entry,
    links,
    map_links,
    redact_identity,
    without_links_to,
)
from app.domain.sources import ImportedValue, preferred, without_copies

_ANALYSIS_WINDOW = timedelta(days=90)
_ANALYSIS_MAX_RECORDS = 300
_ANALYSIS_TIMEOUT_SECONDS = 100
"""Well below the 300 s the Vercel function may run."""


@dataclass(frozen=True)
class RecordPage:
    items: list[HealthRecord]
    total: int


@dataclass(frozen=True)
class MetricPoint:
    occurred_at: datetime
    value: float
    source: str | None = None
    """None if the user typed it."""


@dataclass(frozen=True)
class MetricSeries:
    metric: Metric
    points: list[MetricPoint]
    average: float | None
    change: float | None
    """Last value minus first value of the range."""


class TwinService:
    def __init__(
        self,
        *,
        health: HealthRepository,
        medications: list[MedicationProvider],
        agent: Callable[[], HealthAgent] | None,
        clock: Clock,
        secrets: Secrets,
        food_supplements: Sequence[FoodSupplementProvider] = (),
        label_reader: SupplementLabelReader | None = None,
    ) -> None:
        """``agent`` gives the one for the user whose request is running."""
        self._health = health
        self._medications = medications
        self._food_supplements = food_supplements
        self._label_reader = label_reader
        self._agent = agent
        self._clock = clock
        self._secrets = secrets

    # ------------------------------------------------------------ records

    async def list_records(
        self,
        twin_id: str,
        *,
        kind: str | None,
        limit: int,
        offset: int,
        include_hidden: bool = False,
        name: str = "",
        start: datetime | None = None,
        end: datetime | None = None,
        condition_id: str | None = None,
    ) -> RecordPage:
        """Without a kind, daily summaries and readings are left out, which would bury
        the rest, and so are documents, which are shown with what they are linked to,
        and investigations, which have their own page. A document whose
        content is not complete is never listed.
        ``name``, ``start``, ``end`` and ``condition_id`` narrow the list; the last one
        keeps the records linked to that condition. An activity that two trackers have
        is listed once."""
        records = [
            record
            for record in without_copies(await self._health.all(twin_id))
            if (
                record.data.kind == kind
                or (
                    kind is None
                    and not isinstance(
                        record.data, DailySummary | Reading | Document | Investigation
                    )
                )
            )
            and getattr(record.data, "ready", True)
            and (include_hidden or not getattr(record.data, "hidden", False))
            and record.is_named(name)
            and record.is_between(start, end)
            and (
                condition_id is None
                or (condition_id, "condition") in links(record.data)
            )
        ]
        return RecordPage(items=records[offset : offset + limit], total=len(records))

    async def add_record(
        self, twin_id: str, data: UserEntry | Document
    ) -> HealthRecord:
        check_entry(data, self._clock.now())
        await self.check_links(twin_id, links(data))
        await self._check_branch_note(twin_id, data)
        return await self._store(twin_id, data, author=twin_id)

    async def update_record(
        self, twin_id: str, record_id: str, data: UserEntry
    ) -> HealthRecord:
        """Correct an entry. Its kind cannot change. Of an imported activity, only the
        name and the description are taken."""
        now = self._clock.now()
        current = await self._health.get(twin_id, record_id)
        if current is None:
            raise NotFound("not_found")
        if current.data.kind != data.kind:
            raise InvalidState("kind_cannot_change")
        if isinstance(data, Appointment) and isinstance(current.data, Appointment):
            if current.data.source:
                raise InvalidState("imported_entry")
            data = replace(data, hidden=current.data.hidden)
        known = current.data
        if (
            isinstance(data, Activity)
            and isinstance(known, Activity)
            and known.source is not None
        ):
            data = known.with_texts_of(data)
        check_entry(data, now)
        # Links it already had were checked when they were added.
        await self.check_links(twin_id, links(data) - links(current.data))
        await self._check_branch_note(twin_id, data, record_id)
        record = replace(current, data=data, updated_at=now, updated_by=twin_id)
        if not await self._health.replace(twin_id, record):
            raise NotFound("not_found")
        return record

    async def set_hidden(
        self, twin_id: str, record_id: str, hidden: bool
    ) -> HealthRecord:
        """Hide an appointment, or show it again. Imports keep this choice."""
        record, data = await self._appointment(twin_id, record_id)
        return await self._save_appointment(
            twin_id, record, replace(data, hidden=hidden)
        )

    async def correct_appointment(
        self,
        twin_id: str,
        record_id: str,
        *,
        category: AppointmentCategory,
        condition_ids: list[str],
    ) -> HealthRecord:
        """What can be corrected on an imported appointment too: imports keep it."""
        record, current = await self._appointment(twin_id, record_id)
        data = replace(
            current,
            category=category,
            category_edited=current.category_edited or category != current.category,
            condition_ids=condition_ids,
        )
        await self.check_links(twin_id, links(data) - links(current))
        return await self._save_appointment(twin_id, record, data)

    async def _appointment(
        self, twin_id: str, record_id: str
    ) -> tuple[HealthRecord, Appointment]:
        record = await self._health.get(twin_id, record_id)
        if record is None or not isinstance(record.data, Appointment):
            raise NotFound("not_found")
        return record, record.data

    async def _save_appointment(
        self, twin_id: str, current: HealthRecord, data: Appointment
    ) -> HealthRecord:
        record = replace(
            current, data=data, updated_at=self._clock.now(), updated_by=twin_id
        )
        if not await self._health.replace(twin_id, record):
            raise NotFound("not_found")
        return record

    async def delete_record(self, twin_id: str, record_id: str) -> None:
        """Delete a record, and the links other records have to it. An imported one
        cannot be deleted: the next sync could bring it back. Documents are deleted by
        ``DocumentService``, with their content."""
        now = self._clock.now()
        records = await self._health.all(twin_id)
        if any(r.id == record_id and r.is_imported for r in records):
            raise InvalidState("imported_entry")
        if any(r.id == record_id and isinstance(r.data, Document) for r in records):
            raise NotFound("not_found")
        updates = without_links_to({record_id}, records, now, twin_id)
        if not await self._health.delete(twin_id, record_id, updates):
            raise NotFound("not_found")

    async def check_links(self, twin_id: str, wanted: set[tuple[str, str]]) -> None:
        """Links must point to records of this twin, of the right kind. The answer is
        the same whether a record is missing, someone else's or of another kind."""
        if not wanted:
            return
        existing = {(r.id, r.data.kind) for r in await self._health.all(twin_id)}
        if not wanted <= existing:
            raise NotFound("linked_item_not_found")

    async def _check_branch_note(
        self, twin_id: str, data: RecordData, record_id: str | None = None
    ) -> None:
        """A branch of a discussion has one note at most."""
        if not isinstance(data, Note) or not data.turn_id:
            return
        records = await self._health.all(twin_id)
        for found in records:
            discussion = found.data
            if found.id not in data.investigation_ids:
                continue
            if not isinstance(discussion, Investigation):
                continue
            if data.turn_id not in {turn.id for turn in discussion.turns}:
                raise InvalidInput("invalid_input")
            branch = branch_of(discussion.turns, data.turn_id)
            for other in records:
                if (
                    other.id != record_id
                    and isinstance(other.data, Note)
                    and found.id in other.data.investigation_ids
                    and other.data.turn_id in branch
                ):
                    raise InvalidState("note_exists")

    async def _store(
        self, twin_id: str, data: RecordData, *, author: str
    ) -> HealthRecord:
        if await self._health.count(twin_id) >= MAX_RECORDS_PER_TWIN:
            raise InvalidState("too_many_records")
        now = self._clock.now()
        record = HealthRecord(
            id=self._secrets.new_id(),
            data=data,
            created_at=now,
            updated_at=now,
            created_by=author,
            updated_by=author,
        )
        await self._health.add(twin_id, record)
        return record

    # ------------------------------------------------------------ metrics

    async def metrics(self, twin_id: str, days: int) -> list[MetricSeries]:
        """One series per metric over the last ``days`` days, oldest point first.
        Combines what the user typed with the days imported from trackers. Totals of
        the day still going on are left out: they would look like a sudden drop.
        When several trackers have the same metric, ``domain/sources.py`` picks one."""
        now = self._clock.now()
        since = now - timedelta(days=days)
        points: dict[Metric, list[MetricPoint]] = {metric: [] for metric in Metric}
        imported: list[ImportedValue] = []
        for record in await self._health.all(twin_id):
            data = record.data
            if isinstance(data, DailySummary) and data.date > since.date():
                # Noon: the same day in (almost) every time zone.
                noon = datetime.combine(data.date, time(12), UTC)
                for metric, value in data.metrics.items():
                    if metric not in DAY_TOTALS or data.date < now.date():
                        imported.append(
                            ImportedValue(metric, data.source, data.date, noon, value)
                        )
            elif isinstance(data, Reading) and data.date_time >= since:
                imported += [
                    ImportedValue(metric, data.source, data.day, data.date_time, value)
                    for metric, value in data.values.items()
                ]
            elif (
                isinstance(data, Measurement)
                and data.metric is not None
                and data.date_time >= since
            ):
                points[data.metric].append(MetricPoint(data.date_time, data.value))
        for item in preferred(imported):
            points[item.metric].append(
                MetricPoint(item.moment, item.value, item.source)
            )
        for series in points.values():
            series.sort(key=lambda point: point.occurred_at)
        return [
            MetricSeries(
                metric=metric,
                points=series,
                average=sum(p.value for p in series) / len(series) if series else None,
                change=series[-1].value - series[0].value if len(series) > 1 else None,
            )
            for metric, series in points.items()
        ]

    # ------------------------------------------------------------ medications

    @property
    def medication_sources(self) -> list[MedicationSource]:
        return [provider.source for provider in self._medications]

    async def search_medications(self, query: str) -> list[Medication]:
        """First source that answers wins; the others are fallbacks."""
        for provider in self._medications:
            try:
                return await provider.search(query)
            except Unavailable:
                continue
        raise Unavailable("medications_unavailable")

    async def resolve_medication(
        self,
        medication_id: str,
        *,
        start_date: date,
        end_date: date | None,
        posology: str,
        description: str,
        condition_ids: list[str],
    ) -> MedicationIntake:
        """Snapshot the reference data server-side rather than trust the client."""
        for provider in self._medications:
            if medication_id.startswith(f"{provider.source.id}:"):
                found = await provider.get(medication_id)
                if found is not None:
                    return MedicationIntake(
                        medication_id=found.id,
                        name=found.name,
                        source=found.source,
                        country=found.country,
                        ingredients=found.ingredients,
                        start_date=start_date,
                        end_date=end_date,
                        posology=posology,
                        description=description,
                        condition_ids=condition_ids,
                    )
        raise NotFound("medication_not_found")

    # ------------------------------------------------------------ food supplements

    @property
    def food_supplement_sources(self) -> list[MedicationSource]:
        return [provider.source for provider in self._food_supplements]

    async def search_food_supplements(self, query: str) -> list[FoodSupplementProduct]:
        """First source that answers wins; the others are fallbacks."""
        for provider in self._food_supplements:
            try:
                return await provider.search(query)
            except Unavailable:
                continue
        raise Unavailable("food_supplements_unavailable")

    async def resolve_food_supplement(
        self,
        twin_id: str,
        supplement_id: str,
        *,
        record_id: str | None,
        start_date: date,
        end_date: date | None,
        posology: str,
        nutrients: list[str] | None,
        description: str,
    ) -> FoodSupplement:
        """Snapshot the reference data server-side rather than trust the client. An
        entry that is corrected keeps its snapshot: it must not need the source.
        The nutrients are those of the reference unless the user gives theirs."""
        found = await self._known_supplement(twin_id, record_id, supplement_id)
        if found is None:
            product = await self._supplement_product(supplement_id)
            found = FoodSupplement(
                supplement_id=product.id,
                source=product.source,
                country=product.country,
                name=product.name,
                brand=product.brand,
                ingredients=product.ingredients,
                nutrients=product.nutrients,
                start_date=start_date,
            )
        return replace(
            found,
            start_date=start_date,
            end_date=end_date,
            posology=posology,
            nutrients=found.nutrients if nutrients is None else nutrients,
            description=description,
        )

    async def _known_supplement(
        self, twin_id: str, record_id: str | None, supplement_id: str
    ) -> FoodSupplement | None:
        record = await self._health.get(twin_id, record_id) if record_id else None
        data = record.data if record else None
        if isinstance(data, FoodSupplement) and data.supplement_id == supplement_id:
            return data
        return None

    async def _supplement_product(self, supplement_id: str) -> FoodSupplementProduct:
        for provider in self._food_supplements:
            if supplement_id.startswith(f"{provider.source.id}:") and (
                product := await provider.get(supplement_id)
            ):
                return product
        raise NotFound("food_supplement_not_found")

    async def read_supplement_label(
        self, image: bytes, *, name: str, email: str | None, birth_date: date | None
    ) -> SupplementLabel:
        """Read a photo of the packaging, to fill in a form. Neither the photo nor the
        answer is stored."""
        if self._label_reader is None:
            raise Unavailable("agent_disabled")
        if not image:
            raise InvalidInput("unsupported_file")
        png = image.startswith(b"\x89PNG")
        mime_type = DocumentType.PNG if png else DocumentType.JPEG
        check_part(mime_type, [len(image)], 0, image)
        label = await self._label_reader.read(mime_type, image)

        def clean(text: str) -> str:
            text = redact_identity(" ".join(text.split()), name, email, birth_date)
            return text[:MAX_NAME].strip()

        def clean_all(items: list[str]) -> list[str]:
            texts = dict.fromkeys(text for item in items if (text := clean(item)))
            return list(texts)[:MAX_INGREDIENTS]

        ingredients = clean_all(label.ingredients)
        nutrients = clean_all(label.nutrients)
        if not (label.name.strip() or ingredients or nutrients):
            raise InvalidInput("label_unreadable")
        return SupplementLabel(
            name=clean(label.name),
            brand=clean(label.brand),
            posology=clean(label.posology),
            ingredients=ingredients,
            nutrients=nutrients,
        )

    # ------------------------------------------------------------ agent

    async def analyze(self, twin_id: str, language: str) -> HealthRecord:
        """Ask the agent about recent data and keep its answer."""
        if self._agent is None:
            raise Unavailable("agent_disabled")
        now = self._clock.now()
        recent = [
            record
            for record in await self._health.all(twin_id)
            if record.concerns(now - _ANALYSIS_WINDOW)
            and not record.is_imported  # the consent text says so
            and not isinstance(
                record.data,
                Analysis | Appointment | DailySummary | Document | Investigation,
            )
        ]
        # What is still going on may have started long ago: it must not be the part
        # that the limit cuts off.
        recent.sort(key=lambda record: not hasattr(record.data, "end_date"))
        records = recent[:_ANALYSIS_MAX_RECORDS]
        if not records:
            raise InvalidState("nothing_to_analyze")
        # Short references instead of database ids: the model needs nothing more.
        by_reference = {f"e{index}": record for index, record in enumerate(records, 1)}
        references = {record.id: ref for ref, record in by_reference.items()}
        sent = [
            replace(record, id=ref, data=map_links(record.data, references.get))
            for ref, record in by_reference.items()
        ]
        try:
            async with asyncio.timeout(_ANALYSIS_TIMEOUT_SECONDS):
                analysis = await self._agent().analyze(
                    AgentRequest(sent, language, now)
                )
        except TimeoutError as error:
            raise Unavailable("agent_unavailable") from error
        findings = [
            replace(
                finding,
                evidence=[
                    by_reference[ref].id
                    for ref in finding.evidence
                    if ref in by_reference
                ],
            )
            for finding in analysis.findings
        ]
        used = {link for finding in findings for link in finding.evidence}
        return await self._store(
            twin_id,
            _link_sources(
                replace(analysis, findings=findings),
                [record for record in records if record.id in used],
            ),
            author=AGENT,
        )


def _link_sources(analysis: Analysis, sources: list[HealthRecord]) -> Analysis:
    """Fill the links of an analysis with the records its findings rely on."""
    by_kind: dict[str, list[str]] = {}
    for record in sources:
        by_kind.setdefault(record.data.kind, []).append(record.id)
    conditions = by_kind.pop("condition", [])
    lists: dict[str, Any] = {
        name: by_kind[kind] for name, kind in LINK_KINDS.items() if kind in by_kind
    }
    # An analysis is about one condition at most: with several, none is singled out.
    condition_id = conditions[0] if len(conditions) == 1 else None
    return replace(analysis, condition_id=condition_id, **lists)
