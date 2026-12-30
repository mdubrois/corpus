"""Use case on the space that the data of a user takes."""

# local imports
from app.application.documents import DocumentService
from app.application.ports.health import HealthRepository
from app.domain.records import MAX_STORAGE_PER_TWIN
from app.domain.storage import StorageUsage


class StorageService:
    def __init__(self, *, health: HealthRepository, documents: DocumentService) -> None:
        self._health = health
        self._documents = documents

    async def usage(self, twin_id: str) -> StorageUsage:
        """What is stored now. Only the documents have a limit."""
        return StorageUsage(
            documents=await self._documents.stored_bytes(twin_id),
            documents_limit=MAX_STORAGE_PER_TWIN,
            database=await self._health.sizes(twin_id),
        )
