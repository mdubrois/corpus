"""Use cases on documents: the record is with the others, the content in the file
storage. The content was anonymised in the browser: the original is never received."""

# system imports
import asyncio
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import date, timedelta
from itertools import accumulate

# local imports
from app.application.ports.files import DocumentFiles, DocumentReader
from app.application.ports.health import HealthRepository
from app.application.ports.search import (
    AnswerWriter,
    DocumentIndex,
    Embedder,
    QueryExpander,
)
from app.application.ports.system import Clock, Secrets
from app.application.twin import TwinService
from app.domain.account import Language
from app.domain.errors import InvalidInput, InvalidState, NotFound, Unavailable
from app.domain.file_check import PDF_OVERLAP, check_part, check_pdf_names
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
    without_links_to,
)
from app.domain.search import (
    MAX_SOURCES,
    AnswerDone,
    AnswerEvent,
    AnswerStarted,
    Chunk,
    Excerpt,
    Match,
    Written,
    context_around,
    find_terms,
    find_words,
    passage_at,
    related,
    similarity,
    split_text,
)

_ABANDONED_AFTER = timedelta(days=1)
_MIN_QUERY = 3
"""Shorter words have no meaning worth a request."""


class DocumentService:
    def __init__(
        self,
        *,
        twins: TwinService,
        health: HealthRepository,
        files: DocumentFiles | None,
        reader: DocumentReader | None,
        index: DocumentIndex,
        embedder: Embedder | None,
        expander: QueryExpander | None,
        writer: AnswerWriter | None,
        clock: Clock,
        secrets: Secrets,
    ) -> None:
        self._twins = twins
        self._health = health
        self._storage = files
        self._reader = reader
        self._index = index
        self._embedder = embedder
        self._expander = expander
        self._writer = writer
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
        has_text: bool = True,
    ) -> HealthRecord:
        """Announce a document. It stays out of the lists until ``finish``. Without
        text, like the images of a scan, it is never sent to be read."""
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
            text=None if has_text else "",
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
        if document.mime_type is DocumentType.PDF and document.part_count > 1:
            await self._check_cuts(twin_id, document)
        return await self._save(twin_id, record, replace(document, ready=True))

    async def _check_cuts(self, twin_id: str, document: Document) -> None:
        """Each part was checked when it came: look where one ends and the next
        begins."""
        end = b""
        async for part in self.content(twin_id, document):
            check_pdf_names(end + part[:PDF_OVERLAP])
            end = part[-PDF_OVERLAP:]

    def is_searchable(self, document: Document) -> bool:
        """Whether its content is read, and indexed if that can be done."""
        if not document.text:
            return document.text is not None  # nothing to index
        model = self._embedder.model if self._embedder else None
        return model is None or document.indexed_with == model

    async def read_text(
        self,
        twin_id: str,
        record_id: str,
        *,
        name: str,
        email: str | None,
        birth_date: date | None,
    ) -> HealthRecord:
        """Read what is written in a document, keep it, and index it to search it.
        What is already done is not done again. ``name``, ``email`` and ``birth_date``
        are not sent: they are removed from what was read."""
        record, document = await self._get(twin_id, record_id)
        if document.text is None:
            record, document = await self._read(
                twin_id, record_id, name=name, email=email, birth_date=birth_date
            )
        if not self.is_searchable(document):
            record = await self._build_index(twin_id, record_id, document)
        return record

    async def _read(
        self,
        twin_id: str,
        record_id: str,
        *,
        name: str,
        email: str | None,
        birth_date: date | None,
    ) -> tuple[HealthRecord, Document]:
        _, document = await self._get(twin_id, record_id)
        if self._reader is None:
            raise Unavailable("reading_disabled")
        if not document.ready:
            raise InvalidState("document_incomplete")
        files = await self._first_files(twin_id, document, MAX_READ_PAGES)
        read = await self._reader.read(document.mime_type, files)
        text = redact_identity(read.text, name, email, birth_date)
        # Reading takes a while: the document may have been changed in the meantime.
        record, document = await self._get(twin_id, record_id)
        document = replace(
            document,
            text=text[:MAX_DOCUMENT_TEXT],
            text_partial=read.partial
            or len(text) > MAX_DOCUMENT_TEXT
            or len(document.sizes) > MAX_READ_PAGES,
        )
        return await self._save(twin_id, record, document), document

    async def _build_index(
        self, twin_id: str, record_id: str, document: Document
    ) -> HealthRecord:
        if self._embedder is None:
            raise Unavailable("reading_disabled")
        if document.text is None:
            raise InvalidState("document_incomplete")
        text = document.text
        spans = split_text(text)
        vectors = await self._embedder.embed([text[a:b] for a, b in spans])
        chunks = [
            Chunk(a, b, vector) for (a, b), vector in zip(spans, vectors, strict=True)
        ]
        # It may have been changed or deleted in the meantime.
        record, document = await self._get(twin_id, record_id)
        await self._index.replace(twin_id, record_id, chunks)
        indexed = replace(document, indexed_with=self._embedder.model)
        return await self._save(twin_id, record, indexed)

    async def search(
        self,
        twin_id: str,
        query: str,
        *,
        name: str,
        email: str | None,
        birth_date: date | None,
        with_ai: bool,
        document_ids: set[str] | None = None,
    ) -> list[Match]:
        """Without the AI: the documents with all the words of ``query`` in their name
        or their text. With it: also those with a related word or about the same
        thing. The query is then sent to an AI, without the user's identity: it needs
        their consent.
        ``document_ids`` narrows the search to these."""
        documents = [
            (record, document)
            for record, document in await self._all(twin_id)
            if document.ready and (document_ids is None or record.id in document_ids)
        ]
        sent = redact_identity(query, name, email, birth_date)
        terms: list[str] = []
        best: dict[str, tuple[float, Chunk]] = {}
        if with_ai and documents and len(query) >= _MIN_QUERY:
            terms, vector = await asyncio.gather(self._expand(sent), self._embed(sent))
            if vector is not None:
                best = await self._closest(twin_id, documents, vector)
        texts = {record.id: document.text or "" for record, document in documents}
        scores = {document_id: score for document_id, (score, _) in best.items()}
        words = [record.id for record, _ in documents if record.is_named(query)]
        positions = {key: find_words(texts[key], query) for key in words}
        synonyms = []
        for record, _ in documents:
            position = find_terms(texts[record.id], terms)
            if record.id not in positions and position is not None:
                positions[record.id] = position
                synonyms.append(record.id)
        for group in (words, synonyms):
            group.sort(key=lambda key: scores.get(key, 0), reverse=True)
        found = words + synonyms
        found += [key for key in related(scores) if key not in found]
        matches = []
        for document_id in found:
            places = [positions.get(document_id)]
            if document_id in best:
                places.append(best[document_id][1].start)
            known = tuple(dict.fromkeys(p for p in places if p is not None))
            text = texts[document_id]
            passage = passage_at(text, known[0]) if known else None
            matches.append(Match(document_id, passage, known))
        return matches

    async def answer(
        self,
        twin_id: str,
        query: str,
        found: list[tuple[str, list[int]]],
        *,
        name: str,
        email: str | None,
        birth_date: date | None,
        language: Language,
    ) -> AsyncIterator[AnswerEvent]:
        """Write an answer from what was found, as (document id, positions), best
        first. The query and excerpts are sent to an AI, without the user's identity:
        it needs their consent.

        What can be refused is checked here; the returned events are then written
        as the AI answers."""
        if self._writer is None:
            raise Unavailable("agent_disabled")
        documents = {
            record.id: document
            for record, document in await self._all(twin_id)
            if document.ready
        }
        sources: list[str] = []
        excerpts: list[Excerpt] = []
        for document_id, positions in found:
            document = documents.get(document_id)
            if document is None or not document.text or document_id in sources:
                continue
            context = context_around(document.text, positions or [0])
            # The user may have changed their name since the document was read.
            title = redact_identity(document.name, name, email, birth_date)
            context = redact_identity(context, name, email, birth_date)
            sources.append(document_id)
            excerpts.append(Excerpt(title, context))
            if len(sources) == MAX_SOURCES:
                break
        sent = redact_identity(query, name, email, birth_date)
        return self._write(self._writer, sent, sources, excerpts, language)

    async def _write(
        self,
        writer: AnswerWriter,
        query: str,
        sources: list[str],
        excerpts: list[Excerpt],
        language: Language,
    ) -> AsyncIterator[AnswerEvent]:
        yield AnswerStarted(len(excerpts))
        if not excerpts:
            return
        async for piece in writer.answer(query, excerpts, language):
            if isinstance(piece, Written):
                cited = [sources[n] for n in piece.sources if 0 <= n < len(sources)]
                yield AnswerDone(list(dict.fromkeys(cited)), piece.urgent)
            else:
                yield piece

    async def _expand(self, query: str) -> list[str]:
        if self._expander is None:
            return []
        try:
            return await self._expander.expand(query)
        except Unavailable:  # the other ways to search still work
            return []

    async def _embed(self, query: str) -> tuple[float, ...] | None:
        if self._embedder is None:
            return None
        try:
            [vector] = await self._embedder.embed([query], query=True)
        except Unavailable:
            return None
        return vector

    async def _closest(
        self,
        twin_id: str,
        documents: list[tuple[HealthRecord, Document]],
        vector: tuple[float, ...],
    ) -> dict[str, tuple[float, Chunk]]:
        """The closest chunk of each document, and its similarity."""
        if self._embedder is None:
            raise Unavailable("reading_disabled")
        current = {
            record.id
            for record, document in documents
            if document.indexed_with == self._embedder.model
        }
        best: dict[str, tuple[float, Chunk]] = {}
        for document_id, chunk in await self._index.chunks(twin_id):
            if document_id not in current:
                continue
            score = similarity(vector, chunk)
            if document_id not in best or score > best[document_id][0]:
                best[document_id] = score, chunk
        return best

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

    async def pictures(
        self, twin_id: str, record_id: str, numbers: list[int]
    ) -> tuple[DocumentType, dict[int, bytes]]:
        """See ``DocumentPictures``. Reads only the parts that hold them."""
        _, document = await self._get(twin_id, record_id)
        if not document.ready:
            raise NotFound("not_found")
        if document.mime_type is DocumentType.PDF:
            numbers = [1]
        ends = list(accumulate(document.sizes, initial=0))
        spans = {n: (ends[n - 1], ends[n]) for n in numbers if 1 <= n < len(ends)}
        parts: dict[int, bytes] = {}
        files = {}
        for number, (start, end) in spans.items():
            first, last = start // PART_BYTES, (end - 1) // PART_BYTES
            for part in range(first, last + 1):
                if part not in parts:
                    parts[part] = await self._part(twin_id, document, part)
            content = b"".join(parts[part] for part in range(first, last + 1))
            offset = first * PART_BYTES
            files[number] = content[start - offset : end - offset]
        return document.mime_type, files

    async def _part(self, twin_id: str, document: Document, number: int) -> bytes:
        part = await self._files.get(twin_id, document.file_id, number)
        if part is None:
            raise Unavailable("documents_unavailable")
        return part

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
            yield await self._part(twin_id, document, number)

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
        records = await self._health.all(twin_id)
        updates = without_links_to({record_id}, records, self._clock.now(), twin_id)
        await self._health.delete(twin_id, record_id, updates)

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
