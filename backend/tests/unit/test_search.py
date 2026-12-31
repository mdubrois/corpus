"""Chunks, ranking and the embeddings requests."""

# system imports
import itertools
import json
from typing import Any

# third-party imports
import httpx
import pytest

from app.adapters.outbound.agent.openrouter import OpenRouterEmbedder
from app.domain.errors import Unavailable
from app.domain.search import (
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    MAX_RELATED,
    context_around,
    find_terms,
    find_words,
    passage_at,
    related,
    split_text,
)

# local imports
from tests.support import made_up_access


def test_chunks_overlap_and_cover_the_whole_text() -> None:
    text = "mot " * 2000
    spans = split_text(text)
    assert spans[0][0] == 0 and spans[-1][1] == len(text)
    assert all(end - start <= CHUNK_SIZE for start, end in spans)
    assert all(b[0] == a[1] - CHUNK_OVERLAP for a, b in itertools.pairwise(spans))


def test_a_text_without_spaces_is_still_cut() -> None:
    assert split_text("x" * 3000)[-1][1] == 3000
    assert split_text("") == split_text("  \n ") == []


def test_only_what_is_close_to_the_best_match_is_kept() -> None:
    assert related({"a": 0.60, "b": 0.56, "c": 0.45}) == ["a", "b"]
    assert related({"a": 0.29, "b": 0.20}) == []
    assert len(related({str(n): 0.8 for n in range(50)})) == MAX_RELATED


def test_a_related_word_is_found_whole_or_plural() -> None:
    text = "Préparation. Les Chiens et les œdèmes."
    assert find_terms(text, ["chien"]) == text.index("Chiens")
    assert find_terms(text, ["rat", "pa"]) is None
    assert find_words(text, "PARAT") == text.index("paration")


def test_the_passage_shows_what_was_found() -> None:
    text = "rien " * 100 + "Ménisque fissuré " + "rien " * 100
    passage = passage_at(text, text.index("Ménisque"))
    assert "Ménisque fissuré" in passage and len(passage) < 260
    assert passage.startswith("… rien") and passage.endswith("rien …")


def test_the_context_is_two_chunks_around_without_repeats() -> None:
    text = " ".join(f"w{n:05}" for n in range(3000))
    spans = split_text(text)
    context = context_around(text, [spans[5][0], spans[6][0]])
    assert context == text[spans[3][0] : spans[8][1]].strip()
    assert "[…]" in context_around(text, [0, spans[12][0]])


def embedder(answer: Any, seen: list[dict[str, Any]]) -> OpenRouterEmbedder:
    def handle(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer made-up"
        body = json.loads(request.content)
        seen.append(body)
        return answer(body)

    return OpenRouterEmbedder(
        access=made_up_access, model="m", transport=httpx.MockTransport(handle)
    )


def vectors(body: dict[str, Any]) -> httpx.Response:
    data = [
        {"index": n, "embedding": [float(text), 1.0]}
        for n, text in enumerate(body["input"])
    ]
    return httpx.Response(200, json={"data": data[::-1]})


async def test_texts_are_embedded_in_batches_without_data_collection() -> None:
    seen: list[dict[str, Any]] = []
    found = await embedder(vectors, seen).embed([str(n) for n in range(40)])
    assert [len(body["input"]) for body in seen] == [32, 8]
    assert seen[0]["provider"] == {"data_collection": "deny"}
    assert seen[0]["input_type"] == "document"
    assert len(found) == 40
    assert found[0] == (0.0, 1.0)
    assert sum(value * value for value in found[39]) == pytest.approx(1)


@pytest.mark.parametrize(
    ("status", "code"), [(429, "agent_busy"), (500, "agent_unavailable")]
)
async def test_failures(status: int, code: str) -> None:
    with pytest.raises(Unavailable, match=code):
        await embedder(lambda _: httpx.Response(status), []).embed(["1"])
