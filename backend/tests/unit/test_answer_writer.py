"""How an answer is read from Claude while it is being written."""

# system imports
import json
from typing import Any

# third-party imports
import anthropic
import httpx2
import pytest

from app.adapters.outbound.agent.answer import ClaudeAnswerWriter
from app.domain.account import Language
from app.domain.errors import Unavailable
from app.domain.search import (
    AnswerPiece,
    Excerpt,
    TextWritten,
    UrgentFound,
    Written,
)

# local imports
from tests.support import made_up_access

ANSWER = "## Genou\n\n- **Ménisque** fissuré \U0001f9b5"


def claude(
    monkeypatch: pytest.MonkeyPatch, text: str, stop_reason: str = "end_turn"
) -> None:
    """The Claude API under the real SDK, sending ``text`` a few characters at a
    time."""
    message = {
        "id": "msg",
        "type": "message",
        "role": "assistant",
        "model": "model",
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }
    events: list[dict[str, Any]] = [
        {"type": "message_start", "message": message},
        {
            "type": "content_block_start",
            "index": 0,
            "content_block": {"type": "text", "text": ""},
        },
        *(
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": text[start : start + 3]},
            }
            for start in range(0, len(text), 3)
        ),
        {"type": "content_block_stop", "index": 0},
        {
            "type": "message_delta",
            "delta": {"stop_reason": stop_reason, "stop_sequence": None},
            "usage": {"output_tokens": 1},
        },
        {"type": "message_stop"},
    ]
    stream = "".join(
        f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events
    )

    def answer(_: httpx2.Request) -> httpx2.Response:
        headers = {"content-type": "text/event-stream"}
        return httpx2.Response(200, headers=headers, content=stream.encode())

    real = anthropic.AsyncAnthropic

    def client(**options: Any) -> anthropic.AsyncAnthropic:
        http = httpx2.AsyncClient(transport=httpx2.MockTransport(answer))
        return real(**{**options, "max_retries": 0}, http_client=http)

    monkeypatch.setattr(anthropic, "AsyncAnthropic", client)


async def write() -> list[AnswerPiece]:
    writer = ClaudeAnswerWriter(access=made_up_access, model="model")
    excerpts = [Excerpt("IRM", "Ménisque fissuré")]
    return [piece async for piece in writer.answer("genou", excerpts, Language("fr"))]


async def test_an_answer_is_given_as_it_is_written(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    claude(
        monkeypatch,
        json.dumps({"urgent": True, "sources": [1], "answer": ANSWER}),
    )
    pieces = await write()
    assert pieces[0] == UrgentFound()
    assert pieces[-1] == Written([0], True)
    texts = [piece.text for piece in pieces if isinstance(piece, TextWritten)]
    assert len(texts) > 1
    assert "".join(texts) == ANSWER


@pytest.mark.parametrize("stop_reason", ["max_tokens", "refusal"])
async def test_a_cut_answer_fails(
    monkeypatch: pytest.MonkeyPatch, stop_reason: str
) -> None:
    claude(monkeypatch, '{"urgent": false, "sources": [1], "answer": "Le', stop_reason)
    with pytest.raises(Unavailable):
        await write()
