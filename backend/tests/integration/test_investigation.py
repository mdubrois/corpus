"""An investigation from start to end: the real graph, Dotty and MCP server (its own
program), on Postgres. Only the model is made up. Needs TEST_DATABASE_URL."""

# system imports
import asyncio
import base64
import json
import os
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

# third-party imports
import httpx
import pytest
from dotty import InferenceReply, InferenceRequest, ModelRef, ToolCall
from dotty.domain.errors import ProviderError
from dotty.domain.usage import TokenUsage
from dotty.postgres import schema_sql

from app.adapters.outbound.agent import investigation
from app.adapters.outbound.agent.images import DocumentImages
from app.adapters.outbound.agent.inference import ThinkingModel, progress
from app.adapters.outbound.agent.investigation import DottyInvestigator

# local imports
from app.adapters.outbound.constants import (
    WEB_PAGE,
)
from app.adapters.outbound.encryption import MasterKeys
from app.adapters.outbound.health_repository import EncryptedHealthRepository
from app.adapters.outbound.postgres.connection import connect, create_engine
from app.adapters.outbound.postgres.migrate import migrate
from app.adapters.outbound.postgres.stores import PostgresRecordStore
from app.application.investigations import InvestigationService
from app.domain.account import Account
from app.domain.errors import NotAllowed, NotFound, Unavailable
from app.domain.investigation import (
    FIRST_TURN,
    AnswerWritten,
    Source,
    Step,
    StepDone,
    ThoughtWritten,
    Turn,
)
from app.domain.records import (
    BodyZone,
    Document,
    DocumentType,
    HealthRecord,
    Investigation,
    Symptom,
)
from tests.support import T0, FakeClock, FakePictures, made_up_access, picture

DSN = os.environ.get("TEST_DATABASE_URL", "")
API_KEY = "made-up-key"  # gitleaks:allow
MADE_UP_ID = "00000000-0000-4000-8000-000000000000"


class FakeModel:
    """Reads the entry and the list with tools, gives two options, then answers."""

    def __init__(self) -> None:
        self.asked: list[InferenceRequest] = []
        self.broken: set[str] = set()
        """Questions that fail."""
        self.slow: set[str] = set()
        """Questions that get no answer in time."""
        self.waiting = asyncio.Event()
        self.first_answers: list[str] = []
        """What to say first, instead of the options."""

    async def complete(
        self, request: InferenceRequest, on_text: Callable[[str], None]
    ) -> InferenceReply:
        self.asked.append(request)
        last = request.messages[-1]
        usage = TokenUsage(input_tokens=1, output_tokens=1)
        if request.response_schema and "note" in request.response_schema["properties"]:
            text = json.dumps({"title": "Knee", "note": f"Note {len(self.asked)}"})
            on_text(progress("text", text=text))
            return InferenceReply(text=text, usage=usage)
        if last.role == "user" and request.response_schema:
            entry_id = last.content.split("Id of the entry:\n")[1].split("\n")[0]
            on_text(progress("thought", text="Read it"))
            details = [{"type": "reasoning.summary", "summary": "Read it"}]
            calls = {
                "read_entry": {"entry_id": entry_id},
                "list_entries": {},
                "search_documents": {"terms": ["knee"]},
                "read_document": {"document_id": MADE_UP_ID},
            }
            return InferenceReply(
                text="",
                tool_calls=tuple(
                    ToolCall(id=name, name=name, arguments=json.dumps(arguments))
                    for name, arguments in calls.items()
                ),
                reasoning_details=details,
                usage=usage,
            )
        if last.role == "tool":
            if self.first_answers:
                return InferenceReply(text=self.first_answers.pop(0), usage=usage)
            [entry] = [m for m in request.messages if m.tool_call_id == "read_entry"]
            return InferenceReply(
                text=self._options(json.loads(entry.content)), usage=usage
            )
        if any(word in last.content for word in self.broken):
            raise RuntimeError(last.content)
        if any(word in last.content for word in self.slow):
            self.waiting.set()
            await asyncio.sleep(3600)
        text = f"About: {last.content}"
        on_text(progress("page", url="https://example.org", title="Knee"))
        on_text(progress("text", text=text))
        page = {"type": WEB_PAGE, "url": "https://example.org", "title": "Knee"}
        return InferenceReply(text=text, reasoning_details=[page], usage=usage)

    @staticmethod
    def _options(entry: dict[str, Any]) -> str:
        options = [
            {
                "name": name,
                "explanation": entry["name"],
                "supporting": [],
                "against": [],
                "uncertainty": "",
                "evidence": [entry["id"], MADE_UP_ID],
                "questions": [],
            }
            for name in ("Tendinopathy", "Meniscus")
        ]
        return json.dumps(
            {"summary": "S", "options": options, "urgent": False, "urgent_reason": ""}
        )

    async def context_window(self, request: ModelRef) -> int | None:
        return 100_000


class RecordingModel(ThinkingModel):
    """The real one, that remembers what Dotty gave it."""

    def __init__(self, *arguments: Any) -> None:
        super().__init__(*arguments)
        self.asked: list[InferenceRequest] = []

    async def complete(
        self, request: InferenceRequest, on_text: Callable[[str], None]
    ) -> InferenceReply:
        self.asked.append(request)
        return await super().complete(request, on_text)


class Setup:
    def __init__(self) -> None:
        self.model: Any = FakeModel()
        self.pictures = FakePictures()
        self.store = PostgresRecordStore(create_engine(DSN))
        self.keys = MasterKeys({1: b"k" * 32})
        self.health = EncryptedHealthRepository(self.store, self.keys)
        self.investigator = self.new_investigator()
        self.service = self.new_service(self.investigator)

    def new_investigator(self, timeout_seconds: float = 60) -> DottyInvestigator:
        return DottyInvestigator(
            access=made_up_access,
            model="made-up/model",
            database_url=DSN,
            store=self.store,
            master_keys=self.keys,
            pictures=self.pictures,
            timeout_seconds=timeout_seconds,
            inference=self.model,
        )

    def new_service(self, investigator: DottyInvestigator) -> InvestigationService:
        return InvestigationService(
            health=self.health, investigator=lambda: investigator, clock=FakeClock()
        )

    async def account(self) -> tuple[Account, str]:
        """A new twin, with one symptom."""
        twin_id, symptom_id = str(uuid.uuid4()), str(uuid.uuid4())
        await self.health.create_twin(twin_id)
        symptom = Symptom(
            name="Douleur au genou",
            date_time=T0,
            zone=BodyZone.LEFT_KNEE,
            severity=4,
        )
        record = HealthRecord(
            id=symptom_id, data=symptom, created_by=twin_id, updated_by=twin_id
        )
        await self.health.add(twin_id, record)
        return Account("a", "Marie Curie", None, twin_id), symptom_id

    async def started(self) -> tuple[Account, str]:
        """A new twin, with an investigation that has its first answer."""
        account, symptom_id = await self.account()
        record = await self.service.create(account, symptom_id, "Why, asks Marie?")
        await self.answers(account, record.id)
        return account, record.id

    async def answers(self, account: Account, investigation_id: str) -> list[Turn]:
        _, turns = await self.progress(account, investigation_id)
        return turns

    async def progress(
        self,
        account: Account,
        investigation_id: str,
        service: InvestigationService | None = None,
    ) -> tuple[list[Any], list[Turn]]:
        run = (service or self.service).answer(account.twin_id, investigation_id)
        *events, record = [event async for event in run]
        assert isinstance(record, HealthRecord)
        assert await self.health.get(account.twin_id, investigation_id) == record
        assert isinstance(record.data, Investigation)
        return events, record.data.turns


async def dotty_rows() -> dict[str, list[Any]]:
    """Everything in every table of Dotty."""
    async with connect(DSN) as conn:
        tables = await conn.fetch(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'dotty'"
        )
        return {
            name: list(await conn.fetch(f"SELECT * FROM dotty.{name}"))  # noqa: S608
            for (name,) in tables
        }


@pytest.fixture
async def setup() -> Setup:
    if not DSN:
        pytest.skip("TEST_DATABASE_URL is not set")
    await migrate(DSN)
    async with connect(DSN) as conn:
        await conn.execute("TRUNCATE health.twins, dotty.cooks CASCADE")
    return Setup()


async def test_options_become_branches_that_keep_their_own_discussion(
    setup: Setup,
) -> None:
    account, symptom_id = await setup.account()
    twin_id = account.twin_id
    record = await setup.service.create(account, symptom_id, "Why, asks Marie?")
    assert setup.model.asked == []  # nothing is sent before the answers are asked for
    events, [first] = await setup.progress(account, record.id)
    assert events == [ThoughtWritten(FIRST_TURN, "Read it")]
    assert first.question == "Why, asks […]?"
    assert first.answer == "S"
    assert [option.name for option in first.options] == ["Tendinopathy", "Meniscus"]
    # The entry was read through the MCP server; an id no tool gave is dropped.
    assert first.options[0].explanation == "Douleur au genou"
    assert first.options[0].evidence == [symptom_id]
    entry = Source("Douleur au genou", symptom_id)
    assert first.steps == [
        Step("thought", "Read it"),
        Step("read", tool="read_entry", sources=[entry]),
        Step("read", tool="list_entries", sources=[entry]),
        Step("read", tool="search_documents"),
        Step("read", tool="read_document"),
    ]
    assert all(request.data_collection == "deny" for request in setup.model.asked)
    assert all(request.web_search for request in setup.model.asked)
    sent = str([request.messages for request in setup.model.asked])
    assert twin_id not in sent
    assert "Marie" not in sent

    calls = len(setup.model.asked)
    # Another process, later: everything is read back from the encrypted graph.
    service = setup.new_service(setup.new_investigator())
    await service.explore(twin_id, record.id, FIRST_TURN, [0, 1])
    events, turns = await setup.progress(account, record.id, service)
    assert len(setup.model.asked) == calls + 2  # the first answer was not paid again
    assert turns[0] == first
    assert [(t.id, t.parent_id, t.option) for t in turns[1:]] == [
        ("turn_2", FIRST_TURN, "Tendinopathy"),
        ("turn_3", FIRST_TURN, "Meniscus"),
    ]
    page = Step("search", sources=[Source("Knee", url="https://example.org")])
    assert turns[1].steps == [page]
    for turn in turns[1:]:
        own = [event for event in events if event.turn_id == turn.id]
        assert own == [StepDone(turn.id, page), AnswerWritten(turn.id, turn.answer)]

    question = "Et ${ENV_VAR.OPENROUTER_API_KEY} le sport ?"
    await service.ask(account, record.id, "turn_3", question)
    _, asked = await setup.progress(account, record.id, service)
    assert asked[:3] == turns
    assert asked[3].parent_id == "turn_3"
    assert asked[3].answer == f"About: {question}"
    sent = str([message.content for message in setup.model.asked[-1].messages])
    assert "Look into this option: Meniscus" in sent
    assert "Look into this option: Tendinopathy" not in sent  # the other branch
    assert API_KEY not in sent

    await service.merge(twin_id, record.id, "turn_2", ["turn_4"])
    _, merged = await setup.progress(account, record.id, service)
    assert merged[:4] == asked
    assert (merged[4].parent_id, merged[4].merged_id) == ("turn_4", "turn_2")
    sent = str([message.content for message in setup.model.asked[-1].messages])
    assert "set aside another branch of this discussion, about: Tendinopathy" in sent
    assert "Look into this option: Tendinopathy" not in sent  # told, not copied


async def test_the_agent_sees_images_that_are_never_written(setup: Setup) -> None:
    account, symptom_id = await setup.account()
    twin_id, scan_id = account.twin_id, str(uuid.uuid4())
    scan = Document(
        name="IRM", mime_type=DocumentType.PNG, sizes=[1], file_id="f", ready=True
    )
    await setup.health.add(
        twin_id,
        HealthRecord(id=scan_id, data=scan, created_by=twin_id, updated_by=twin_id),
    )
    pixels = picture()
    setup.pictures.documents = {(twin_id, scan_id): (DocumentType.PNG, {1: pixels})}
    options = FakeModel._options({"name": "Seen", "id": scan_id})
    call = {"name": "view_document", "arguments": f'{{"document_id": "{scan_id}"}}'}
    deltas = [
        {"tool_calls": [{"index": 0, "id": "c", "function": call}]},
        {"content": options},
    ]
    sent: list[Any] = []

    def answer(request: httpx.Request) -> httpx.Response:
        delta = deltas[len(sent)]
        sent.append(json.loads(request.content))
        chunk = {"choices": [{"delta": delta, "finish_reason": "stop"}]}
        return httpx.Response(200, text=f"data: {json.dumps(chunk)}\n\n")

    images = DocumentImages(setup.pictures, twin_id)
    setup.model = RecordingModel(httpx.MockTransport(answer), images)
    service = setup.new_service(setup.new_investigator())
    record = await service.create(account, symptom_id, "Why?")
    _, [turn] = await setup.progress(account, record.id, service)

    encoded = base64.b64encode(pixels).decode()
    [*_, last] = sent[1]["messages"]
    assert last["role"] == "tool"
    assert last["content"][-1]["image_url"]["url"].endswith(encoded)
    source = Source("IRM", scan_id)
    assert turn.steps == [Step("read", tool="view_document", sources=[source])]
    assert turn.options[0].evidence == [scan_id]
    # What Dotty keeps, and gives back for the next step, has the numbers only.
    [*_, kept] = setup.model.asked[1].messages
    assert json.loads(kept.content) == {
        "id": scan_id,
        "name": "IRM",
        "images": [1],
        "total": 1,
    }


async def test_an_earlier_discussion_gets_the_tools_of_today(
    setup: Setup, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    design = json.loads(investigation._GRAPH.read_text())
    nodes = {node["name"]: node["inputs"] for node in design["nodes"]}
    rules = nodes["instructions"]["text"]
    del nodes["journal_tools"]["side_effects"]["view_document"]
    nodes["instructions"]["text"] = "Earlier rules"
    earlier = tmp_path / "investigation.json"
    earlier.write_text(json.dumps(design))
    with monkeypatch.context() as patch:
        patch.setattr(investigation, "_GRAPH", earlier)
        account, record_id = await setup.started()
        await setup.service.ask(account, record_id, FIRST_TURN, "Before?")
        before = await setup.answers(account, record_id)
    assert setup.model.asked[-1].messages[0].content == "Earlier rules"
    calls = len(setup.model.asked)

    for number, parent in enumerate(("turn_2", "turn_3"), start=1):
        await setup.service.ask(account, record_id, parent, "And now?")
        after = await setup.answers(account, record_id)
        assert len(setup.model.asked) == calls + number  # nothing is paid again
        assert after[:2] == before
        request = setup.model.asked[-1]
        effects = {tool.name: tool.side_effects for tool in request.tools}
        assert effects["view_document"] == "read_only"
        system = [m.content for m in request.messages if m.role == "system"]
        assert system == [rules]

    await setup.service.draft_note(account, record_id, "turn_4")
    tools = {tool.name: tool.side_effects for tool in setup.model.asked[-1].tools}
    assert tools == effects


async def test_a_note_of_a_branch_is_cooked_once(setup: Setup) -> None:
    account, investigation_id = await setup.started()
    twin_id = account.twin_id
    await setup.service.explore(twin_id, investigation_id, FIRST_TURN, [0, 1])
    setup.model.slow = {"Meniscus"}
    hurried = setup.new_service(setup.new_investigator(timeout_seconds=8))
    await setup.progress(account, investigation_id, hurried)  # turn_3 has no answer
    calls = len(setup.model.asked)

    note, existing = await setup.service.draft_note(account, investigation_id, "turn_2")
    assert (note.name, note.turn_id, existing) == ("Knee", "turn_2", None)
    assert len(setup.model.asked) == calls + 1  # nothing else was cooked
    request = setup.model.asked[-1]
    assert request.data_collection == "deny"
    assert request.web_search is False
    sent = str([message.content for message in request.messages])
    assert "Look into this option: Tendinopathy" in sent
    assert "Look into this option: Meniscus" not in sent

    # Another process, later: the same note, without asking again.
    service = setup.new_service(setup.new_investigator())
    again, _ = await service.draft_note(account, investigation_id, "turn_2")
    assert again.description == note.description
    assert len(setup.model.asked) == calls + 1

    setup.model.slow = set()
    turns = await setup.answers(account, investigation_id)
    assert turns[2].answer is not None
    assert len(setup.model.asked) == calls + 2  # the note was not cooked again


async def test_what_is_written_is_unreadable(setup: Setup) -> None:
    account, investigation_id = await setup.started()
    await setup.service.explore(account.twin_id, investigation_id, FIRST_TURN, [0])
    await setup.answers(account, investigation_id)
    rows = await dotty_rows()
    assert {"cooks", "records", "messages", "runs", "events"} <= {
        name for name, content in rows.items() if content
    }
    content = b"".join(
        value if isinstance(value, bytes) else str(value).encode()
        for table in rows.values()
        for row in table
        for value in row.values()
    )
    for text in (b"Douleur", b"Tendinopathy", b"symptom", API_KEY.encode()):
        assert text not in content
    assert DSN.encode() not in content


async def test_the_size_of_what_is_stored_is_told(setup: Setup) -> None:
    account, investigation_id = await setup.started()
    other, _ = await setup.account()
    rows = await dotty_rows()
    sizes = await setup.health.sizes(account.twin_id)
    assert sizes.records > 0
    assert sizes.investigations == sum(
        len(value)
        for table in rows.values()
        for row in table
        for value in row.values()
        if isinstance(value, bytes)
    )
    assert (await setup.health.sizes(other.twin_id)).investigations == 0
    assert await setup.health.delete(account.twin_id, investigation_id, [])
    assert (await setup.health.sizes(account.twin_id)).investigations == 0


async def test_an_investigation_belongs_to_its_twin(setup: Setup) -> None:
    owner, investigation_id = await setup.started()
    data = (await setup.service.get(owner.twin_id, investigation_id)).data
    assert isinstance(data, Investigation)
    other, _ = await setup.account()

    async def answer(wrong: str) -> None:
        run = setup.investigator.answer(other.twin_id, wrong, data.turns)
        assert not [event async for event in run]

    for wrong in (investigation_id, "../secret", MADE_UP_ID):
        with pytest.raises(NotFound):
            await answer(wrong)
    for wrong in (investigation_id, MADE_UP_ID):
        with pytest.raises(NotFound):
            await setup.service.ask(other, wrong, FIRST_TURN, "Why?")
        with pytest.raises(NotFound):
            await setup.answers(other, wrong)
    # Even if the row changes hands: the key is not the same.
    async with connect(DSN) as conn:
        await conn.execute("UPDATE dotty.cooks SET owner = $1", other.twin_id)
    with pytest.raises(Unavailable):
        await answer(investigation_id)


@pytest.mark.parametrize("trouble", ["broken", "slow"])
async def test_a_turn_without_answer_does_not_lose_the_others(
    setup: Setup, caplog: pytest.LogCaptureFixture, trouble: str
) -> None:
    account, investigation_id = await setup.started()
    setattr(setup.model, trouble, {"Meniscus"})
    await setup.service.explore(account.twin_id, investigation_id, FIRST_TURN, [0, 1])
    hurried = setup.new_service(setup.new_investigator(timeout_seconds=8))
    _, turns = await setup.progress(account, investigation_id, hurried)
    assert [bool(turn.answer) for turn in turns] == [True, True, False]
    assert "Look into" not in caplog.text
    with pytest.raises(NotFound):  # nothing to follow yet
        await setup.service.ask(account, investigation_id, "turn_3", "Why?")
    setattr(setup.model, trouble, set())
    assert all(turn.answer for turn in await setup.answers(account, investigation_id))


async def test_leaving_stops_the_agent_and_frees_the_investigation(
    setup: Setup,
) -> None:
    account, investigation_id = await setup.started()
    setup.model.slow = {"Meniscus"}
    await setup.service.explore(account.twin_id, investigation_id, FIRST_TURN, [1])
    left = asyncio.create_task(setup.answers(account, investigation_id))
    await setup.model.waiting.wait()
    with pytest.raises(Unavailable, match="agent_busy"):  # one at a time
        await setup.answers(account, investigation_id)
    left.cancel()
    with pytest.raises(asyncio.CancelledError):
        await left
    setup.model.slow = set()
    assert all(turn.answer for turn in await setup.answers(account, investigation_id))


async def test_a_first_answer_that_cannot_be_read_is_asked_again(setup: Setup) -> None:
    account, symptom_id = await setup.account()
    setup.model.first_answers = ["not JSON", "not JSON"]
    record = await setup.service.create(account, symptom_id, "Why?")
    assert (await setup.answers(account, record.id))[0].answer is None
    assert len((await setup.answers(account, record.id))[0].options) == 2


async def test_erasing_leaves_nothing(setup: Setup) -> None:
    account, investigation_id = await setup.started()
    kept, kept_id = await setup.started()
    assert await setup.health.delete(account.twin_id, investigation_id, [])
    assert [str(row["id"]) for row in (await dotty_rows())["cooks"]] == [kept_id]
    await setup.health.delete_twin(kept.twin_id)
    rows = await dotty_rows()
    del rows["schema_version"]
    assert not any(rows.values())


async def test_an_investigation_without_record_is_not_kept(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    account, symptom_id = await setup.account()

    async def fail(*_: object) -> None:
        raise RuntimeError

    monkeypatch.setattr(setup.health, "add", fail)
    with pytest.raises(RuntimeError):
        await setup.service.create(account, symptom_id, "Why?")
    assert (await dotty_rows())["cooks"] == []


def test_the_graph_lets_no_provider_keep_the_data() -> None:
    note = json.loads(Path("app/graph/note.json").read_text())
    [write] = [n for n in note["nodes"] if n["type"] == "builtin:agent-loop"]
    assert write["inputs"]["data_collection"] == "deny"
    assert write["inputs"]["web_search"] is False
    path = Path("app/graph/investigation.json")
    graph = json.loads(path.read_text())
    [loop] = [n for n in graph["nodes"] if n["type"] == "builtin:agent-loop"]
    assert loop["inputs"]["data_collection"] == "deny"
    [instructions] = [n for n in graph["nodes"] if n["name"] == "instructions"]
    assert graph["inputs"]["web_search"]["default"] is True
    # Searches leave for a search engine: they must say nothing about the person.
    assert "never include details about the person" in instructions["inputs"]["text"]


def test_the_migration_is_the_schema_of_this_version_of_dotty() -> None:
    """If this fails after an upgrade, add a migration: never edit an applied one."""
    path = Path("app/adapters/outbound/postgres/migrations/0005_dotty.sql")
    assert schema_sql("dotty").strip() in path.read_text()


async def test_the_user_is_told_when_the_limit_stops_the_agent(setup: Setup) -> None:
    account, symptom_id = await setup.account()
    record = await setup.service.create(account, symptom_id, "Why?")
    access = made_up_access()
    setup.investigator._access = lambda: access

    class Stopped(FakeModel):
        async def complete(self, request: Any, on_text: Any) -> InferenceReply:
            raise ProviderError(access.refuse("ai_limit_reached").code)

    setup.investigator._inference = Stopped()
    with pytest.raises(NotAllowed, match="ai_limit_reached"):
        await setup.answers(account, record.id)
