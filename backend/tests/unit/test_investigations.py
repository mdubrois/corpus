"""The use case of investigations, with a made-up investigator."""

# system imports
import io
import json
import zipfile
from dataclasses import replace
from typing import Any

# third-party imports
import pytest

# local imports
from app.adapters.outbound.encryption import MasterKeys
from app.adapters.outbound.health_repository import EncryptedHealthRepository
from app.adapters.outbound.memory.stores import InMemoryRecordStore
from app.application.export import build_archive
from app.application.investigations import InvestigationService
from app.application.twin import TwinService
from app.domain.account import Account
from app.domain.errors import InvalidInput, InvalidState, NotFound, Unavailable
from app.domain.investigation import (
    FIRST_TURN,
    MAX_TURNS,
    Turn,
    set_aside,
    with_answers,
)
from app.domain.records import (
    Appointment,
    BodyZone,
    Condition,
    HealthRecord,
    Investigation,
    Note,
    Symptom,
)
from tests.support import T0, FakeClock, FakeInvestigator

TWIN = "11111111-1111-4111-8111-111111111111"
SYMPTOM_ID = "22222222-2222-4222-8222-222222222222"
NOTE_ID = "33333333-3333-4333-8333-333333333333"
CONDITION_ID = "55555555-5555-4555-8555-555555555555"
VISIT_ID = "66666666-6666-4666-8666-666666666666"
HIDDEN_ID = "77777777-7777-4777-8777-777777777777"
MARIE = Account("a", "Marie Curie", "marie@example.com", TWIN)


class Setup:
    def __init__(self) -> None:
        self.health = EncryptedHealthRepository(
            InMemoryRecordStore(), MasterKeys({1: b"k" * 32})
        )
        self.investigator = FakeInvestigator()
        self.service = InvestigationService(
            health=self.health,
            investigator=lambda: self.investigator,
            clock=FakeClock(),
        )

    async def start(self, entry_id: str = SYMPTOM_ID) -> HealthRecord:
        return await self.service.create(MARIE, entry_id, "Why?")

    async def answer(self, investigation_id: str) -> Investigation:
        run = self.service.answer(TWIN, investigation_id)
        *_, record = [event async for event in run]
        assert isinstance(record, HealthRecord)
        return data(record)


def data(record: HealthRecord | None) -> Investigation:
    assert record
    assert isinstance(record.data, Investigation)
    return record.data


@pytest.fixture
async def setup() -> Setup:
    setup = Setup()
    await setup.health.create_twin(TWIN)
    entries = {
        SYMPTOM_ID: Symptom(
            name="Pain", date_time=T0, zone=BodyZone.LEFT_KNEE, severity=4
        ),
        CONDITION_ID: Condition(name="Asthma", start_date=T0.date()),
        NOTE_ID: Note(name="Note", date_time=T0),
        VISIT_ID: Appointment(
            name="Dr Roux", date_time=T0, condition_ids=[CONDITION_ID]
        ),
        HIDDEN_ID: Appointment(name="Dr Roux", date_time=T0, hidden=True),
    }
    for record_id, entry in entries.items():
        await setup.health.add(
            TWIN,
            HealthRecord(id=record_id, data=entry, created_by=TWIN, updated_by=TWIN),
        )
    return setup


async def test_starts_from_some_kinds_of_entries_only(setup: Setup) -> None:
    for wrong in (NOTE_ID, HIDDEN_ID, TWIN):
        with pytest.raises(NotFound):
            await setup.start(wrong)
    symptom = data(await setup.start())
    assert (symptom.about, symptom.name) == ("symptom", "Pain")
    assert (symptom.symptom_ids, symptom.condition_ids) == ([SYMPTOM_ID], [])
    condition = data(await setup.start(CONDITION_ID))
    assert (condition.about, condition.name) == ("condition", "Asthma")
    assert (condition.symptom_ids, condition.condition_ids) == ([], [CONDITION_ID])
    visit = data(await setup.start(VISIT_ID))
    assert (visit.about, visit.name) == ("appointment", "Dr Roux")
    assert (visit.condition_ids, visit.appointment_ids) == ([], [VISIT_ID])


async def test_a_question_does_not_name_its_author(setup: Setup) -> None:
    record = await setup.service.create(MARIE, SYMPTOM_ID, "Marie, marie@example.com?")
    assert setup.investigator.created[0][0] == "[…], […]?"
    await setup.answer(record.id)
    record = await setup.service.ask(MARIE, record.id, FIRST_TURN, "And Curie?")
    assert data(record).turns[1].question == "And […]?"


async def test_what_was_asked_is_kept_when_the_agent_fails(setup: Setup) -> None:
    record = await setup.start()
    setup.investigator.fails = True
    with pytest.raises(Unavailable):
        await setup.answer(record.id)
    assert data(await setup.service.get(TWIN, record.id)).turns[0].question == "Why?"
    setup.investigator.fails = False
    assert (await setup.answer(record.id)).turns[0].answer == "Answer"


async def test_each_option_opens_one_branch(setup: Setup) -> None:
    record = await setup.start()
    explore, ask = setup.service.explore, setup.service.ask
    with pytest.raises(NotFound):  # no answer yet
        await explore(TWIN, record.id, FIRST_TURN, [0])
    await setup.answer(record.id)
    for numbers in ([], [2], [-1]):
        with pytest.raises(InvalidInput):
            await explore(TWIN, record.id, FIRST_TURN, numbers)
    await explore(TWIN, record.id, FIRST_TURN, [1, 1])
    turns = data(await explore(TWIN, record.id, FIRST_TURN, [0, 1])).turns
    assert [(turn.id, turn.option) for turn in turns[1:]] == [
        ("turn_2", "Meniscus"),
        ("turn_3", "Tendinopathy"),
    ]
    await setup.answer(record.id)
    turns = data(await ask(MARIE, record.id, "turn_2", " And sport? ")).turns
    assert turns[3] == Turn("turn_4", "turn_2", "And sport?")


async def test_a_branch_set_aside_is_told_to_others(setup: Setup) -> None:
    record = await setup.start()
    await setup.answer(record.id)
    ask, merge = setup.service.ask, setup.service.merge
    await setup.service.explore(TWIN, record.id, FIRST_TURN, [0, 1])
    with pytest.raises(NotFound):  # not answered yet
        await merge(TWIN, record.id, "turn_2", ["turn_3"])
    await setup.answer(record.id)
    await ask(MARIE, record.id, FIRST_TURN, "And sport?")  # turn_4
    await ask(MARIE, record.id, "turn_2", "Since when?")  # turn_5
    await setup.answer(record.id)
    for start, into in [
        ("turn_2", []),
        ("turn_2", ["turn_5"]),  # into itself
        ("turn_2", [FIRST_TURN]),  # not the end of a branch
        ("turn_5", ["turn_3"]),  # not the start of one
        (FIRST_TURN, ["turn_3"]),
    ]:
        with pytest.raises(InvalidInput):
            await merge(TWIN, record.id, start, into)
    turns = data(await merge(TWIN, record.id, "turn_2", ["turn_3", "turn_4"])).turns
    assert turns[5:] == [
        Turn("turn_6", "turn_3", "", merged_id="turn_2"),
        Turn("turn_7", "turn_4", "", merged_id="turn_2"),
    ]
    assert set_aside(turns) == {"turn_2", "turn_5"}
    await setup.answer(record.id)
    for turn_id in ("turn_2", "turn_5"):
        with pytest.raises(InvalidState, match="branch_set_aside"):
            await ask(MARIE, record.id, turn_id, "Why?")
    with pytest.raises(InvalidState, match="branch_set_aside"):  # nor into it
        await merge(TWIN, record.id, "turn_3", ["turn_5"])
    with pytest.raises(InvalidState, match="branch_set_aside"):  # nor twice
        await merge(TWIN, record.id, "turn_2", ["turn_6"])
    await ask(MARIE, record.id, "turn_6", "And now?")


async def test_refuses_what_does_not_exist(setup: Setup) -> None:
    record = await setup.start()
    await setup.answer(record.id)
    ask = setup.service.ask
    for question in (" ", "x" * 2001):
        with pytest.raises(InvalidInput):
            await ask(MARIE, record.id, FIRST_TURN, question)
    with pytest.raises(NotFound):
        await ask(MARIE, record.id, "turn_9", "Why?")
    with pytest.raises(NotFound):
        await ask(MARIE, NOTE_ID, FIRST_TURN, "Why?")
    with pytest.raises(NotFound):
        await setup.service.get(TWIN, NOTE_ID)
    for _ in range(MAX_TURNS - 1):
        await ask(MARIE, record.id, FIRST_TURN, "Why?")
    with pytest.raises(InvalidState, match="too_many_turns"):
        await ask(MARIE, record.id, FIRST_TURN, "Why?")


def test_an_answer_never_changes() -> None:
    known = [Turn("turn_1", None, "Q", answer="A"), Turn("turn_2", "turn_1", "R")]
    found = [replace(turn, answer="B") for turn in known]
    assert [t.answer for t in with_answers(known, found)] == ["A", "B"]
    assert with_answers(known, [replace(known[0], answer=None)]) == known


async def test_deleting_the_entry_keeps_the_investigation(setup: Setup) -> None:
    record = await setup.start()
    unused: Any = None
    twins = TwinService(
        health=setup.health,
        medications=[],
        agent=None,
        clock=FakeClock(),
        secrets=unused,
    )
    page = await twins.list_records(TWIN, kind=None, limit=10, offset=0)
    assert record.id not in {found.id for found in page.items}
    assert len(page.items) == 4
    await twins.delete_record(TWIN, SYMPTOM_ID)
    assert (await setup.answer(record.id)).symptom_ids == []


async def test_the_export_has_the_whole_discussion(setup: Setup) -> None:
    record = await setup.start()
    await setup.answer(record.id)
    unused: Any = None
    records = await setup.health.all(TWIN)
    pieces = [piece async for piece in build_archive(TWIN, records, T0, unused)]
    with zipfile.ZipFile(io.BytesIO(b"".join(pieces))) as archive:
        assert "investigation.csv" in archive.namelist()
        rows = json.loads(archive.read("corpus.json"))["records"]
    [row] = [row for row in rows if row["kind"] == "investigation"]
    [turn] = row["turns"]
    assert turn["answer"] == "Answer"
    assert turn["steps"][0]["text"] == "Thinking"
    assert turn["options"][0]["name"] == "Tendinopathy"
