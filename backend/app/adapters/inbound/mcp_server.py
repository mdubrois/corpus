"""MCP server (stdio) that lets a model read the journal of one twin, read-only.

The graphs of ``app/graph`` start it as a program of its own, so it has its own wiring.
Which twin it reads comes from its environment, never from the model, and it only gets
the data key of that twin. Its tools change nothing.

Run it with ``python -m app.adapters.inbound.mcp_server``.
"""

# system imports
import asyncio
import base64
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, time
from typing import Annotated, Any, Literal

# third-party imports
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# local imports
from app.adapters.outbound.health_repository import SingleTwinHealthRepository
from app.adapters.outbound.postgres.connection import create_engine
from app.adapters.outbound.postgres.stores import PostgresRecordStore
from app.adapters.outbound.system import SystemClock, SystemSecrets
from app.application.journal import MAX_VIEWED, JournalReader
from app.application.twin import TwinService
from app.domain.errors import DomainError
from app.domain.records import MAX_SEQUENCE

EntryKind = Literal[
    "condition",
    "symptom",
    "note",
    "measurement",
    "medication",
    "food_supplement",
    "activity",
    "appointment",
    "document",
]
EntryId = Annotated[str, Field(max_length=36, description="Id given by another tool.")]
ImageNumber = Annotated[int, Field(ge=1, le=MAX_SEQUENCE)]
Term = Annotated[str, Field(min_length=3, max_length=100)]
_READ_ONLY = {"readOnlyHint": True, "openWorldHint": False}


class JournalSettings(BaseSettings):
    """Set by the program that starts the server. Never read from ``.env``."""

    model_config = SettingsConfigDict(env_prefix="corpus_", hide_input_in_errors=True)

    twin_id: str
    twin_key: SecretStr
    """Data key of the twin, in base64."""
    database_url: SecretStr


def build_server(journal: JournalReader) -> FastMCP:
    """The tools, for one journal."""
    server = FastMCP("corpus", mask_error_details=True)

    @server.tool(annotations=_READ_ONLY)
    async def read_entry(entry_id: EntryId) -> dict[str, Any]:
        """Read one entry of the health journal. The fields that end with `_ids` hold
        the ids of related entries."""
        with _tool_errors():
            return await journal.entry(entry_id)

    @server.tool(annotations=_READ_ONLY)
    async def list_entries(
        kind: EntryKind | None = None,
        words: Annotated[
            str, Field(max_length=200, description="All must be in the name.")
        ] = "",
        start: date | None = None,
        end: date | None = None,
        limit: Annotated[int, Field(ge=1, le=100)] = 50,
        offset: Annotated[int, Field(ge=0, le=10_000)] = 0,
    ) -> dict[str, Any]:
        """List entries of the health journal, most recent first: conditions, symptoms
        (severity from 0 to 10), notes, measurements, medications, food supplements,
        activities and appointments (medical tests included). `start` and `end` filter
        on when an entry happened or started. A condition or a treatment without an
        end date is still going on. Documents are listed only with their kind."""
        with _tool_errors():
            page = await journal.entries(
                kind=kind,
                words=words,
                start=datetime.combine(start, time.min, UTC) if start else None,
                end=datetime.combine(end, time.max, UTC) if end else None,
                limit=limit,
                offset=offset,
            )
        return {"items": page.items, "total": page.total}

    @server.tool(annotations=_READ_ONLY)
    async def read_metrics(
        days: Annotated[int, Field(ge=1, le=365)] = 30,
    ) -> list[dict[str, Any]]:
        """Read the daily metrics of the last days, from a watch, a scale, a blood
        pressure monitor, a thermometer or typed: resting heart rate, sleep, steps,
        stress, blood oxygen, body composition, blood pressure, temperature... Each
        has its average, its change from the first to the last day, and its points."""
        with _tool_errors():
            return await journal.metrics(days)

    @server.tool(annotations=_READ_ONLY)
    async def search_documents(
        terms: Annotated[list[Term], Field(min_length=1, max_length=20)],
    ) -> list[dict[str, Any]]:
        """Find medical documents (reports, imaging, lab results) that contain at least
        one of the terms, with the passage around the first one. Give synonyms, in
        English and in the language of the person."""
        with _tool_errors():
            return await journal.search_documents(terms)

    @server.tool(annotations=_READ_ONLY)
    async def read_document(
        document_id: EntryId, start: Annotated[int, Field(ge=0)] = 0
    ) -> dict[str, Any]:
        """Read the text of a document. If `next_start` is not null, call again with
        it as `start` to read what follows."""
        with _tool_errors():
            return await journal.document_text(document_id, start)

    @server.tool(annotations=_READ_ONLY)
    async def view_document(
        document_id: EntryId,
        images: Annotated[
            list[ImageNumber] | None,
            Field(min_length=1, max_length=MAX_VIEWED, description="Numbers, from 1."),
        ] = None,
    ) -> dict[str, Any]:
        """Look at the images of a document: slices of an MRI or a CT scan, an X-ray, an
        ultrasound, a photo, or the pages of a PDF. Without `images`, shows some of a
        sequence, evenly spaced from the first to the last, or the first pages of a PDF.
        Then ask for the numbers in between where something is to be seen closer. Use
        `read_document` for what is written: it costs much less."""
        with _tool_errors():
            return await journal.document_images(document_id, images)

    return server


@contextmanager
def _tool_errors() -> Iterator[None]:
    """The model only gets the code of an error, never its details."""
    try:
        yield
    except DomainError as error:
        raise ToolError(error.code) from None


def open_journal(settings: JournalSettings) -> JournalReader:
    twin_id = settings.twin_id
    store = PostgresRecordStore(create_engine(settings.database_url.get_secret_value()))
    health = SingleTwinHealthRepository(
        store,
        twin_id,
        base64.b64decode(settings.twin_key.get_secret_value(), validate=True),
    )
    twins = TwinService(
        health=health,
        medications=[],
        agent=None,
        clock=SystemClock(),
        # Nothing is written, so nothing is hashed: any value does.
        secrets=SystemSecrets(session_secret=twin_id, identity_index_key=twin_id),
    )
    return JournalReader(twins=twins, health=health, twin_id=twin_id)


async def main() -> None:
    journal = open_journal(JournalSettings())
    # Logs could quote what the model asks for, which is health data.
    await build_server(journal).run_stdio_async(show_banner=False, log_level="CRITICAL")


if __name__ == "__main__":
    asyncio.run(main())
