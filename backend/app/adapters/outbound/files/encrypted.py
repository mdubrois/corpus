"""Encrypts the content of documents before handing it to a file storage.

The storage only sees random names and ciphertext. Names hold no twin id: with the dates
that every storage keeps, it could be matched with the sign-ins of an account.
"""

# system imports
import asyncio
from collections.abc import Sequence
from typing import Protocol

# local imports
from app.adapters.outbound.constants import (
    FILE_PARALLEL_CHECKS,
)
from app.adapters.outbound.encryption import MasterKeys, decrypt, encrypt
from app.adapters.outbound.health_repository import RecordStore, open_twin_key
from app.domain.errors import InvalidState


class FileStorage(Protocol):
    """Opaque storage: in memory, in a folder or on Vercel Blob."""

    async def put(self, name: str, blob: bytes) -> None: ...
    async def get(self, name: str) -> bytes | None: ...
    async def exists(self, name: str) -> bool: ...
    async def delete(self, names: Sequence[str]) -> None: ...


class EncryptedDocumentFiles:
    def __init__(
        self, storage: FileStorage, keys: RecordStore, master_keys: MasterKeys
    ) -> None:
        self._storage = storage
        self._keys = keys
        self._master_keys = master_keys

    async def put(
        self, twin_id: str, file_id: str, number: int, content: bytes
    ) -> None:
        key = await open_twin_key(self._keys, self._master_keys, twin_id)
        if key is None:
            raise InvalidState("twin_missing")
        blob = encrypt(key, content, _context(twin_id, file_id, number))
        await self._storage.put(_name(file_id, number), blob)

    async def get(self, twin_id: str, file_id: str, number: int) -> bytes | None:
        key = await open_twin_key(self._keys, self._master_keys, twin_id)
        blob = await self._storage.get(_name(file_id, number))
        if key is None or blob is None:
            return None
        return decrypt(key, blob, _context(twin_id, file_id, number))

    async def is_complete(self, file_id: str, parts: int) -> bool:
        slots = asyncio.Semaphore(FILE_PARALLEL_CHECKS)

        async def exists(number: int) -> bool:
            async with slots:
                return await self._storage.exists(_name(file_id, number))

        return all(await asyncio.gather(*(exists(n) for n in range(parts))))

    async def delete(self, file_id: str, parts: int) -> None:
        await self._storage.delete([_name(file_id, n) for n in range(parts)])


def _name(file_id: str, number: int) -> str:
    return f"documents/{file_id}/{number}"


def _context(twin_id: str, file_id: str, number: int) -> str:
    """A part moved to another place, document or twin does not decrypt."""
    return f"{twin_id}/files/{file_id}/{number}"
