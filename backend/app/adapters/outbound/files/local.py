"""File storages for tests and local development."""

# system imports
import asyncio
from collections.abc import Sequence
from pathlib import Path


class InMemoryFileStorage:
    def __init__(self) -> None:
        self.blobs: dict[str, bytes] = {}

    async def put(self, name: str, blob: bytes) -> None:
        self.blobs[name] = blob

    async def get(self, name: str) -> bytes | None:
        return self.blobs.get(name)

    async def exists(self, name: str) -> bool:
        return name in self.blobs

    async def delete(self, names: Sequence[str]) -> None:
        for name in names:
            self.blobs.pop(name, None)


class FolderFileStorage:
    """Files in a folder, encrypted like anywhere else. Names come from the backend,
    never from a user."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    async def put(self, name: str, blob: bytes) -> None:
        def write() -> None:
            path = self._folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(blob)

        await asyncio.to_thread(write)

    async def get(self, name: str) -> bytes | None:
        try:
            return await asyncio.to_thread((self._folder / name).read_bytes)
        except FileNotFoundError:
            return None

    async def exists(self, name: str) -> bool:
        return await asyncio.to_thread((self._folder / name).is_file)

    async def delete(self, names: Sequence[str]) -> None:
        def remove() -> None:
            for name in names:
                (self._folder / name).unlink(missing_ok=True)
            for folder in {(self._folder / name).parent for name in names}:
                if folder.is_dir() and not any(folder.iterdir()):
                    folder.rmdir()

        await asyncio.to_thread(remove)
