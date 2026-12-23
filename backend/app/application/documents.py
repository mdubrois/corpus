"""Use cases on documents: the record is with the others, the content in the file
storage. The content was anonymised in the browser: the original is never received."""

# system imports
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import date, timedelta

# local imports
from app.application.ports.files import DocumentFiles, DocumentReader
from app.application.ports.health import HealthRepository
from app.application.ports.system import Clock, Secrets
from app.application.twin import TwinService
from app.domain.errors import InvalidInput, InvalidState, NotFound, Unavailable
from app.domain.file_check import check_part
from app.domain.records import (
    MAX_DOCUMENT_TEXT,
    MAX_READ_PAGES,
    MAX_STORAGE_PER_TWIN,
    PART_BYTES,
    Document,
    DocumentType,
    HealthRecord,
    check_entry,
    links,
    redact_identity,
)

_ABANDONED_AFTER = timedelta(days=1)


class DocumentService:
    def __init__(
        self,
        *,
        twins: TwinService,
        health: HealthRepository,
        files: DocumentFiles | None,
        reader: DocumentReader | None,
        clock: Clock,
        secrets: Secrets,
    ) -> None:
        self._twins = twins
        self._health = health
        self._storage = files
        self._reader = reader
        self._clock = clock
        self._secrets = secrets

    @property
    def enabled(self) -> bool:
        return self._storage is not None

    @property
    def _files(self) -> DocumentFiles:
        if self._storage is None:
            raise Unavailable("documents_disabled")
        return self._storage

    async def start(
        self,
        twin_id: str,
        *,
        name: str,
        description: str,
        mime_type: DocumentType,
        sizes: list[int],
        appointment_ids: list[str],
        condition_ids: list[str],
    ) -> HealthRecord:
        """Announce a document. It stays out of the lists until ``finish``."""
        if not self.enabled:
            raise Unavailable("documents_disabled")
        document = Document(
            name=name,
            description=description,
            mime_type=mime_type,
            sizes=sizes,
            file_id=self._secrets.new_id(),
            appointment_ids=appointment_ids,
            condition_ids=condition_ids,
        )
        await self._delete_abandoned(twin_id)
        stored = sum(data.size for _, data in await self._all(twin_id))
        if stored + document.size > MAX_STORAGE_PER_TWIN:
            raise InvalidState("storage_full")
        return await self._twins.add_record(twin_id, document)

    async def put_part(
        self, twin_id: str, record_id: str, number: int, content: bytes
    ) -> None:
        """Store a part of the content. Sending it again replaces it."""
        _, document = await self._get(twin_id, record_id)
        if document.ready:
            raise InvalidState("document_complete")
        if len(content) != document.part_size(number):
            raise InvalidInput("invalid_input")
        check_part(document.mime_type, document.sizes, number * PART_BYTES, content)
        await self._files.put(twin_id, document.file_id, number, content)

    async def finish(self, twin_id: str, record_id: str) -> HealthRecord:
        """Make the document visible, once all its content is there."""
        record, document = await self._get(twin_id, record_id)
        if not await self._files.is_complete(document.file_id, document.part_count):
            raise InvalidState("document_incomplete")
        return await self._save(twin_id, record, replace(document, ready=True))

    async def read_text(
        self,
        twin_id: str,
        record_id: str,
        *,
        name: str,
        email: str | None,
        birth_date: date | None,
    ) -> HealthRecord:
        """Read what is written in a document, and keep it to search it. A document
        is read once. ``name``, ``email`` and ``birth_date`` are not sent: they are
        removed from what was read."""
        record, document = await self._get(twin_id, record_id)
        if document.text is not None:
            return record
        if self._reader is None:
            raise Unavailable("reading_disabled")
        if not document.ready:
            raise InvalidState("document_incomplete")
        files = await self._first_files(twin_id, document, MAX_READ_PAGES)
        read = await self._reader.read(document.mime_type, files)
        text = redact_identity(read.text, name, email, birth_date)
        # Reading takes a while: the document may have been changed in the meantime.
        record, document = await self._get(twin_id, record_id)
        return await self._save(
            twin_id,
            record,
            replace(
                document,
                text=text[:MAX_DOCUMENT_TEXT],
                text_partial=read.partial
                or len(text) > MAX_DOCUMENT_TEXT
                or len(document.sizes) > MAX_READ_PAGES,
            ),
        )

    async def _first_files(
        self, twin_id: str, document: Document, count: int
    ) -> list[bytes]:
        """The first files of a content, without reading further than needed."""
        sizes = document.sizes[:count]
        content = bytearray()
        async for part in self.content(twin_id, document):
            content += part
            if len(content) >= sum(sizes):
                break
        files, start = [], 0
        for size in sizes:
            files.append(bytes(content[start : start + size]))
            start += size
        return files

    async def part(self, twin_id: str, record_id: str, number: int) -> bytes:
        _, document = await self._get(twin_id, record_id)
        document.part_size(number)  # refuses a part that does not exist
        content = await self._files.get(twin_id, document.file_id, number)
        if content is None:
            raise NotFound("not_found")
        return content

    async def content(self, twin_id: str, document: Document) -> AsyncIterator[bytes]:
        """The whole content, one part in memory at a time."""
        for number in range(document.part_count):
            part = await self._files.get(twin_id, document.file_id, number)
            if part is None:
                raise Unavailable("documents_unavailable")
            yield part

    async def update(
        self,
        twin_id: str,
        record_id: str,
        *,
        name: str,
        description: str,
        appointment_ids: list[str],
        condition_ids: list[str],
    ) -> HealthRecord:
        """Correct what describes the document. Its content cannot change."""
        record, current = await self._get(twin_id, record_id)
        document = replace(
            current,
            name=name,
            description=description,
            appointment_ids=appointment_ids,
            condition_ids=condition_ids,
        )
        check_entry(document, self._clock.now())
        await self._twins.check_links(twin_id, links(document) - links(current))
        return await self._save(twin_id, record, document)

    async def delete(self, twin_id: str, record_id: str) -> None:
        """Delete the content first: if it fails, the record still tells where it is."""
        _, document = await self._get(twin_id, record_id)
        await self._delete(twin_id, record_id, document)

    async def delete_all(self, twin_id: str) -> None:
        """Before the erasure of the twin, which takes the records away."""
        for record, document in await self._all(twin_id):
            await self._delete(twin_id, record.id, document)

    async def _delete(self, twin_id: str, record_id: str, document: Document) -> None:
        await self._files.delete(document.file_id, document.part_count)
        await self._health.delete(twin_id, record_id, [])  # nothing links to it

    async def _delete_abandoned(self, twin_id: str) -> None:
        """Uploads that were never finished."""
        limit = self._clock.now() - _ABANDONED_AFTER
        for record, document in await self._all(twin_id):
            if not document.ready and record.moment < limit:
                await self._delete(twin_id, record.id, document)

    async def _all(self, twin_id: str) -> list[tuple[HealthRecord, Document]]:
        return [
            (record, record.data)
            for record in await self._health.all(twin_id)
            if isinstance(record.data, Document)
        ]

    async def _get(self, twin_id: str, record_id: str) -> tuple[HealthRecord, Document]:
        record = await self._health.get(twin_id, record_id)
        if record is None or not isinstance(record.data, Document):
            raise NotFound("not_found")
        return record, record.data

    async def _save(
        self, twin_id: str, current: HealthRecord, document: Document
    ) -> HealthRecord:
        record = replace(
            current, data=document, updated_at=self._clock.now(), updated_by=twin_id
        )
        if not await self._health.replace(twin_id, record):
            raise NotFound("not_found")
        return record
