"""What OpenRouter and the central bank answer, and how requests are counted."""

# system imports
import json
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

# third-party imports
import httpx
import pytest
from dotty import InferenceRequest, Message
from dotty.domain.errors import ProviderError

# local imports
from app.adapters.outbound.agent.inference import ThinkingModel
from app.adapters.outbound.agent.openrouter import (
    OpenRouterAccount,
    OpenRouterEmbedder,
    record_claude,
)
from app.adapters.outbound.exchange import EcbRates
from app.application.ai import AiAccess
from app.domain.ai import KeyStatus, Tokens, month_of
from app.domain.errors import DomainError, NotAllowed, Unavailable
from tests.support import FakeClock

RATES = "<Cube currency='USD' rate='1.0597'/><Cube currency='JPY' rate='172.23'/>"


def transport(answer: Callable[[], httpx.Response]) -> httpx.MockTransport:
    return httpx.MockTransport(lambda _: answer())


def access(left: float | None = None) -> tuple[AiAccess, list[Tokens]]:
    counted: list[Tokens] = []

    async def count(tokens: Tokens) -> None:
        counted.append(tokens)

    return AiAccess("key", count, left), counted


def test_months_are_those_of_utc() -> None:
    paris = timezone(timedelta(hours=1))
    assert month_of(datetime(2026, 2, 1, 0, 30, tzinfo=paris)) == date(2026, 1, 1)
    assert month_of(datetime(2026, 2, 1, tzinfo=UTC)) == date(2026, 2, 1)


async def test_what_a_key_spent() -> None:
    data = {"usage": 99, "usage_monthly": 1.5, "byok_usage_monthly": 0.25}

    def handle(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://openrouter.ai/api/v1/key"
        assert request.headers["Authorization"] == "Bearer made-up"
        return httpx.Response(200, json={"data": data})

    account = OpenRouterAccount(httpx.MockTransport(handle))
    assert await account.status("made-up") == KeyStatus(1.75, True)


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (httpx.Response(401, text="secret"), NotAllowed("ai_key_refused")),
        (httpx.Response(500), Unavailable("openrouter_unavailable")),
        (httpx.Response(200, text="?"), Unavailable("openrouter_unavailable")),
        (httpx.Response(200, json={"data": {}}), Unavailable("openrouter_unavailable")),
    ],
)
async def test_failures_of_openrouter(
    answer: httpx.Response, expected: DomainError
) -> None:
    with pytest.raises(type(expected), match=expected.code):
        await OpenRouterAccount(transport(lambda: answer)).status("made-up")


async def test_the_rate_is_kept_and_an_old_one_is_better_than_none() -> None:
    clock, asked, answers = FakeClock(), list[int](), [httpx.Response(200, text=RATES)]

    def answer() -> httpx.Response:
        asked.append(1)
        return answers.pop() if answers else httpx.Response(503)

    rates = EcbRates(clock, transport(answer))
    assert [await rates.usd_per_eur() for _ in range(2)] == [1.0597, 1.0597]
    assert len(asked) == 1
    clock.tick(days=1)
    assert await rates.usd_per_eur() == 1.0597
    assert len(asked) == 2


@pytest.mark.parametrize("text", ["", "<Cube currency='USD' rate='0'/>"])
async def test_no_rate_is_made_up(text: str) -> None:
    rates = EcbRates(FakeClock(), transport(lambda: httpx.Response(200, text=text)))
    with pytest.raises(Unavailable, match="exchange_rate_unavailable"):
        await rates.usd_per_eur()


async def test_requests_stop_on_the_way_once_the_limit_is_reached() -> None:
    ai, counted = access(left=1.0)
    ai.check()
    await ai.record(Tokens(10, 5), 0.6)
    ai.check()
    await ai.record(Tokens(10, 5), 0.6)
    with pytest.raises(NotAllowed, match="ai_limit_reached"):
        ai.check()
    assert len(counted) == 2


async def test_an_answer_is_not_lost_when_it_cannot_be_counted() -> None:
    async def count(tokens: Tokens) -> None:
        raise RuntimeError

    await AiAccess("key", count).record(Tokens(1, 1), None)


async def test_cached_tokens_of_claude_are_counted() -> None:
    ai, counted = access(left=1.0)
    usage = SimpleNamespace(
        input_tokens=10,
        cache_read_input_tokens=5,
        cache_creation_input_tokens=None,
        output_tokens=3,
        cost=2.0,
    )
    await record_claude(ai, SimpleNamespace(usage=usage))
    assert counted == [Tokens(15, 3)]
    with pytest.raises(NotAllowed):
        ai.check()


async def test_embeddings_are_counted_and_refusals_explained() -> None:
    ai, counted = access()
    body = {
        "data": [{"index": 0, "embedding": [1.0]}],
        "usage": {"prompt_tokens": 7, "total_tokens": 7},
    }
    answers = [httpx.Response(402), httpx.Response(401), httpx.Response(200, json=body)]
    embedder = OpenRouterEmbedder(
        access=lambda: ai, model="m", transport=transport(lambda: answers.pop())
    )
    await embedder.embed(["knee"])
    assert counted == [Tokens(7, 0)]
    for code in ("ai_key_refused", "ai_payment_refused"):
        with pytest.raises(NotAllowed, match=code):
            await embedder.embed(["knee"])


def ask(answer: httpx.Response, ai: AiAccess) -> Any:
    request = InferenceRequest(
        model="m",
        api_key="key",
        messages=(Message(role="user", content="Why?"),),
        data_collection="deny",
        max_retries=0,
    )
    model = ThinkingModel(transport(lambda: answer), access=ai)
    return model.complete(request, lambda _: None)


def stream(end: str | None) -> httpx.Response:
    chunks = [
        {"choices": [{"delta": {"content": "A"}, "finish_reason": end}]},
        {
            "choices": [],
            "usage": {"prompt_tokens": 100, "completion_tokens": 9, "cost": 2.0},
        },
    ]
    text = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks)
    return httpx.Response(200, text=text)


async def test_the_investigations_count_and_stop_at_the_limit() -> None:
    ai, counted = access(left=1.0)
    assert (await ask(stream("stop"), ai)).text == "A"
    assert counted == [Tokens(100, 9)]
    with pytest.raises(ProviderError):
        await ask(stream("stop"), ai)
    assert len(counted) == 1
    assert ai.refusal and ai.refusal.code == "ai_limit_reached"


async def test_an_answer_cut_before_its_end_is_counted() -> None:
    ai, counted = access()
    with pytest.raises(ProviderError):
        await ask(stream(None), ai)
    assert counted == [Tokens(100, 9)]


async def test_a_refusal_during_an_investigation_is_remembered() -> None:
    ai, _ = access()
    with pytest.raises(ProviderError):
        await ask(httpx.Response(402, text="secret"), ai)
    assert ai.refusal and ai.refusal.code == "ai_payment_refused"
