"""The AI of a user: their own key, what it costs, and the most it may cost a month."""

# system imports
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

# local imports
from app.application.ports.ai import AiProvider, ExchangeRates
from app.application.ports.identity import IdentityRepository
from app.application.ports.system import Clock
from app.domain.account import Account
from app.domain.ai import Currency, Money, Tokens, month_of
from app.domain.errors import NotAllowed, Unavailable

logger = logging.getLogger(__name__)


class AiAccess:
    """The key of one user during one request, and what they may still spend."""

    def __init__(
        self,
        key: str,
        count: Callable[[Tokens], Awaitable[None]],
        left_usd: float | None = None,
    ) -> None:
        """``left_usd``: None without a limit."""
        self.key = key
        self._count = count
        self._left = left_usd
        self.refusal: NotAllowed | None = None
        """Why a request was refused, for those whose errors do not reach the user."""

    def check(self) -> None:
        """Call before each request to a model. Raises ``NotAllowed`` once the limit is
        reached: a task of many requests then stops on the way."""
        if self._left is not None and self._left <= 0:
            raise self.refuse("ai_limit_reached")

    def refuse(self, code: str) -> NotAllowed:
        """The error to raise, remembered in ``refusal``."""
        self.refusal = NotAllowed(code)
        return self.refusal

    async def record(self, tokens: Tokens, cost_usd: float | None) -> None:
        """Count what a request used. Never fails: its answer is already paid for."""
        if self._left is not None:
            self._left -= cost_usd or 0
        try:
            await self._count(tokens)
        except Exception as error:
            logger.error("AI usage not counted: %s", type(error).__name__)


@dataclass(frozen=True)
class AiUsage:
    """What the AI used since the start of the month."""

    month: date
    spent: Money
    limit: Money | None
    """In the currency of ``spent``."""
    tokens: Tokens


class AiService:
    def __init__(
        self,
        *,
        identities: IdentityRepository,
        provider: AiProvider,
        rates: ExchangeRates,
        clock: Clock,
    ) -> None:
        self._identities = identities
        self._provider = provider
        self._rates = rates
        self._clock = clock

    async def save_key(self, account: Account, key: str) -> None:
        """Keep a key, once the provider accepts it."""
        status = await self._provider.status(key)
        if not status.can_infer:
            raise NotAllowed("ai_key_refused")
        await self._change(account.id, ai_key=key)

    async def delete_key(self, account: Account) -> None:
        await self._change(account.id, ai_key=None)

    async def set_limit(self, account: Account, amount: float | None) -> None:
        """The most to spend in a month, in the currency of the account. None: no
        limit."""
        limit = None if amount is None else Money(amount, account.currency)
        await self._change(account.id, ai_limit=limit)

    async def usage(self, account: Account) -> AiUsage:
        """The price comes from the provider, which does not tell the tokens to such a
        key: those are the ones counted here."""
        if account.ai_key is None:
            raise NotAllowed("ai_key_missing")
        status = await self._provider.status(account.ai_key)
        currency, limit = account.currency, account.ai_limit
        spent = Money(status.spent_usd, Currency.USD)
        if currency is not Currency.USD or (limit and limit.currency is not currency):
            rate = await self._rates.usd_per_eur()
            spent = spent.to(currency, rate)
            limit = limit and limit.to(currency, rate)
        month = month_of(self._clock.now())
        tokens = await self._identities.ai_tokens(account.id, month)
        return AiUsage(month, spent, limit, tokens)

    async def open(self, account: Account) -> AiAccess | None:
        """What requests to the AI need. None without a key. Raises ``NotAllowed`` if
        the limit of the month is reached, and ``Unavailable`` if that is not known."""
        if account.ai_key is None:
            return None
        left = None
        if account.ai_limit:
            status = await self._provider.status(account.ai_key)
            left = await self._in_usd(account.ai_limit) - status.spent_usd

        async def count(tokens: Tokens) -> None:
            month = month_of(self._clock.now())
            await self._identities.add_ai_tokens(account.id, month, tokens)

        access = AiAccess(account.ai_key, count, left)
        access.check()
        return access

    async def _in_usd(self, limit: Money) -> float:
        if limit.currency is Currency.USD:
            return limit.amount
        try:
            rate = await self._rates.usd_per_eur()
        except Unavailable:
            # The AI must not stop with the source of the rates. One for one is close,
            # and the euro is usually worth more: the limit is then a little lower.
            rate = 1.0
        return limit.to(Currency.USD, rate).amount

    async def _change(self, account_id: str, **values: Any) -> None:
        """On the latest account: it may have changed while the provider answered."""
        account = await self._identities.get(account_id)
        if account:
            await self._identities.update(replace(account, **values))
