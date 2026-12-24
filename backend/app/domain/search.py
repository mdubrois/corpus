"""Search of documents by meaning (the retrieval of a RAG). Pure Python."""

# system imports
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

# local imports
from app.domain.records import fold

CHUNK_SIZE = 1200
"""Characters. Small enough for a chunk to be about one thing."""
CHUNK_OVERLAP = 200
"""Characters shared with the next chunk, so that a sentence cut in two is found."""
MIN_SIMILARITY = 0.69
"""Below this, a chunk is unrelated. Measured with mistral-embed, whose similarities
are high even between unrelated texts. Measure again if the model changes."""
SIMILARITY_MARGIN = 0.035
"""How far below the best match another one is still kept."""
MAX_RELATED = 10
"""Documents found by their meaning alone."""
_MIN_TERM = 3
"""Shorter related words would be found everywhere."""
_BEFORE = 60
_AFTER = 180
"""Characters of a passage around what was found."""
CONTEXT_REACH = 2
"""Chunks given to the AI before and after the one that was found."""
MAX_SOURCES = 6
"""Documents an answer is written from."""


@dataclass(frozen=True)
class Chunk:
    """A piece of a document's text, as positions in it: the text is not copied."""

    start: int
    end: int
    vector: tuple[float, ...]
    """Of length 1, so that a dot product is the cosine similarity."""


@dataclass(frozen=True)
class Match:
    document_id: str
    passage: str | None
    """Part of the text that was found. None: only the name matched."""
    positions: tuple[int, ...] = ()
    """Where it was found in the text, to give it to the AI that writes an answer."""


@dataclass(frozen=True)
class Excerpt:
    """What the AI is given of a document to answer from."""

    name: str
    text: str


@dataclass(frozen=True)
class AnswerStarted:
    """An answer is about to be written from this many documents. 0: none of those
    found has a text, and nothing else follows."""

    documents: int


@dataclass(frozen=True)
class UrgentFound:
    """Told as soon as the AI says so, without waiting for the whole answer."""


@dataclass(frozen=True)
class TextWritten:
    """The next piece of an answer."""

    text: str


@dataclass(frozen=True)
class Written:
    """End of an answer of the AI. ``sources`` are positions in the excerpts,
    from 0."""

    sources: list[int]
    urgent: bool


@dataclass(frozen=True)
class AnswerDone:
    """End of an answer, with the documents it relies on."""

    source_ids: list[str]
    urgent: bool


type AnswerPiece = UrgentFound | TextWritten | Written
type AnswerEvent = AnswerStarted | UrgentFound | TextWritten | AnswerDone


def context_around(text: str, positions: Sequence[int]) -> str:
    """The chunk at each position with those around it, without repeating any."""
    spans = split_text(text)
    wanted: set[int] = set()
    for position in positions:
        found = [n for n, (start, _) in enumerate(spans) if start <= position]
        at = found[-1] if found else 0
        low, high = max(at - CONTEXT_REACH, 0), at + CONTEXT_REACH + 1
        wanted.update(range(low, min(high, len(spans))))
    pieces: list[tuple[int, int]] = []
    for number in sorted(wanted):
        start, end = spans[number]
        if pieces and start <= pieces[-1][1]:
            pieces[-1] = pieces[-1][0], end
        else:
            pieces.append((start, end))
    return "\n[…]\n".join(text[start:end].strip() for start, end in pieces)


def split_text(text: str) -> list[tuple[int, int]]:
    """Positions of overlapping chunks, cut at a line break or a space if possible."""
    spans: list[tuple[int, int]] = []
    start = 0
    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))
        if end < len(text):
            half = start + CHUNK_SIZE // 2
            cut = max(text.rfind("\n", half, end), text.rfind(" ", half, end))
            if cut > 0:
                end = cut
        if text[start:end].strip():
            spans.append((start, end))
        if end == len(text):
            break
        start = end - CHUNK_OVERLAP
    return spans


def find_terms(text: str, terms: Sequence[str]) -> int | None:
    """Position of the first of the ``terms`` written in ``text``, as a whole word or
    its plural. Case and accents are ignored."""
    words = [re.escape(fold(term.strip())) for term in terms]
    words = [word for word in words if len(word) >= _MIN_TERM]
    if not words:
        return None
    pattern = re.compile(rf"\b(?:{'|'.join(words)})(?:s|x|es)?\b")
    return _position(text, pattern)


def find_words(text: str, query: str) -> int | None:
    """Position of the first word of ``query``, even inside a longer one."""
    words = [re.escape(word) for word in fold(query).split()]
    return _position(text, re.compile("|".join(words))) if words else None


def _position(text: str, pattern: re.Pattern[str]) -> int | None:
    # Folding changes the length of some characters: keep where each one was.
    folded, origin = [], []
    for index, char in enumerate(text):
        for plain in fold(char):
            folded.append(plain)
            origin.append(index)
    found = pattern.search("".join(folded))
    return origin[found.start()] if found else None


def passage_at(text: str, position: int) -> str:
    """A few lines around a position, cut between words: what is found must be seen."""
    start = max(position - _BEFORE, 0)
    if start:
        space = text.find(" ", start, position)
        start = space + 1 if space >= 0 else start
    end = min(position + _AFTER, len(text))
    if end < len(text):
        space = text.rfind(" ", position, end)
        end = space if space > position else end
    passage = " ".join(text[start:end].split())
    return f"{'… ' if start else ''}{passage}{' …' if end < len(text) else ''}"


def normalize(vector: Sequence[float]) -> tuple[float, ...]:
    length = math.sqrt(math.sumprod(vector, vector))
    return tuple(value / length for value in vector) if length else tuple(vector)


def similarity(query: tuple[float, ...], chunk: Chunk) -> float:
    return math.sumprod(query, chunk.vector)


def related(scores: Mapping[str, float]) -> list[str]:
    """Ids of the documents whose best chunk is close to the query, best first."""
    if not scores:
        return []
    floor = max(MIN_SIMILARITY, max(scores.values()) - SIMILARITY_MARGIN)
    found = [key for key, score in scores.items() if score >= floor]
    return sorted(found, key=scores.__getitem__, reverse=True)[:MAX_RELATED]
