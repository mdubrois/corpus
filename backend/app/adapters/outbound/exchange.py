"""Euro to dollar, from the daily reference rates of the European Central Bank. Nothing
about the user is sent."""

# system imports
import logging
import re
from datetime import datetime

# third-party imports
import httpx

# local imports
from app.adapters.outbound.constants import (
    ECB_RATES_URL,
    ECB_TIMEOUT_SECONDS,
    ECB_TTL,
)
from app.application.ports.system import Clock
from app.domain.errors import Unavailable

logger = logging.getLogger(__name__)

_USD = re.compile(r"currency=['\"]USD['\"]\s+rate=['\"](\d{1,3}(?:\.\d{1,10})?)['\"]")


class EcbRates:
    def __init__(
        self, clock: Clock, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._clock = clock
        self._transport = transport
        self._known: tuple[datetime, float] | None = None

    async def usd_per_eur(self) -> float:
        now = self._clock.now()
        if self._known and now - self._known[0] < ECB_TTL:
            return self._known[1]
        try:
            async with httpx.AsyncClient(
                timeout=ECB_TIMEOUT_SECONDS, transport=self._transport
            ) as client:
                response = await client.get(ECB_RATES_URL)
                response.raise_for_status()
            found = _USD.search(response.text)
            rate = float(found[1]) if found else 0.0
            if rate <= 0:
                raise ValueError("no rate")
        except (httpx.HTTPError, ValueError) as error:
            logger.warning("no exchange rate: %s", type(error).__name__)
            if self._known:  # an old rate is still close
                return self._known[1]
            raise Unavailable("exchange_rate_unavailable") from None
        self._known = now, rate
        return rate
