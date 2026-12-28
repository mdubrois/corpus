"""Private Vercel Blob store. It receives random names and ciphertext only."""

# system imports
import logging
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager

# third-party imports
import httpx2
from vercel.api import session
from vercel.blob import (
    BlobCredentials,
    BlobError,
    BlobNotFoundError,
    BlobServiceOptions,
    delete_blob,
    get_blob,
    head_blob,
    put_blob,
)

# local imports
from app.adapters.outbound.constants import (
    VERCEL_BLOB_MAX_DELETED_AT_ONCE,
    VERCEL_BLOB_TIMEOUT_SECONDS,
    VERCEL_BLOB_TOKEN_PREFIX,
)
from app.domain.errors import Unavailable

logger = logging.getLogger(__name__)


class VercelBlobStorage:
    def __init__(
        self,
        token: str,
        client: Callable[[], httpx2.AsyncClient] | None = None,
    ) -> None:
        """``token`` looks like ``vercel_blob_rw_<store id>_<secret>``."""
        store_id = token.removeprefix(VERCEL_BLOB_TOKEN_PREFIX).partition("_")[0]
        credentials = BlobCredentials(token, store_id)
        self._options = BlobServiceOptions(credentials_factory=lambda: credentials)
        self._client = client or (
            lambda: httpx2.AsyncClient(timeout=VERCEL_BLOB_TIMEOUT_SECONDS)
        )

    @asynccontextmanager
    async def _session(self) -> AsyncIterator[None]:
        """One client per operation: an instance may be frozen between two requests."""
        try:
            async with session(
                service_options=[self._options], httpx_client_factory=self._client
            ):
                yield
        except BlobNotFoundError:
            raise
        except (BlobError, httpx2.HTTPError) as error:
            # The type only: a message could hold an address.
            logger.error("file storage failed: %s", type(error).__name__)
            raise Unavailable("documents_unavailable") from error

    async def put(self, name: str, blob: bytes) -> None:
        async with self._session():
            await put_blob(
                name,
                blob,
                access="private",
                content_type="application/octet-stream",
                allow_overwrite=True,  # a part can be sent again
            )

    async def get(self, name: str) -> bytes | None:
        try:
            async with self._session():
                return (await get_blob(name, access="private")).body
        except BlobNotFoundError:
            return None

    async def exists(self, name: str) -> bool:
        try:
            async with self._session():
                await head_blob(name)
        except BlobNotFoundError:
            return False
        return True

    async def delete(self, names: Sequence[str]) -> None:
        async with self._session():
            for start in range(0, len(names), VERCEL_BLOB_MAX_DELETED_AT_ONCE):
                await delete_blob(
                    names[start : start + VERCEL_BLOB_MAX_DELETED_AT_ONCE]
                )
