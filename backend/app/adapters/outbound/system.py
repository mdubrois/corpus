"""System clock, random identifiers and keyed hashes."""

# system imports
import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class SystemSecrets:
    """``subject`` hashes use their own long-lived key; the others follow the session
    secret, which can be rotated."""

    def __init__(self, *, session_secret: str, identity_index_key: str) -> None:
        self._session_secret = session_secret.encode()
        self._identity_index_key = identity_index_key.encode()

    def new_id(self) -> str:
        return str(uuid.uuid4())

    def new_token(self) -> str:
        return secrets.token_urlsafe(32)

    def digest(self, purpose: str, value: str) -> bytes:
        key = self._identity_index_key if purpose == "subject" else self._session_secret
        return hmac.new(key, f"{purpose}\0{value}".encode(), hashlib.sha256).digest()
