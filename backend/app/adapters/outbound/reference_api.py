"""What the connectors of public reference data share: cache, retries, fixed host."""

# system imports
import asyncio
import time
from dataclasses import dataclass
from typing import Any

# third-party imports
import httpx

# local imports
from app.domain.errors import Unavailable

Params = list[tuple[str, str | int | float | bool | None]]


@dataclass
class _Cached:
    payload: Any
    etag: str | None
    fetched_at: float


@dataclass(frozen=True)
class ReferenceApiSettings:
    base_url: str
    """Hard-coded by each connector. Redirects are not followed: no other host can be
    reached."""
    unavailable: str
    """Error code when the source does not answer."""
    timeout_seconds: float
    attempts: int
    retry_delay_seconds: float
    cache_seconds: float
    cache_entries: int


class ReferenceApi:
    """Base of a connector. Nothing about the user is ever sent."""

    api: ReferenceApiSettings

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport
        self._cache: dict[str, _Cached] = {}

    async def _fetch(self, path: str, params: Params) -> Any:
        """GET with cache, revalidation and retries. None if the source has no match.

        If the source is down, an expired cached answer is better than none.
        """
        key = f"{path}?{params}"
        cached = self._cache.get(key)
        if cached and time.monotonic() - cached.fetched_at < self.api.cache_seconds:
            return cached.payload
        headers = {"If-None-Match": cached.etag} if cached and cached.etag else {}
        response = await self._get(path, params, headers)
        if response is None:
            if cached:
                return cached.payload
            raise Unavailable(self.api.unavailable)
        if response.status_code == httpx.codes.NOT_MODIFIED and cached:
            cached.fetched_at = time.monotonic()
            return cached.payload
        found = response.status_code == httpx.codes.OK
        payload = response.json() if found else None
        if len(self._cache) >= self.api.cache_entries:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = _Cached(
            payload, response.headers.get("etag"), time.monotonic()
        )
        return payload

    async def _get(
        self, path: str, params: Params, headers: dict[str, str]
    ) -> httpx.Response | None:
        """None when the source is unreachable, overloaded or refuses the request."""
        async with httpx.AsyncClient(
            base_url=self.api.base_url,
            timeout=self.api.timeout_seconds,
            follow_redirects=False,
            transport=self._transport,
        ) as client:
            for attempt in range(self.api.attempts):
                if attempt:
                    await asyncio.sleep(self.api.retry_delay_seconds * 2**attempt)
                try:
                    response = await client.get(
                        path, params=httpx.QueryParams(params), headers=headers
                    )
                except httpx.HTTPError:
                    continue
                if response.status_code in {200, 304, 404}:
                    return response
                if response.status_code < 500:
                    return None
        return None
