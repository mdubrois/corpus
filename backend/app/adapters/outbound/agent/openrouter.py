"""OpenRouter: every request to an AI goes through it. Only called with the user's AI
consent."""

# system imports
import logging
from itertools import batched
from typing import Any

# third-party imports
import httpx

# local imports
from app.adapters.outbound.constants import (
    EMBEDDING_BATCH_SIZE,
    NO_COLLECTION,
    OPENROUTER_API_URL,
    OPENROUTER_EMBEDDING_TIMEOUT_SECONDS,
)
from app.domain.errors import Unavailable
from app.domain.search import normalize

logger = logging.getLogger(__name__)


def claude_client(api_key: str, **options: Any) -> Any:
    """The Anthropic SDK, pointed at OpenRouter."""
    # Not at module load, for fast serverless cold starts.
    import anthropic

    # An explicit token: the SDK then ignores ANTHROPIC_API_KEY, which must not leak.
    return anthropic.AsyncAnthropic(
        auth_token=api_key, base_url=OPENROUTER_API_URL, **options
    )


class OpenRouterEmbedder:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._transport = transport

    @property
    def model(self) -> str:
        return self._model

    async def embed(
        self, texts: list[str], *, query: bool = False
    ) -> list[tuple[float, ...]]:
        kind = "query" if query else "document"
        vectors: list[tuple[float, ...]] = []
        async with httpx.AsyncClient(
            base_url=OPENROUTER_API_URL,
            headers={"Authorization": f"Bearer {self._api_key}"},
            timeout=OPENROUTER_EMBEDDING_TIMEOUT_SECONDS,
            transport=self._transport,
        ) as client:
            for batch in batched(texts, EMBEDDING_BATCH_SIZE, strict=False):
                vectors.extend(await self._embed(client, list(batch), kind))
        return vectors

    async def _embed(
        self, client: httpx.AsyncClient, texts: list[str], kind: str
    ) -> list[tuple[float, ...]]:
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
            data = sorted(response.json()["data"], key=lambda item: item["index"])
            if len(data) != len(texts):
                raise ValueError("missing vectors")
            return [normalize(item["embedding"]) for item in data]
        except httpx.HTTPStatusError as error:
            # Status only: the answer could quote the text.
            logger.error("embedding failed with status %s", error.response.status_code)
            busy = error.response.status_code == 429
            raise Unavailable("agent_busy" if busy else "agent_unavailable") from None
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            logger.error("embedding failed")
            raise Unavailable("agent_unavailable") from None
