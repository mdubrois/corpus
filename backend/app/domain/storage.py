"""The space that the data of a user takes."""

# system imports
from dataclasses import dataclass


@dataclass(frozen=True)
class DatabaseSizes:
    """Bytes of what the database holds for a twin, as stored: encrypted."""

    records: int
    """With the connections to trackers and calendars."""
    search_index: int
    investigations: int
    """What the agent keeps of them. The discussions shown are records."""


@dataclass(frozen=True)
class StoredDocuments:
    count: int
    """Without the uploads under way."""
    size: int
    """In bytes, uploads under way included."""


@dataclass(frozen=True)
class StorageUsage:
    document_count: int
    documents: int
    """Bytes of their content, uploads under way included."""
    documents_limit: int
    database: DatabaseSizes

    @property
    def total(self) -> int:
        database = self.database
        stored = database.records + database.search_index + database.investigations
        return self.documents + stored
