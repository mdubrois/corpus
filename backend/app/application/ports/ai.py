"""Ports for the account of the user at the AI provider, and exchange rates."""

# system imports
from typing import Protocol

# local imports
from app.domain.ai import KeyStatus


class AiProvider(Protocol):
    async def status(self, key: str) -> KeyStatus:
        """What a key has spent. Raises ``NotAllowed`` if it is refused."""
        ...


class ExchangeRates(Protocol):
    async def usd_per_eur(self) -> float:
        """Raises ``Unavailable`` if no rate is known."""
        ...
