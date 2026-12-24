"""Ports of the search of documents by meaning."""

# system imports
from typing import Protocol

# local imports
from app.domain.account import Language
from app.domain.search import Chunk, Excerpt, Written


class Embedder(Protocol):
    """Turns texts into vectors that are close when the meanings are."""

    @property
    def model(self) -> str:
        """Vectors of two models cannot be compared."""
        ...

    async def embed(self, texts: list[str]) -> list[tuple[float, ...]]:
        """One vector of length 1 per text. Raises ``Unavailable``."""
        ...


class QueryExpander(Protocol):
    """Finds the words a searched document may use: "animal" may be written "chiens"."""

    async def expand(self, query: str) -> list[str]:
        """Related words or short expressions. Raises ``Unavailable``."""
        ...


class AnswerWriter(Protocol):
    """Answers a question from excerpts of the user's documents."""

    async def answer(
        self, question: str, excerpts: list[Excerpt], language: Language
    ) -> Written:
        """Raises ``Unavailable``."""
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
