"""What the MCP server gives to a model, and what it keeps from it."""

# system imports
import json
from datetime import timedelta
from typing import Any

# third-party imports
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

# local imports
from app.adapters.inbound.mcp_server import build_server
from app.adapters.outbound.encryption import MasterKeys
from app.adapters.outbound.health_repository import (
    EncryptedHealthRepository,
    SingleTwinHealthRepository,
    open_twin_key,
)
from app.adapters.outbound.memory.stores import InMemoryRecordStore
from app.adapters.outbound.system import SystemSecrets
from app.application.journal import TEXT_PAGE, JournalReader
from app.application.twin import TwinService
from app.domain.records import (
    AGENT,
    Activity,
    Analysis,
    Appointment,
    BodyPin,
    BodyZone,
    Condition,
    DailyHeartRate,
    DailySleep,
    DailySummary,
    DailyWeight,
    Document,
    DocumentType,
    HealthRecord,
    Note,
    RecordData,
    Sport,
    Symptom,
)
from tests.support import T0, FakeClock

TWIN, OTHER = "twin-one", "twin-two"


class Journal:
    """Two twins in one store, and a client of the MCP server of the first."""

    def __init__(self) -> None:
        self.store = InMemoryRecordStore()
        self.keys = MasterKeys({1: b"a" * 32})
        self.health = EncryptedHealthRepository(self.store, self.keys)
        self.count = 0

    async def add(self, data: RecordData, twin: str = TWIN) -> str:
        self.count += 1
        record = HealthRecord(
            id=f"id-{self.count}",
            data=data,
            created_by=twin,
            updated_by=twin,
            created_at=T0,
        )
        await self.health.add(twin, record)
        return record.id

    async def client(self) -> Client[Any]:
        key = await open_twin_key(self.store, self.keys, TWIN)
        assert key is not None
        health = SingleTwinHealthRepository(self.store, TWIN, key)
        twins = TwinService(
            health=health,
            medications=[],
            agent=None,
            clock=FakeClock(),
            secrets=SystemSecrets(session_secret="", identity_index_key=""),
        )
        reader = JournalReader(twins=twins, health=health, twin_id=TWIN)
        return Client(build_server(reader))


@pytest.fixture
async def journal() -> Journal:
    journal = Journal()
    await journal.health.create_twin(TWIN)
    await journal.health.create_twin(OTHER)
    return journal


def document(text: str, **values: Any) -> Document:
    return Document(
        name=values.pop("name", "Compte rendu"),
        mime_type=DocumentType.PDF,
        sizes=[10],
        file_id="secret-file",
        text=text,
        ready=values.pop("ready", True),
        **values,
    )


async def call(client: Client[Any], tool: str, **arguments: Any) -> Any:
    result = await client.call_tool(tool, arguments)
    return json.loads(result.content[0].text) if result.content else []


async def test_every_tool_is_read_only(journal: Journal) -> None:
    async with await journal.client() as client:
        tools = await client.list_tools()
    assert {tool.name for tool in tools} == {
        "read_entry",
        "list_entries",
        "read_metrics",
        "search_documents",
        "read_document",
        "view_document",
    }
    assert all(tool.annotations and tool.annotations.read_only_hint for tool in tools)
    assert not any("twin" in json.dumps(tool.input_schema) for tool in tools)


async def test_internal_fields_stay_out(journal: Journal) -> None:
    condition = await journal.add(Condition(name="Tendinite", start_date=T0.date()))
    await journal.add(
        Symptom(
            name="Gêne",
            date_time=T0,
            zone=BodyZone.LEFT_KNEE,
            severity=3,
            pin=BodyPin((0.123456, 0.5, 0.06), (0.0, 0.0, 1.0)),
            condition_ids=[condition],
        )
    )
    await journal.add(
        Appointment(
            name="IRM",
            date_time=T0,
            source="google_calendar",
            source_ref="event-42",
            location="12 rue des Lilas",
        )
    )
    await journal.add(Appointment(name="Hidden one", date_time=T0, hidden=True))
    await journal.add(document("Ménisque", name="Report"))
    await journal.add(
        Analysis(
            name="Old answer",
            date_time=T0,
            description="",
            findings=[],
            questions=[],
            urgent=False,
            urgent_reason="",
            model="m",
            is_sample=False,
        )
    )
    async with await journal.client() as client:
        entries = await call(client, "list_entries")
        documents = await call(client, "list_entries", kind="document")
    assert entries["total"] == 3
    symptom = next(e for e in entries["items"] if e["kind"] == "symptom")
    assert symptom["date_time"] == "2026-01-15"
    assert symptom["condition_ids"] == [condition]
    seen = json.dumps([entries, documents])
    for hidden in (
        *(TWIN, AGENT, "0.123456", "event-42", "Lilas", "secret-file"),
        *("Hidden one", "Old answer"),
    ):
        assert hidden not in seen


async def test_another_twin_cannot_be_read(journal: Journal) -> None:
    theirs = await journal.add(document("Leur secret"), OTHER)
    async with await journal.client() as client:
        assert (await call(client, "list_entries"))["total"] == 0
        assert await call(client, "search_documents", terms=["secret"]) == []
        for tool, argument in (
            ("read_entry", "entry_id"),
            ("read_document", "document_id"),
            ("view_document", "document_id"),
        ):
            with pytest.raises(ToolError, match="not_found"):
                await client.call_tool(tool, {argument: theirs})
    key = await open_twin_key(journal.store, journal.keys, TWIN)
    assert key is not None
    mine = SingleTwinHealthRepository(journal.store, TWIN, key)
    assert await mine.all(OTHER) == []
    assert await mine.get(OTHER, theirs) is None


async def test_documents_are_found_by_any_term_and_read_in_parts(
    journal: Journal,
) -> None:
    text = "x " * TEXT_PAGE + "Fissure du ménisque interne"
    found = await journal.add(document(text))
    await journal.add(document("Cholestérol"))
    await journal.add(document("ménisque", ready=False))
    async with await journal.client() as client:
        [match] = await call(client, "search_documents", terms=["meniscus", "menisque"])
        assert match["id"] == found
        assert "ménisque interne" in match["passage"]
        read, start = "", 0
        while start is not None:
            part = await call(client, "read_document", document_id=found, start=start)
            read, start = read + part["text"], part["next_start"]
    assert read == text


async def test_only_the_numbers_of_the_images_are_given(journal: Journal) -> None:
    scan = Document(
        name="IRM",
        mime_type=DocumentType.PNG,
        sizes=[10] * 100,
        file_id="secret-file",
        text="",
        ready=True,
    )
    scan_id = await journal.add(scan)
    pdf_id = await journal.add(document("Texte"))
    async with await journal.client() as client:
        assert (await call(client, "read_entry", entry_id=scan_id))["images"] == 100
        assert "images" not in await call(client, "read_entry", entry_id=pdf_id)
        some = await call(client, "view_document", document_id=scan_id)
        assert some == {
            "id": scan_id,
            "name": "IRM",
            "images": [1, 15, 29, 43, 58, 72, 86, 100],
            "total": 100,
        }
        chosen = {"document_id": scan_id, "images": [30, 101]}
        assert (await call(client, "view_document", **chosen))["images"] == [30]
        pages = await call(client, "view_document", document_id=pdf_id)
        assert pages["images"] == list(range(1, 9))
        with pytest.raises(ToolError, match="no_such_image"):
            await client.call_tool(
                "view_document", {"document_id": scan_id, "images": [101]}
            )
        for wrong in ([0], [], list(range(1, 10))):
            with pytest.raises(ToolError):
                await client.call_tool(
                    "view_document", {"document_id": scan_id, "images": wrong}
                )


async def test_metrics_come_from_the_watch(journal: Journal) -> None:
    for days, bpm in ((2, 50), (1, 60)):
        await journal.add(
            DailySummary(
                date=(T0 - timedelta(days=days)).date(),
                source="garmin",
                heart_rate=DailyHeartRate(resting_bpm=bpm),
            )
        )
    async with await journal.client() as client:
        [series] = await call(client, "read_metrics", days=7)
    assert series["metric"] == "resting_heart_rate"
    assert (series["average"], series["change"]) == (55, 10)
    assert series["points"] == [["2026-01-13", 50], ["2026-01-14", 60]]


async def test_sleep_weight_and_activities_are_read(journal: Journal) -> None:
    await journal.add(
        DailySummary(
            date=(T0 - timedelta(days=1)).date(),
            source="garmin",
            sleep=DailySleep(duration_s=27_000, deep_s=5400, score=81),
            weight=DailyWeight(weight_kg=70.5),
        )
    )
    await journal.add(
        Activity(
            name="",
            sport=Sport.CYCLING,
            start_time=T0,
            end_time=T0,
            source="garmin",
            source_ref="hash-of-the-id",
            source_title="Village Cycling",
            source_url="https://garmin.example/555",
            average_heart_rate_bpm=140,
            training_load=90.5,
        )
    )
    async with await journal.client() as client:
        metrics = await call(client, "read_metrics", days=7)
        entries = await call(client, "list_entries", kind="activity")
    assert {series["metric"]: series["average"] for series in metrics} == {
        "sleep_hours": 7.5,
        "deep_sleep_hours": 1.5,
        "sleep_score": 81,
        "weight": 70.5,
    }
    [activity] = entries["items"]
    assert activity["sport"] == "cycling"
    assert activity["average_heart_rate_bpm"] == 140
    assert activity["training_load"] == 90.5
    for hidden in ("hash-of-the-id", "Village", "garmin.example"):
        assert hidden not in json.dumps(entries)


async def test_a_note_of_a_discussion_is_told_apart(journal: Journal) -> None:
    noted = await journal.add(
        Note(name="Knee", date_time=T0, investigation_ids=["discussion-id"])
    )
    typed = await journal.add(Note(name="Walk", date_time=T0))
    async with await journal.client() as client:
        summary = await call(client, "read_entry", entry_id=noted)
        other = await call(client, "read_entry", entry_id=typed)
    assert summary["from_discussion"] is True
    assert summary["written_on"] == T0.date().isoformat()
    assert "investigation_ids" not in summary
    assert "from_discussion" not in other
