"""What is sent to Claude to read a document, and what is kept of its answers."""

# system imports
import base64
import io
import json
from datetime import date
from typing import Any

# third-party imports
import anthropic
import httpx2
import pytest
from pypdf import PdfReader, PdfWriter

from app.adapters.outbound.agent.documents import ClaudeDocumentReader, pdf_requests
from app.domain.errors import Unavailable
from app.domain.records import MAX_READ_PAGES, DocumentType, redact_identity

# local imports
from tests.support import made_up_access


class Api:
    """Stands for the Claude API, under the real SDK."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.requests: list[dict[str, Any]] = []
        self.status = 200
        self.stop_reason = "end_turn"
        real = anthropic.AsyncAnthropic

        def client(**options: Any) -> anthropic.AsyncAnthropic:
            http = httpx2.AsyncClient(transport=httpx2.MockTransport(self.answer))
            return real(**{**options, "max_retries": 0}, http_client=http)

        monkeypatch.setattr(anthropic, "AsyncAnthropic", client)

    def answer(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        if self.status != 200:
            error = {"type": "error", "error": {"type": "api_error", "message": "x"}}
            return httpx2.Response(self.status, json=error)
        first = body["messages"][0]["content"][0]["source"]["data"]
        text = f"page {base64.b64decode(first).decode()}"
        message = {
            "id": "msg",
            "type": "message",
            "role": "assistant",
            "model": body["model"],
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
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": text},
            },
            {"type": "content_block_stop", "index": 0},
            {
                "type": "message_delta",
                "delta": {"stop_reason": self.stop_reason, "stop_sequence": None},
                "usage": {"output_tokens": 1},
            },
            {"type": "message_stop"},
        ]
        stream = "".join(
            f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events
        )
        headers = {"content-type": "text/event-stream"}
        return httpx2.Response(200, content=stream.encode(), headers=headers)


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Api:
    return Api(monkeypatch)


READER = ClaudeDocumentReader(
    access=made_up_access, model="anthropic/claude-sonnet-5.6"
)


async def test_images_are_read_a_few_at_a_time_in_their_order(api: Api) -> None:
    files = [str(number).encode() for number in range(12)]
    read = await READER.read(DocumentType.PNG, files)
    assert (read.text, read.partial) == ("page 0\npage 5\npage 10", False)
    assert sorted(len(r["messages"][0]["content"]) for r in api.requests) == [2, 5, 5]
    assert {r["model"] for r in api.requests} == {"anthropic/claude-sonnet-5.6"}
    kept_by_no_one = {"data_collection": "deny", "zdr": True}
    assert all(r["provider"] == kept_by_no_one for r in api.requests)


async def test_a_cut_answer_is_told(api: Api) -> None:
    api.stop_reason = "max_tokens"
    assert (await READER.read(DocumentType.JPEG, [b"1"])).partial


async def test_a_failure_of_the_api_is_told(api: Api) -> None:
    api.status = 500
    with pytest.raises(Unavailable, match="agent_unavailable"):
        await READER.read(DocumentType.JPEG, [b"1"] * 12)


def _pdf(pages: int) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(100, 100)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def test_a_long_pdf_is_cut_and_its_end_left_out() -> None:
    requests, skipped = pdf_requests(_pdf(MAX_READ_PAGES + 1))
    pages = [
        len(PdfReader(io.BytesIO(base64.b64decode(block["source"]["data"]))).pages)
        for (block,) in requests
    ]
    assert (sum(pages), max(pages), skipped) == (MAX_READ_PAGES, 5, True)


def test_a_broken_pdf_is_refused() -> None:
    with pytest.raises(Unavailable, match="document_unreadable"):
        pdf_requests(b"%PDF-1.7 nothing")


def test_identity_is_removed_from_a_text() -> None:
    text = "Mme Marie DURAND, née le 03/02/1980\nm.d@mail.fr\nGenou 3/02/80"
    clean = redact_identity(text, "Marie Durand", None, date(1980, 2, 3))
    assert clean == "Mme […] […], née le […]\n[…]\nGenou […]"
