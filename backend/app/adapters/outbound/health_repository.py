"""Repository of health records and connections (trackers, calendar) that encrypts
everything before handing it to a store.

The store only ever sees ids and ciphertext: not even the kind or the date of a record.
Filtering and sorting therefore happen in memory, which the cap on records per twin
keeps cheap.
"""

# system imports
import base64
import json
import struct
import uuid
from collections.abc import Sequence
from typing import Any, Literal, Protocol

# third-party imports
from pydantic import TypeAdapter

# local imports
from app.adapters.outbound.constants import (
    TWIN_KEY_PURPOSE,
)
from app.adapters.outbound.encryption import (
    MasterKeys,
    Sealed,
    decrypt,
    encrypt,
    new_data_key,
)
from app.application.ports.calendar import StoredCalendar
from app.application.ports.trackers import StoredConnections
from app.domain.calendar import CalendarConnection
from app.domain.errors import InvalidState
from app.domain.records import HealthRecord
from app.domain.search import Chunk
from app.domain.storage import DatabaseSizes
from app.domain.tracker import Connections

_records = TypeAdapter(HealthRecord)
_connections = TypeAdapter(Connections)
_calendar: TypeAdapter[CalendarConnection | None] = TypeAdapter(
    CalendarConnection | None
)
ConnectionSlot = Literal["trackers", "calendars"]
"""Tables that hold one encrypted connection document per twin."""


class RecordStore(Protocol):
    """Opaque storage, implemented in memory and on Postgres."""

    async def add_twin(self, twin_id: str, key: Sealed) -> None: ...
    async def twin_key(self, twin_id: str) -> Sealed | None: ...
    async def delete_twin(self, twin_id: str) -> None: ...
    async def rows(self, twin_id: str) -> list[tuple[str, bytes]]: ...
    async def count(self, twin_id: str) -> int: ...
    async def sizes(self, twin_id: str) -> DatabaseSizes: ...
    async def row(self, twin_id: str, record_id: str) -> bytes | None: ...
    async def insert(self, twin_id: str, record_id: str, blob: bytes) -> None: ...
    async def update(self, twin_id: str, record_id: str, blob: bytes) -> bool: ...
    async def delete(
        self, twin_id: str, record_id: str, updates: dict[str, bytes]
    ) -> bool: ...
    async def replace_chunks(
        self, twin_id: str, document_id: str, blobs: dict[str, bytes]
    ) -> None: ...
    async def chunk_rows(self, twin_id: str) -> list[tuple[str, str, bytes]]: ...
    async def connection(self, slot: ConnectionSlot, twin_id: str) -> bytes | None: ...
    async def swap_connection(
        self,
        slot: ConnectionSlot,
        twin_id: str,
        expected: bytes | None,
        blob: bytes,
        inserts: dict[str, bytes],
        updates: dict[str, bytes],
        deletes: Sequence[str] = (),
    ) -> bool:
        """Replace the document if it still is ``expected``, and write the
        records with them, in one transaction. Otherwise do nothing: False."""
        ...


async def open_twin_key(
    store: RecordStore, master_keys: MasterKeys, twin_id: str
) -> bytes | None:
    """The data key of a twin. None if the twin does not exist."""
    sealed = await store.twin_key(twin_id)
    if sealed is None:
        return None
    return master_keys.open(TWIN_KEY_PURPOSE, sealed, twin_id)


class EncryptedHealthRepository:
    def __init__(self, store: RecordStore, master_keys: MasterKeys) -> None:
        self._store = store
        self._master_keys = master_keys

    async def _key(self, twin_id: str) -> bytes | None:
        return await open_twin_key(self._store, self._master_keys, twin_id)

    async def _encrypt(
        self, twin_id: str, records: Sequence[HealthRecord]
    ) -> dict[str, bytes]:
        if not records:
            return {}
        key = await self._key(twin_id)
        if key is None:
            raise InvalidState("twin_missing")
        return {
            r.id: encrypt(key, _records.dump_json(r), f"{twin_id}/{r.id}")
            for r in records
        }

    @staticmethod
    def _decrypt(key: bytes, twin_id: str, record_id: str, blob: bytes) -> HealthRecord:
        document = json.loads(decrypt(key, blob, f"{twin_id}/{record_id}"))
        return _records.validate_python(_upgrade(document))

    async def create_twin(self, twin_id: str) -> None:
        key = self._master_keys.seal(TWIN_KEY_PURPOSE, new_data_key(), twin_id)
        await self._store.add_twin(twin_id, key)

    async def delete_twin(self, twin_id: str) -> None:
        await self._store.delete_twin(twin_id)

    async def all(self, twin_id: str) -> list[HealthRecord]:
        key = await self._key(twin_id)
        if key is None:
            return []
        records = [
            self._decrypt(key, twin_id, record_id, blob)
            for record_id, blob in await self._store.rows(twin_id)
        ]
        return sorted(records, key=lambda r: (r.moment, r.id), reverse=True)

    async def count(self, twin_id: str) -> int:
        return await self._store.count(twin_id)

    async def sizes(self, twin_id: str) -> DatabaseSizes:
        return await self._store.sizes(twin_id)

    async def get(self, twin_id: str, record_id: str) -> HealthRecord | None:
        key = await self._key(twin_id)
        blob = await self._store.row(twin_id, record_id)
        if key is None or blob is None:
            return None
        return self._decrypt(key, twin_id, record_id, blob)

    async def add(self, twin_id: str, record: HealthRecord) -> None:
        blobs = await self._encrypt(twin_id, [record])
        await self._store.insert(twin_id, record.id, blobs[record.id])

    async def replace(self, twin_id: str, record: HealthRecord) -> bool:
        blobs = await self._encrypt(twin_id, [record])
        return await self._store.update(twin_id, record.id, blobs[record.id])

    async def delete(
        self, twin_id: str, record_id: str, updates: list[HealthRecord]
    ) -> bool:
        blobs = await self._encrypt(twin_id, updates)
        return await self._store.delete(twin_id, record_id, blobs)

    # ------------------------------------------------------------ trackers

    async def connections(self, twin_id: str) -> StoredConnections:
        key = await self._key(twin_id)
        blob = await self._store.connection("trackers", twin_id)
        if key is None or blob is None:
            return StoredConnections({}, None)
        document = json.loads(decrypt(key, blob, _trackers_context(twin_id)))
        return StoredConnections(_connections.validate_python(document), blob)

    async def save_connections(
        self,
        twin_id: str,
        connections: Connections,
        version: bytes | None,
        *,
        added: Sequence[HealthRecord] = (),
        changed: Sequence[HealthRecord] = (),
        removed: Sequence[str] = (),
    ) -> bool:
        key = await self._key(twin_id)
        if key is None:
            raise InvalidState("twin_missing")
        document = _connections.dump_json(connections)
        return await self._store.swap_connection(
            "trackers",
            twin_id,
            version,
            encrypt(key, document, _trackers_context(twin_id)),
            await self._encrypt(twin_id, added),
            await self._encrypt(twin_id, changed),
            removed,
        )

    # ------------------------------------------------------------ calendar

    async def calendar(self, twin_id: str) -> StoredCalendar:
        key = await self._key(twin_id)
        blob = await self._store.connection("calendars", twin_id)
        if key is None or blob is None:
            return StoredCalendar(None, None)
        document = json.loads(decrypt(key, blob, _calendar_context(twin_id)))
        return StoredCalendar(_calendar.validate_python(document), blob)

    async def save_calendar(
        self,
        twin_id: str,
        connection: CalendarConnection | None,
        version: bytes | None,
        *,
        added: Sequence[HealthRecord] = (),
        changed: Sequence[HealthRecord] = (),
        removed: Sequence[str] = (),
    ) -> bool:
        key = await self._key(twin_id)
        if key is None:
            raise InvalidState("twin_missing")
        return await self._store.swap_connection(
            "calendars",
            twin_id,
            version,
            encrypt(key, _calendar.dump_json(connection), _calendar_context(twin_id)),
            await self._encrypt(twin_id, added),
            await self._encrypt(twin_id, changed),
            removed,
        )


class SingleTwinHealthRepository(EncryptedHealthRepository):
    """The same, with the data key of one twin instead of the master keys: the process
    that has it cannot read any other twin."""

    def __init__(self, store: RecordStore, twin_id: str, key: bytes) -> None:
        self._store = store
        self._twin_id = twin_id
        self._twin_key = key

    async def _key(self, twin_id: str) -> bytes | None:
        return self._twin_key if twin_id == self._twin_id else None


class EncryptedDocumentIndex:
    """Chunks of documents, encrypted like the records: positions and vector."""

    def __init__(self, store: RecordStore, master_keys: MasterKeys) -> None:
        self._store = store
        self._master_keys = master_keys

    async def replace(
        self, twin_id: str, document_id: str, chunks: list[Chunk]
    ) -> None:
        key = await open_twin_key(self._store, self._master_keys, twin_id)
        if key is None:
            raise InvalidState("twin_missing")
        blobs = {}
        for chunk in chunks:
            chunk_id = str(uuid.uuid4())
            context = _chunk_context(twin_id, document_id, chunk_id)
            blobs[chunk_id] = encrypt(key, _pack(chunk), context)
        await self._store.replace_chunks(twin_id, document_id, blobs)

    async def chunks(self, twin_id: str) -> list[tuple[str, Chunk]]:
        key = await open_twin_key(self._store, self._master_keys, twin_id)
        if key is None:
            return []
        return [
            (
                document_id,
                _unpack(
                    decrypt(key, blob, _chunk_context(twin_id, document_id, chunk_id))
                ),
            )
            for chunk_id, document_id, blob in await self._store.chunk_rows(twin_id)
        ]


def _chunk_context(twin_id: str, document_id: str, chunk_id: str) -> str:
    """With the document: a chunk cannot be moved to another one."""
    return f"{twin_id}/{document_id}/chunk/{chunk_id}"


def _pack(chunk: Chunk) -> bytes:
    """Positions, then the vector as 32-bit floats: a fifth of its size in JSON."""
    vector = struct.pack(f"<{len(chunk.vector)}f", *chunk.vector)
    return json.dumps(
        [chunk.start, chunk.end, base64.b64encode(vector).decode("ascii")]
    ).encode()


def _unpack(document: bytes) -> Chunk:
    start, end, encoded = json.loads(document)
    vector = base64.b64decode(encoded)
    return Chunk(start, end, struct.unpack(f"<{len(vector) // 4}f", vector))


_SEVERAL_CONDITIONS = {
    "symptom",
    "note",
    "medication",
    "appointment",
}


def _upgrade(document: dict[str, Any]) -> dict[str, Any]:
    """Convert records written before a change of the data model. They are saved in the
    new form the next time they change."""
    data = document["data"]
    # Medical tests are now appointments, with the same categories.
    if data["kind"] == "medical_test":
        data["kind"] = "appointment"
    if tests := data.pop("medical_test_ids", None):
        data["appointment_ids"] = list(
            dict.fromkeys([*data.get("appointment_ids", []), *tests])
        )
    # These kinds had one condition at most.
    if data["kind"] in _SEVERAL_CONDITIONS and "condition_id" in data:
        condition = data.pop("condition_id")
        data.setdefault("condition_ids", [condition] if condition else [])
    return document


def _calendar_context(twin_id: str) -> str:
    return f"{twin_id}/calendar"


def _trackers_context(twin_id: str) -> str:
    """Differs from the context of any record, whose second part is a UUID."""
    return f"{twin_id}/trackers"
