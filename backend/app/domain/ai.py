"""What the AI costs, and the most a user wants to pay for it."""

# system imports
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum

MAX_AI_LIMIT = 100_000


class Currency(StrEnum):
    """Currency of the prices shown and typed. Euro until the user picks another."""

    EUR = "EUR"
    USD = "USD"


@dataclass(frozen=True)
class Money:
    amount: float
    currency: Currency

    def to(self, currency: Currency, usd_per_eur: float) -> "Money":
        """The same amount in another currency."""
        if currency is self.currency:
            return self
        rate = usd_per_eur if currency is Currency.USD else 1 / usd_per_eur
        return Money(self.amount * rate, currency)


@dataclass(frozen=True)
class Tokens:
    """Tokens sent to the models (``input``) and written by them (``output``)."""

    input: int = 0
    output: int = 0


@dataclass(frozen=True)
class KeyStatus:
    """What the AI provider says of a key."""

    spent_usd: float
    """This month, in UTC, whatever used the key."""
    can_infer: bool = True
    """False for a key that only manages others."""


def month_of(moment: datetime) -> date:
    """First day of the month in UTC, like the months of the AI provider."""
    return moment.astimezone(UTC).date().replace(day=1)
