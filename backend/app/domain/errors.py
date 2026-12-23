"""Domain errors. Inbound adapters map these to HTTP status codes in one place.

Errors carry a stable ``code``, never user data: the frontend translates the code.
"""


class DomainError(Exception):
    """Base class for every error raised by the domain or application layers."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class InvalidInput(DomainError):
    """A command carries values that break a business rule."""


class InvalidCredential(DomainError):
    """The identity provider's answer is missing, expired or forged."""


class NotFound(DomainError):
    """The object does not exist, or belongs to someone else (same answer)."""


class NotAllowed(DomainError):
    """The caller is known but may not do this (consent, recent sign-in...)."""


class InvalidState(DomainError):
    """The action is not possible in the current state."""


class RateLimited(DomainError):
    """Too many requests. Carries how long to wait."""

    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__("rate_limited")
        self.retry_after_seconds = retry_after_seconds


class Unavailable(DomainError):
    """A third-party service is down, busy or not configured."""
