"""OpenRouter: every request to an AI goes through it. Only called with the user's AI
consent."""

# system imports
import logging
from collections.abc import Callable
from itertools import batched
from typing import Any

# third-party imports
import httpx

# local imports
from app.adapters.outbound.constants import (
    EMBEDDING_BATCH_SIZE,
    NO_COLLECTION,
    OPENROUTER_ACCOUNT_TIMEOUT_SECONDS,
    OPENROUTER_API_URL,
    OPENROUTER_EMBEDDING_TIMEOUT_SECONDS,
)
from app.application.ai import AiAccess
from app.domain.ai import KeyStatus, Tokens
from app.domain.errors import NotAllowed, Unavailable
from app.domain.search import normalize

logger = logging.getLogger(__name__)

CurrentAccess = Callable[[], AiAccess]
"""Gives the key of the user whose request is running. Raises ``NotAllowed`` if they
have none."""
REFUSALS = {401: "ai_key_refused", 402: "ai_payment_refused", 403: "ai_payment_refused"}
"""Statuses that only the user can solve, at OpenRouter. A key over its own limit gets
402 or 403."""


def claude_client(access: AiAccess, **options: Any) -> Any:
    """The Anthropic SDK, pointed at OpenRouter. Refused once the user's limit is
    reached."""
    access.check()
    # Not at module load, for fast serverless cold starts.
    import anthropic

    # An explicit token: the SDK then ignores ANTHROPIC_API_KEY, which must not leak.
    return anthropic.AsyncAnthropic(
        auth_token=access.key, base_url=OPENROUTER_API_URL, **options
    )


async def record_claude(access: AiAccess, response: Any) -> None:
    """Count what an answer of Claude used. Cached tokens are input too."""
    usage = response.usage
    cached = (usage.cache_read_input_tokens, usage.cache_creation_input_tokens)
    read = usage.input_tokens + sum(tokens or 0 for tokens in cached)
    # The SDK does not know the cost, which OpenRouter adds.
    cost = getattr(usage, "cost", None)
    await access.record(Tokens(read, usage.output_tokens), cost)


class OpenRouterAccount:
    """What OpenRouter says of a key to the key itself: the price, not the tokens."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def status(self, key: str) -> KeyStatus:
        try:
            async with httpx.AsyncClient(
                base_url=OPENROUTER_API_URL,
                headers={"Authorization": f"Bearer {key}"},
                timeout=OPENROUTER_ACCOUNT_TIMEOUT_SECONDS,
                transport=self._transport,
            ) as client:
                response = await client.get("/v1/key")
            if response.status_code in {401, 403}:
                raise NotAllowed("ai_key_refused")
            response.raise_for_status()
            data = response.json()["data"]
            # The second is billed by a provider whose key the user gave to OpenRouter.
            spent = data["usage_monthly"] + (data.get("byok_usage_monthly") or 0)
            return KeyStatus(float(spent), not data.get("is_management_key"))
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            logger.error("reading the usage failed: %s", type(error).__name__)
            raise Unavailable("openrouter_unavailable") from None


class OpenRouterEmbedder:
    def __init__(
        self,
        *,
        access: CurrentAccess,
        model: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._access = access
        self._model = model
        self._transport = transport

    @property
    def model(self) -> str:
        return self._model

    async def embed(
        self, texts: list[str], *, query: bool = False
    ) -> list[tuple[float, ...]]:
        kind = "query" if query else "document"
        access = self._access()
        vectors: list[tuple[float, ...]] = []
        async with httpx.AsyncClient(
            base_url=OPENROUTER_API_URL,
            headers={"Authorization": f"Bearer {access.key}"},
            timeout=OPENROUTER_EMBEDDING_TIMEOUT_SECONDS,
            transport=self._transport,
        ) as client:
            for batch in batched(texts, EMBEDDING_BATCH_SIZE, strict=False):
                vectors.extend(await self._embed(client, access, list(batch), kind))
        return vectors

    async def _embed(
        self,
        client: httpx.AsyncClient,
        access: AiAccess,
        texts: list[str],
        kind: str,
    ) -> list[tuple[float, ...]]:
        access.check()
        # No zero retention: the model has no such provider. It may keep the texts.
        body = {
            "model": self._model,
            "input": texts,
            "input_type": kind,
            **NO_COLLECTION,
        }
        try:
            response = await client.post("/v1/embeddings", json=body)
            response.raise_for_status()
            answer = response.json()
            usage = answer.get("usage") or {}
            tokens = Tokens(input=usage.get("prompt_tokens") or 0)
            await access.record(tokens, usage.get("cost"))
            data = sorted(answer["data"], key=lambda item: item["index"])
            if len(data) != len(texts):
                raise ValueError("missing vectors")
            return [normalize(item["embedding"]) for item in data]
        except httpx.HTTPStatusError as error:
            # Status only: the answer could quote the text.
            logger.error("embedding failed with status %s", error.response.status_code)
            if code := REFUSALS.get(error.response.status_code):
                raise NotAllowed(code) from None
            busy = error.response.status_code == 429
            raise Unavailable("agent_busy" if busy else "agent_unavailable") from None
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            logger.error("embedding failed")
            raise Unavailable("agent_unavailable") from None
