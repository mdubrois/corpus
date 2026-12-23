"""Ports for time, randomness and abuse protection."""

# system imports
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime:
        """Current time, timezone-aware (UTC)."""
        ...


class Secrets(Protocol):
    """Random ids and keyed hashes."""

    def new_id(self) -> str:
        """A new random UUIDv4."""
        ...

    def new_token(self) -> str:
        """A new unguessable token, safe in a cookie or a URL."""
        ...

    def digest(self, purpose: str, value: str) -> bytes:
        """Keyed hash of a value, different for each purpose. Not reversible."""
        ...


@dataclass(frozen=True)
class Limit:
    count: int
    window: timedelta


class RateLimiter(Protocol):
    async def hit(self, key: bytes, limits: tuple[Limit, ...], now: datetime) -> int:
        """Count one use of ``key``. Return 0, or the seconds to wait if any limit is
        exceeded."""
        ...
