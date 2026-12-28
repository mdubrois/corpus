"""The model of the investigations, with recorded answers of OpenRouter."""

# system imports
import json
from typing import Any

# third-party imports
import httpx
import pytest
from dotty import InferenceRequest, Message
from dotty.domain.errors import ProviderError

# local imports
from app.adapters.outbound.agent import inference
from app.adapters.outbound.agent.inference import ThinkingModel
from app.adapters.outbound.agent.investigation import read_steps
from app.adapters.outbound.constants import WEB_PAGE
from app.domain.investigation import Source, Step

KEY = "made-up-key"  # gitleaks:allow
PAGE = {"type": WEB_PAGE, "url": "https://example.org/knee", "title": "Knee"}


def request(*messages: Message, **options: Any) -> InferenceRequest:
    return InferenceRequest(
        model="m",
        api_key=KEY,
        messages=messages or (Message(role="user", content="Why?"),),
        data_collection="deny",
        web_search=True,
        **options,
    )


def stream(*deltas: dict[str, Any], end: str | None = "stop") -> httpx.Response:
    chunks: list[dict[str, Any]] = [{"choices": [{"delta": delta}]} for delta in deltas]
    chunks.append({"choices": [{"delta": {}, "finish_reason": end}]})
    lines = [f"data: {json.dumps(chunk)}\n\n" for chunk in chunks]
    return httpx.Response(200, text=": comment\n\n" + "".join(lines) + "data: [DONE]\n")


def model(*responses: httpx.Response) -> tuple[ThinkingModel, list[Any]]:
    left, sent = list(responses), list[Any]()

    def answer(received: httpx.Request) -> httpx.Response:
        sent.append(json.loads(received.content))
        return left.pop(0)

    return ThinkingModel(httpx.MockTransport(answer)), sent


def reasoning(text: str, **more: Any) -> dict[str, Any]:
    detail = {"type": "reasoning.text", "index": 0, "text": text, **more}
    return {"reasoning_details": [detail]}


async def test_tells_thoughts_pages_and_text_as_they_come() -> None:
    citation = {"url": PAGE["url"], "title": "Knee", "content": "..."}
    note = {"type": "url_citation", "url_citation": citation}
    bad = {"type": "url_citation", "url_citation": {"url": "javascript:alert(1)"}}
    call = {"index": 0, "id": "c", "function": {"name": "read_entry"}}
    arguments = {"index": 0, "function": {"arguments": '{"entry_id": "e"}'}}
    asked, sent = model(
        stream(
            reasoning("Let me "),
            reasoning("look", signature="s"),
            {"annotations": [note, note, bad]},
            {"content": "Hel"},
            {"content": "lo"},
            {"tool_calls": [call]},
            {"tool_calls": [arguments]},
        )
    )
    told: list[str] = []
    reply = await asked.complete(request(), told.append)
    assert [json.loads(line) for line in told] == [
        {"kind": "thought", "text": "Let me "},
        {"kind": "thought", "text": "look"},
        {"kind": "page", "url": PAGE["url"], "title": "Knee"},
        {"kind": "text", "text": "Hel"},
        {"kind": "text", "text": "lo"},
    ]
    assert reply.text == "Hello"
    whole = reasoning("Let me look", signature="s")["reasoning_details"]
    assert reply.reasoning_details == [*whole, PAGE]
    assert reply.tool_calls[0].arguments == '{"entry_id": "e"}'
    assert sent[0]["reasoning"] == {"enabled": True}
    assert sent[0]["provider"] == {"data_collection": "deny"}
    assert KEY not in str(sent)


async def test_our_own_details_are_not_sent_back() -> None:
    details = reasoning("Thought")["reasoning_details"]
    asked, sent = model(stream({"content": "A"}))
    await asked.complete(
        request(
            Message(role="assistant", content="x", reasoning_details=[*details, PAGE]),
            Message(role="assistant", content="y", reasoning_details=[PAGE]),
            Message(role="user", content="Why?"),
        ),
        lambda _: None,
    )
    first, second, _ = sent[0]["messages"]
    assert first["reasoning_details"] == details
    assert "reasoning_details" not in second


async def test_tries_again_only_while_nothing_was_written(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(inference, "OPENROUTER_RETRY_DELAY_SECONDS", 0)
    busy = httpx.Response(429, text="secret")
    asked, sent = model(busy, stream({"content": "A"}))
    assert (await asked.complete(request(), lambda _: None)).text == "A"
    assert len(sent) == 2

    asked, sent = model(stream({"content": "A"}, end=None), stream())
    with pytest.raises(ProviderError):
        await asked.complete(request(), lambda _: None)
    assert len(sent) == 1

    asked, sent = model(httpx.Response(400, text="secret"))
    with pytest.raises(ProviderError) as error:
        await asked.complete(request(), lambda _: None)
    assert "secret" not in str(error.value)
    assert len(sent) == 1


def test_steps_are_those_of_the_last_turn() -> None:
    def called(name: str, arguments: str, result: Any) -> list[Message]:
        call = {"id": name, "name": name, "arguments": arguments}
        return [
            Message.model_validate({"role": "assistant", "tool_calls": [call]}),
            Message(role="tool", tool_call_id=name, content=result),
        ]

    steps = read_steps(
        [
            Message(role="user", content="Before"),
            *called("read_entry", "{}", '{"id": "old", "name": "Old"}'),
            Message(role="user", content="Now"),
            *called("list_entries", "{}", '{"items": [{"id": "a", "name": "A"}]}'),
            *called("read_metrics", "{}", '{"result": [{"metric": "steps"}]}'),
            *called("read_document", '{"document_id": "d"}', '{"name": "IRM"}'),
            *called("read_entry", "{}", "not_found"),
            Message(role="assistant", content="Done", reasoning_details=[PAGE]),
        ]
    )
    assert steps == [
        Step("read", tool="list_entries", sources=[Source("A", "a")]),
        Step("read", tool="read_metrics", sources=[Source("steps")]),
        Step("read", tool="read_document", sources=[Source("IRM", "d")]),
        Step("read", tool="read_entry"),
        Step("search", sources=[Source("Knee", url=PAGE["url"])]),
    ]
