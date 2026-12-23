"""Port for the content of documents."""

# system imports
from typing import Protocol

# local imports
from app.domain.records import DocumentText, DocumentType


class DocumentFiles(Protocol):
    """Content of documents, in parts. Implementations encrypt before storing. All
    raise ``Unavailable`` if the storage does not answer."""

    async def put(
        self, twin_id: str, file_id: str, number: int, content: bytes
    ) -> None:
        """Store a part, or replace it."""
        ...

    async def get(self, twin_id: str, file_id: str, number: int) -> bytes | None: ...

    async def is_complete(self, file_id: str, parts: int) -> bool:
        """Whether the first ``parts`` parts are all stored."""
        ...

    async def delete(self, file_id: str, parts: int) -> None:
        """Delete the first ``parts`` parts, those that exist."""
        ...


class DocumentReader(Protocol):
    """Reads the text of an anonymised document. Sends it to an AI: only to be called
    with the user's AI consent."""

    async def read(self, mime_type: DocumentType, files: list[bytes]) -> DocumentText:
        """The text of the files, in their order. Raises ``Unavailable`` if it
        cannot be read now."""
        ...
