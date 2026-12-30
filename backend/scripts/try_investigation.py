"""Try an investigation in the terminal, with a real model on made-up data.

It creates a twin with a few made-up entries in a local database, and deletes it at the
end. The requests to the model are billed by OpenRouter.

    uv run --env-file .env python -m scripts.try_investigation
"""

# system imports
import asyncio
import io
import os
import sys
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

# third-party imports
from PIL import Image, ImageDraw

# local imports
from app.adapters.outbound.agent.investigation import DottyInvestigator
from app.adapters.outbound.encryption import MasterKeys, new_data_key
from app.adapters.outbound.health_repository import EncryptedHealthRepository
from app.adapters.outbound.postgres.connection import create_engine
from app.adapters.outbound.postgres.stores import PostgresRecordStore
from app.adapters.outbound.system import SystemClock
from app.application.ai import AiAccess
from app.application.investigations import InvestigationService
from app.domain.account import Account
from app.domain.ai import Tokens
from app.domain.errors import NotFound
from app.domain.investigation import FIRST_TURN, Turn
from app.domain.records import (
    Activity,
    BodyZone,
    Condition,
    Document,
    DocumentType,
    HealthRecord,
    Investigation,
    Note,
    RecordData,
    Sport,
    Symptom,
)

_LOCAL = {"localhost", "127.0.0.1"}


def _photo() -> bytes:
    """A drawing: a leg, with a red patch on the outside of the knee."""
    image = Image.new("RGB", (600, 800), "white")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((200, 0, 400, 800), 60, fill="#e0b090")
    draw.ellipse((180, 320, 420, 500), fill="#e8bc9c")
    draw.ellipse((190, 370, 250, 440), fill="#c03030")
    output = io.BytesIO()
    image.save(output, "PNG")
    return output.getvalue()


class _Photo:
    """The only image that can be seen, whatever its document."""

    async def pictures(
        self, twin_id: str, record_id: str, numbers: list[int]
    ) -> tuple[DocumentType, dict[int, bytes]]:
        if 1 not in numbers:
            raise NotFound("not_found")
        return DocumentType.PNG, {1: _photo()}


def _entries(now: datetime) -> list[RecordData]:
    """The symptom to look into comes first."""
    runs: list[RecordData] = [
        Activity(
            name="Trail run",
            sport=Sport.RUNNING,
            start_time=now - timedelta(days=days, hours=2),
            end_time=now - timedelta(days=days),
            distance_m=distance,
        )
        for days, distance in ((3, 18_000), (6, 15_000), (10, 9_000), (17, 8_000))
    ]
    return [
        Symptom(
            name="Pain on the outside of the knee",
            date_time=now - timedelta(days=1),
            zone=BodyZone.LEFT_LATERAL_KNEE,
            severity=6,
            description="Starts after 5 km, worse downhill, gone after a day of rest.",
        ),
        Condition(
            name="Ankle sprain, left",
            start_date=(now - timedelta(days=300)).date(),
            end_date=(now - timedelta(days=240)).date(),
        ),
        Note(name="New trail shoes", date_time=now - timedelta(days=12)),
        Document(
            name="Photo of the knee",
            mime_type=DocumentType.PNG,
            sizes=[len(_photo())],
            file_id="made-up",
            text="",
            ready=True,
        ),
        *runs,
    ]


def _show(turns: list[Turn]) -> None:
    for turn in turns:
        print(
            f"\n● {turn.id}  (after {turn.parent_id})  {turn.option or turn.question}"
        )
        for step in turn.steps:
            names = ", ".join(source.name for source in step.sources)
            print(f"  | {step.kind} {step.tool} {step.text[:200]}{names}")
        if turn.urgent:
            print(f"  URGENT: {turn.urgent_reason}")
        print(turn.answer or "  [no answer]")
        for number, option in enumerate(turn.options, 1):
            print(f"  {number}. {option.name}: {option.explanation}")


async def _ask(prompt: str) -> str:
    return await asyncio.to_thread(input, prompt)


async def _answer(service: InvestigationService, twin_id: str, record_id: str) -> None:
    async for event in service.answer(twin_id, record_id):
        if isinstance(event, HealthRecord) and isinstance(event.data, Investigation):
            _show(event.data.turns)


async def _discuss(
    service: InvestigationService, account: Account, symptom_id: str
) -> None:
    print("Reading the journal...")
    question = "What could explain this pain?"
    record = await service.create(account, symptom_id, question)
    await _answer(service, account.twin_id, record.id)
    chosen = (await _ask("\nOptions to look into, e.g. 1 2 (empty to stop): ")).split()
    if not chosen:
        return
    numbers = [int(number) - 1 for number in chosen]
    await service.explore(account.twin_id, record.id, FIRST_TURN, numbers)
    await _answer(service, account.twin_id, record.id)
    while turn_id := await _ask("\nAsk after which turn, e.g. turn_2 (or nothing): "):
        await service.ask(account, record.id, turn_id, await _ask("Question: "))
        await _answer(service, account.twin_id, record.id)


async def _ignore(tokens: Tokens) -> None:
    """There is no account to count the tokens for."""


async def main() -> None:
    dsn, api_key = os.environ.get("DATABASE_URL"), os.environ.get("OPENROUTER_API_KEY")
    if not dsn or not api_key:
        sys.exit("Set DATABASE_URL and OPENROUTER_API_KEY.")
    if urlsplit(dsn).hostname not in _LOCAL:
        sys.exit("For a local database only.")
    access = AiAccess(api_key, _ignore)
    store = PostgresRecordStore(create_engine(dsn))
    keys = MasterKeys({1: new_data_key()})  # for this twin only, never kept
    health = EncryptedHealthRepository(store, keys)
    twin_id, now = str(uuid.uuid4()), datetime.now(UTC)
    records = [
        HealthRecord(
            id=str(uuid.uuid4()), data=data, created_by=twin_id, updated_by=twin_id
        )
        for data in _entries(now)
    ]
    try:
        await health.create_twin(twin_id)
        for record in records:
            await health.add(twin_id, record)
        investigator = DottyInvestigator(
            access=lambda: access,
            model=os.environ.get("AI_MODEL") or "anthropic/claude-opus-5.6",
            database_url=dsn,
            store=store,
            master_keys=keys,
            pictures=_Photo(),
        )
        service = InvestigationService(
            health=health, investigator=lambda: investigator, clock=SystemClock()
        )
        await _discuss(service, Account("", "", None, twin_id), records[0].id)
    finally:
        await health.delete_twin(twin_id)


if __name__ == "__main__":
    asyncio.run(main())
