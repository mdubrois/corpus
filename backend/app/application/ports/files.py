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


class DocumentPictures(Protocol):
    """Gives the images of a document that the health agent asks to see."""

    async def pictures(
        self, twin_id: str, record_id: str, numbers: list[int]
    ) -> tuple[DocumentType, dict[int, bytes]]:
        """The files with these numbers, from 1, without those that do not exist. A PDF
        is one file, 1, whatever is asked. Raises ``NotFound`` for a document that does
        not exist or is another twin's, and ``Unavailable`` if the storage does not
        answer."""
        ...


class DocumentReader(Protocol):
    """Reads the text of an anonymised document. Sends it to an AI: only to be called
    with the user's AI consent."""

    async def read(self, mime_type: DocumentType, files: list[bytes]) -> DocumentText:
        """The text of the files, in their order. Raises ``Unavailable`` if it
        cannot be read now."""
        ...
