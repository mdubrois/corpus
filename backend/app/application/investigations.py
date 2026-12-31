"""Use cases on investigations: an entry, a question about it, then branches.

The record holds the discussion as the user sees it, so that showing or exporting it
needs no agent. What the agent needs to go on is behind the ``Investigator``. Adding a
question and answering it are two calls: what was asked is never lost."""

# system imports
from collections.abc import AsyncIterator, Callable
from contextlib import aclosing
from dataclasses import replace
from typing import Any

# local imports
from app.application.journal import VIEW_TOOL
from app.application.ports.health import HealthRepository
from app.application.ports.investigation import Investigator
from app.application.ports.system import Clock
from app.domain.account import Account
from app.domain.errors import InvalidInput, InvalidState, NotFound, Unavailable
from app.domain.investigation import (
    FIRST_TURN,
    MAX_QUESTION,
    MAX_TURNS,
    Answered,
    Progress,
    Turn,
    branch_from,
    branch_of,
    path_to,
    set_aside,
    with_answers,
)
from app.domain.records import (
    AGENT,
    MAX_LINKS,
    MAX_NAME,
    MAX_NOTE,
    MAX_RECORDS_PER_TWIN,
    Appointment,
    Condition,
    HealthRecord,
    Investigation,
    Note,
    Symptom,
    redact_identity,
)

_NOTE_LINKS = {
    "symptom": "symptom_ids",
    "condition": "condition_ids",
    "appointment": "appointment_ids",
    "document": "document_ids",
    "activity": "activity_ids",
    "medication": "medication_ids",
    "food_supplement": "food_supplement_ids",
}
"""Kinds of entries that a note can link to, and the field that does it."""
_OPENING_TOOLS = {"read_entry", "read_document", VIEW_TOOL}
"""Listing or searching is not relying on what was found."""


class InvestigationService:
    def __init__(
        self,
        *,
        health: HealthRepository,
        investigator: Callable[[], Investigator] | None,
        clock: Clock,
    ) -> None:
        """``investigator`` is called when it is first needed: it is slow to load."""
        self._health = health
        self._investigator = investigator
        self._clock = clock

    @property
    def enabled(self) -> bool:
        return self._investigator is not None

    async def all(self, twin_id: str) -> list[HealthRecord]:
        """Every investigation, the last changed first."""
        records = await self._health.all(twin_id)
        found = [r for r in records if isinstance(r.data, Investigation)]
        return sorted(
            found, key=lambda r: r.updated_at or self._clock.now(), reverse=True
        )

    async def get(self, twin_id: str, investigation_id: str) -> HealthRecord:
        return (await self._get(twin_id, investigation_id))[0]

    async def create(
        self, account: Account, entry_id: str, question: str
    ) -> HealthRecord:
        """Start from a symptom, a condition or an appointment. Nothing is sent to the
        agent yet."""
        twin_id, investigator = account.twin_id, self._available()
        asked = _clean(question, account)
        entry = await self._health.get(twin_id, entry_id)
        if entry is None or not isinstance(
            entry.data, Symptom | Condition | Appointment
        ):
            raise NotFound("not_found")
        if isinstance(entry.data, Appointment) and entry.data.hidden:
            raise NotFound("not_found")  # the agent cannot read it either
        if await self._health.count(twin_id) >= MAX_RECORDS_PER_TWIN:
            raise InvalidState("too_many_records")
        now = self._clock.now()
        about = entry.data.kind
        data = Investigation(
            name=entry.data.name,
            about=about,
            date_time=now,
            symptom_ids=[entry_id] if about == "symptom" else [],
            condition_ids=[entry_id] if about == "condition" else [],
            appointment_ids=[entry_id] if about == "appointment" else [],
            model=investigator.model,
            turns=[Turn(FIRST_TURN, None, asked)],
        )
        investigation_id = await investigator.create(
            twin_id, entry_id, asked, account.language
        )
        record = HealthRecord(
            id=investigation_id,
            data=data,
            created_at=now,
            updated_at=now,
            created_by=AGENT,
            updated_by=AGENT,
        )
        try:
            await self._health.add(twin_id, record)
        except BaseException:
            await investigator.delete(twin_id, investigation_id)
            raise
        return record

    async def explore(
        self, twin_id: str, investigation_id: str, turn_id: str, options: list[int]
    ) -> HealthRecord:
        """Open one branch per option of a turn, given by position. One that is already
        open is left as it is."""
        record, data = await self._get(twin_id, investigation_id)
        parent = _open(data, turn_id)
        if not options or not all(0 <= n < len(parent.options) for n in options):
            raise InvalidInput("invalid_input")
        opened = {turn.option for turn in data.turns if turn.parent_id == turn_id}
        names = dict.fromkeys(parent.options[number].name for number in options)
        added = [
            Turn(f"turn_{number}", turn_id, "", option=name)
            for number, name in enumerate(
                (name for name in names if name not in opened), len(data.turns) + 1
            )
        ]
        return await self._save(twin_id, record, data, [*data.turns, *added])

    async def ask(
        self, account: Account, investigation_id: str, turn_id: str, question: str
    ) -> HealthRecord:
        """Ask a question after a turn. If something already follows it, this opens
        another branch."""
        asked = _clean(question, account)
        record, data = await self._get(account.twin_id, investigation_id)
        _open(data, turn_id)
        turn = Turn(f"turn_{len(data.turns) + 1}", turn_id, asked)
        return await self._save(account.twin_id, record, data, [*data.turns, turn])

    async def merge(
        self, twin_id: str, investigation_id: str, turn_id: str, into: list[str]
    ) -> HealthRecord:
        """Set aside the branch that starts at a turn, and tell other branches, given
        by their last turn, that it is no longer relevant."""
        record, data = await self._get(twin_id, investigation_id)
        start = _open(data, turn_id)
        branch = branch_from(data.turns, turn_id)
        for merged in branch:  # an answer still to come would be for nothing
            _answered(data, merged)
        parents = [turn.parent_id for turn in data.turns]
        alone = start.parent_id is None or parents.count(start.parent_id) < 2
        if alone or start.merged_id:  # not where a branch with a subject starts
            raise InvalidInput("invalid_input")
        targets = list(dict.fromkeys(into))
        if not targets or any(end in branch or end in parents for end in targets):
            raise InvalidInput("invalid_input")
        added = [
            Turn(f"turn_{number}", _open(data, end).id, "", merged_id=turn_id)
            for number, end in enumerate(targets, len(data.turns) + 1)
        ]
        return await self._save(twin_id, record, data, [*data.turns, *added])

    async def answer(
        self, twin_id: str, investigation_id: str
    ) -> AsyncIterator[Progress | HealthRecord]:
        """Answer every turn that has no answer. Sends health data to an AI: the caller
        checks the consent first. Ends with the record, as it was saved."""
        investigator = self._available()
        _, data = await self._get(twin_id, investigation_id)
        events = investigator.answer(twin_id, investigation_id, data.turns)
        async with aclosing(events) as progress:  # type: ignore[type-var]
            async for event in progress:
                if not isinstance(event, Answered):
                    yield event
                    continue
                # Read again: this took minutes, and the user may have changed it.
                record, data = await self._get(twin_id, investigation_id)
                turns = with_answers(data.turns, event.turns)
                yield await self._save(twin_id, record, data, turns)

    async def draft_note(
        self, account: Account, investigation_id: str, turn_id: str
    ) -> tuple[Note, str | None]:
        """A note that sums up the branch ending at a turn and links to what it relied
        on, with the id of the note that this branch already has, if any. Nothing is
        saved: the user corrects it first. Sends health data to an AI: the caller
        checks the consent first."""
        investigator = self._available()
        _, data = await self._get(account.twin_id, investigation_id)
        _answered(data, turn_id)
        if any(turn.parent_id == turn_id for turn in data.turns):
            raise InvalidInput("invalid_input")  # not where the branch ends
        summary = await investigator.summarize(
            account.twin_id, investigation_id, data.turns, turn_id
        )
        records = await self._health.all(account.twin_id)
        identity = (account.name, account.email, account.birth_date)
        name = redact_identity(summary.name.strip(), *identity) or data.name
        note = Note(
            name=name[:MAX_NAME],
            description=redact_identity(summary.text.strip(), *identity)[:MAX_NOTE],
            date_time=self._clock.now(),
            investigation_ids=[investigation_id],
            turn_id=turn_id,
        )
        used = path_to(data.turns, turn_id)
        branch = branch_of(data.turns, turn_id)
        existing = next(
            (
                record.id
                for record in records
                if isinstance(record.data, Note)
                and investigation_id in record.data.investigation_ids
                and record.data.turn_id in branch
            ),
            None,
        )
        return replace(note, **_sources(data, used, records)), existing

    def _available(self) -> Investigator:
        if self._investigator is None:
            raise Unavailable("agent_disabled")
        return self._investigator()

    async def _get(
        self, twin_id: str, investigation_id: str
    ) -> tuple[HealthRecord, Investigation]:
        record = await self._health.get(twin_id, investigation_id)
        if record is None or not isinstance(record.data, Investigation):
            raise NotFound("not_found")
        return record, record.data

    async def _save(
        self,
        twin_id: str,
        record: HealthRecord,
        data: Investigation,
        turns: list[Turn],
    ) -> HealthRecord:
        if len(turns) > MAX_TURNS:
            raise InvalidState("too_many_turns")
        saved = replace(
            record,
            data=replace(data, turns=turns),
            updated_at=self._clock.now(),
            updated_by=AGENT,
        )
        if not await self._health.replace(twin_id, saved):
            raise NotFound("not_found")
        return saved


def _clean(question: str, account: Account) -> str:
    """The question, without what identifies its author: it goes to an AI."""
    if not question.strip() or len(question) > MAX_QUESTION:
        raise InvalidInput("invalid_input")
    return redact_identity(
        question.strip(), account.name, account.email, account.birth_date
    )


def _sources(
    data: Investigation, turns: list[Turn], records: list[HealthRecord]
) -> dict[str, Any]:
    """Links of a note to the entry of a discussion and to what its answers used, in
    the entries that still exist."""
    used = [*data.symptom_ids, *data.condition_ids, *data.appointment_ids]
    for turn in turns:
        used += [link for option in turn.options for link in option.evidence]
        used += [
            source.id
            for step in turn.steps
            if step.tool in _OPENING_TOOLS
            for source in step.sources
            if source.id
        ]
    kinds = {record.id: record.data.kind for record in records}
    found: dict[str, list[str]] = {name: [] for name in _NOTE_LINKS.values()}
    for link in dict.fromkeys(used):
        if name := _NOTE_LINKS.get(kinds.get(link, "")):
            found[name].append(link)
    return {name: ids[:MAX_LINKS] for name, ids in found.items()}


def _answered(data: Investigation, turn_id: str) -> Turn:
    for turn in data.turns:
        if turn.id == turn_id and turn.answer is not None:
            return turn
    raise NotFound("not_found")


def _open(data: Investigation, turn_id: str) -> Turn:
    """An answered turn that something can still follow."""
    turn = _answered(data, turn_id)
    if turn_id in set_aside(data.turns):
        raise InvalidState("branch_set_aside")
    return turn
