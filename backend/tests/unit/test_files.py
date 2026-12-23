"""File storages, and what they get to see."""

# system imports
import json
from pathlib import Path

# third-party imports
import httpx2
import pytest
from cryptography.exceptions import InvalidTag

# local imports
from app.adapters.outbound.encryption import MasterKeys
from app.adapters.outbound.files.encrypted import EncryptedDocumentFiles, FileStorage
from app.adapters.outbound.files.local import FolderFileStorage, InMemoryFileStorage
from app.adapters.outbound.files.vercel_blob import VercelBlobStorage
from app.adapters.outbound.health_repository import EncryptedHealthRepository
from app.adapters.outbound.memory.stores import InMemoryRecordStore
from app.domain.errors import Unavailable

TOKEN = "vercel_blob_rw_madeup_secret"  # gitleaks:allow
KEYS = MasterKeys({1: b"a" * 32})


class FakeBlobServer:
    """The few calls of the Vercel Blob API that are used."""

    def __init__(self) -> None:
        self.blobs: dict[str, bytes] = {}
        self.requests: list[httpx2.Request] = []
        self.down = False

    def client(self) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(transport=httpx2.MockTransport(self._answer))

    def _answer(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if self.down:
            return httpx2.Response(500, json={"error": {"code": "internal"}})
        if request.url.host.endswith("blob.vercel-storage.com"):
            blob = self.blobs.get(request.url.path.removeprefix("/"))
            return httpx2.Response(404 if blob is None else 200, content=blob or b"")
        if request.url.path.endswith("/delete"):
            for url in json.loads(request.content)["urls"]:
                self.blobs.pop(url, None)
            return httpx2.Response(200, json={})
        name = request.url.params.get("pathname") or request.url.params["url"]
        if request.method == "PUT":
            self.blobs[name] = request.content
        elif name not in self.blobs:
            return httpx2.Response(404, json={"error": {"code": "not_found"}})
        url = f"https://madeup.private.blob.vercel-storage.com/{name}"
        return httpx2.Response(
            200,
            json={
                "url": url,
                "downloadUrl": url,
                "pathname": name,
                "contentType": "application/octet-stream",
                "contentDisposition": "attachment",
                "cacheControl": "",
                "etag": "e",
                "size": len(self.blobs[name]),
                "uploadedAt": "2026-01-15T12:00:00Z",
            },
        )


@pytest.fixture(params=["memory", "folder", "vercel"])
def storage(request: pytest.FixtureRequest, tmp_path: Path) -> FileStorage:
    if request.param == "memory":
        return InMemoryFileStorage()
    if request.param == "folder":
        return FolderFileStorage(tmp_path)
    return VercelBlobStorage(TOKEN, FakeBlobServer().client)


async def test_a_storage_keeps_replaces_and_deletes(storage: FileStorage) -> None:
    await storage.put("documents/a/0", b"old")
    await storage.put("documents/a/0", b"new")
    await storage.put("documents/b/0", b"other")
    assert await storage.get("documents/a/0") == b"new"
    assert await storage.exists("documents/a/0")
    await storage.delete(["documents/a/0", "documents/a/1"])  # the second is missing
    assert await storage.get("documents/a/0") is None
    assert not await storage.exists("documents/a/0")
    assert await storage.get("documents/b/0") == b"other"


async def test_vercel_blobs_are_private_and_failures_are_ours() -> None:
    server = FakeBlobServer()
    storage = VercelBlobStorage(TOKEN, server.client)
    await storage.put("documents/a/0", b"x")
    assert server.requests[0].headers["x-vercel-blob-access"] == "private"
    server.down = True
    for call in (
        storage.put("a", b"x"),
        storage.get("a"),
        storage.exists("a"),
        storage.delete(["a"]),
    ):
        with pytest.raises(Unavailable, match="documents_unavailable"):
            await call


async def test_the_storage_sees_no_content_and_no_twin() -> None:
    records, storage = InMemoryRecordStore(), InMemoryFileStorage()
    for twin in ("twin-1", "twin-2"):
        await EncryptedHealthRepository(records, KEYS).create_twin(twin)
    files = EncryptedDocumentFiles(storage, records, KEYS)
    await files.put("twin-1", "file", 0, b"Radio du genou")
    assert await files.get("twin-1", "file", 0) == b"Radio du genou"
    [(name, blob)] = storage.blobs.items()
    assert b"genou" not in blob
    assert "twin" not in name
    # Neither another twin nor another place can open it.
    with pytest.raises(InvalidTag):
        await files.get("twin-2", "file", 0)
    storage.blobs["documents/file/1"] = blob
    with pytest.raises(InvalidTag):
        await files.get("twin-1", "file", 1)
