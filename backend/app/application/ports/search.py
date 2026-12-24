"""Ports of the search of documents by meaning."""

# system imports
from collections.abc import AsyncIterator
from typing import Protocol

# local imports
from app.domain.account import Language
from app.domain.search import AnswerPiece, Chunk, Excerpt


class Embedder(Protocol):
    """Turns texts into vectors that are close when the meanings are."""

    @property
    def model(self) -> str:
        """Vectors of two models cannot be compared."""
        ...

    async def embed(
        self, texts: list[str], *, query: bool = False
    ) -> list[tuple[float, ...]]:
        """One vector of length 1 per text. ``query``: they are searches, not parts
        of documents. Raises ``Unavailable``."""
        ...


class QueryExpander(Protocol):
    """Finds the words a searched document may use: "animal" may be written "chiens"."""

    async def expand(self, query: str) -> list[str]:
        """Related words or short expressions. Raises ``Unavailable``."""
        ...


class AnswerWriter(Protocol):
    """Answers a question from excerpts of the user's documents."""

    def answer(
        self, question: str, excerpts: list[Excerpt], language: Language
    ) -> AsyncIterator[AnswerPiece]:
        """The answer as it is written, then ``Written`` once it is whole. Raises
        ``Unavailable``, possibly after some pieces."""
        ...


class DocumentIndex(Protocol):
    """Chunks of the documents of a twin."""

    async def replace(
        self, twin_id: str, document_id: str, chunks: list[Chunk]
    ) -> None:
        """Replace all the chunks of a document. They are deleted with it."""
        ...

    async def chunks(self, twin_id: str) -> list[tuple[str, Chunk]]:
        """Every chunk, as (document id, chunk)."""
        ...
