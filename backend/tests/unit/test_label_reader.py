"""What is sent to Claude to read a label, and its answer."""

# system imports
import json
from typing import Any

# third-party imports
import anthropic
import httpx2
import pytest

# local imports
from app.adapters.outbound.agent.supplement_label import ClaudeLabelReader
from app.domain.errors import Unavailable
from app.domain.records import DocumentType
from tests.support import made_up_access, picture

READER = ClaudeLabelReader(access=made_up_access, model="claude-sonnet-5-6")


def answer_with(monkeypatch: pytest.MonkeyPatch, stop_reason: str) -> list[Any]:
    """Stands for the Claude API, under the real SDK. Gives the requests."""
    requests: list[Any] = []
    real = anthropic.AsyncAnthropic
    label = {
        "name": "Magnésium",
        "brand": "",
        "dosage": "2 gélules",
        "ingredients": ["Oxyde de magnésium"],
        "nutrients": ["Magnésium (300 mg)"],
    }

    def answer(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        requests.append(body)
        message = {
            "id": "msg",
            "type": "message",
            "role": "assistant",
            "model": body["model"],
            "content": [{"type": "text", "text": json.dumps(label)}],
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
        return httpx2.Response(200, json=message)

    def client(**options: Any) -> anthropic.AsyncAnthropic:
        http = httpx2.AsyncClient(transport=httpx2.MockTransport(answer))
        return real(**{**options, "max_retries": 0}, http_client=http)

    monkeypatch.setattr(anthropic, "AsyncAnthropic", client)
    return requests


async def test_a_photo_gives_the_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    requests = answer_with(monkeypatch, "end_turn")
    label = await READER.read(DocumentType.PNG, picture())
    assert (label.name, label.posology) == ("Magnésium", "2 gélules")
    assert label.ingredients == ["Oxyde de magnésium"]
    assert label.nutrients == ["Magnésium (300 mg)"]
    [request] = requests
    assert request["provider"] == {"data_collection": "deny", "zdr": True}
    [block] = request["messages"][0]["content"]
    assert block["source"]["media_type"] == "image/png"


async def test_a_cut_answer_is_not_used(monkeypatch: pytest.MonkeyPatch) -> None:
    answer_with(monkeypatch, "max_tokens")
    with pytest.raises(Unavailable):
        await READER.read(DocumentType.PNG, picture())
