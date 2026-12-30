"""Self-service data export: a pseudonymised archive behind a single-use link.

The archive is sent while it is built, so that documents are never all in memory."""

# system imports
import csv
import io
import json
import zipfile
from collections.abc import AsyncIterator, Callable
from dataclasses import asdict
from datetime import date, datetime, timedelta
from typing import Any

# local imports
from app.application.accounts import AccountService, SignedIn
from app.application.documents import DocumentService
from app.application.ports.health import HealthRepository
from app.application.ports.identity import IdentityRepository
from app.application.ports.system import Clock, Secrets
from app.domain.errors import NotFound
from app.domain.records import (
    Activity,
    DailySummary,
    Document,
    DocumentType,
    HealthRecord,
    Reading,
)

TICKET_TTL = timedelta(minutes=5)
_FORMAT_VERSION = 5
_ZIP_DATE = (1980, 1, 1, 0, 0, 0)
_EXTENSIONS = {
    DocumentType.JPEG: "jpg",
    DocumentType.PNG: "png",
    DocumentType.PDF: "pdf",
}
ReadContent = Callable[[Document], AsyncIterator[bytes]]


class ExportService:
    def __init__(
        self,
        *,
        accounts: AccountService,
        identities: IdentityRepository,
        health: HealthRepository,
        documents: DocumentService,
        clock: Clock,
        secrets: Secrets,
    ) -> None:
        self._accounts = accounts
        self._identities = identities
        self._health = health
        self._documents = documents
        self._clock = clock
        self._secrets = secrets

    async def request(self, caller: SignedIn) -> str:
        """Return a ticket for one download. Needs a recent sign-in."""
        self._accounts.require_recent_sign_in(caller.session)
        ticket = self._secrets.new_token()
        await self._identities.add_export_ticket(
            self._secrets.digest("export", ticket),
            caller.account.id,
            self._clock.now() + TICKET_TTL,
        )
        return ticket

    async def download(self, caller: SignedIn, ticket: str) -> AsyncIterator[bytes]:
        """Consume the ticket and return the archive, piece by piece."""
        taken = await self._identities.take_export_ticket(
            self._secrets.digest("export", ticket), caller.account.id, self._clock.now()
        )
        if not taken:
            raise NotFound("export_link_expired")
        twin_id = caller.account.twin_id
        return build_archive(
            twin_id,
            await self._health.all(twin_id),
            self._clock.now(),
            lambda document: self._documents.content(twin_id, document),
        )


class _Pieces(io.RawIOBase):
    """Where the archive is written, to be taken away piece by piece."""

    def __init__(self) -> None:
        self._pieces: list[bytes] = []

    def writable(self) -> bool:
        return True

    def write(self, data: Any) -> int:
        self._pieces.append(bytes(data))
        return len(data)

    def take(self) -> bytes:
        taken = b"".join(self._pieces)
        self._pieces.clear()
        return taken


async def build_archive(
    twin_id: str, records: list[HealthRecord], now: datetime, read: ReadContent
) -> AsyncIterator[bytes]:
    """Zip of one JSON file with everything, one CSV file per kind, and the files of
    the documents."""
    records = [r for r in records if not isinstance(r.data, Document) or r.data.ready]
    rows = [_row(record) for record in records]
    by_kind: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_kind.setdefault(str(row["kind"]), []).append(row)
    document = {
        "format_version": _FORMAT_VERSION,
        "pseudonymous_id": twin_id,
        "generated_at": now.isoformat(),
        "records": rows,
    }
    output = _Pieces()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "corpus.json",
            json.dumps(document, ensure_ascii=False, indent=2, default=_text),
        )
        for kind, kind_rows in by_kind.items():
            archive.writestr(f"{kind}.csv", _to_csv(kind_rows))
        yield output.take()
        for record in records:
            if isinstance(record.data, Document):
                files = _add_files(archive, record.id, record.data, read(record.data))
                async for _ in files:
                    yield output.take()
    yield output.take()


async def _add_files(
    archive: zipfile.ZipFile,
    record_id: str,
    document: Document,
    content: AsyncIterator[bytes],
) -> AsyncIterator[None]:
    """Cut the content into its files. Hands over after each part. The files are
    already compressed: they are stored as they are."""
    part = b""
    for name, size in zip(
        _file_names(record_id, document), document.sizes, strict=True
    ):
        with archive.open(zipfile.ZipInfo(name, _ZIP_DATE), "w") as file:
            while size:
                if not part:
                    part = await anext(content)
                    yield
                taken, part = part[:size], part[size:]
                size -= file.write(taken)


def _row(record: HealthRecord) -> dict[str, Any]:
    row = {
        "id": record.id,
        **asdict(record.data),
        "created_at": record.created_at,
        "updated_at": record.updated_at,
        "created_by": record.created_by,
        "updated_by": record.updated_by,
    }
    if isinstance(record.data, Activity):
        # Its page can be public and name the user.
        del row["source_url"]
    if isinstance(record.data, DailySummary | Reading):
        del row["person_ref"]
    if isinstance(record.data, Document):
        # How the content is stored means nothing outside the app.
        del row["file_id"], row["ready"]
        row["files"] = _file_names(record.id, record.data)
    return row


def _file_names(record_id: str, document: Document) -> list[str]:
    extension = _EXTENSIONS[document.mime_type]
    if len(document.sizes) == 1:
        return [f"documents/{record_id}.{extension}"]
    return [
        f"documents/{record_id}/{number:03}.{extension}"
        for number in range(1, len(document.sizes) + 1)
    ]


def _to_csv(rows: list[dict[str, Any]]) -> str:
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows({key: _cell(value) for key, value in row.items()} for row in rows)
    return output.getvalue()


def _text(value: object) -> str:
    """Dates as ISO 8601, for JSON and CSV."""
    if isinstance(value, date):  # datetime included
        return value.isoformat()
    raise TypeError(type(value).__name__)


def _cell(value: object) -> object:
    """Nested values as JSON; text that a spreadsheet would run as a formula quoted."""
    if isinstance(value, list | dict):
        return json.dumps(value, ensure_ascii=False, default=_text)
    if isinstance(value, date):
        return _text(value)
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{value}"
    return value
