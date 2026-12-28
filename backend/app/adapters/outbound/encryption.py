"""Application-level encryption (AES-256-GCM) with versioned master keys.

Each twin has its own random data key, stored wrapped by the master key. To move the
master keys to a KMS, replace ``MasterKeys``: nothing else sees them.
"""

# system imports
import base64
import binascii
import os
import re
from dataclasses import dataclass

# third-party imports
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

# local imports
from app.adapters.outbound.constants import (
    ENCRYPTION_KEY_BYTES,
    ENCRYPTION_NONCE_BYTES,
)


def new_data_key() -> bytes:
    return AESGCM.generate_key(bit_length=256)


def encrypt(key: bytes, plaintext: bytes, context: str) -> bytes:
    """Return nonce + ciphertext. ``context`` is authenticated: a blob copied to
    another row or another twin no longer decrypts."""
    nonce = os.urandom(ENCRYPTION_NONCE_BYTES)
    return nonce + AESGCM(key).encrypt(nonce, plaintext, context.encode())


def decrypt(key: bytes, blob: bytes, context: str) -> bytes:
    nonce, ciphertext = blob[:ENCRYPTION_NONCE_BYTES], blob[ENCRYPTION_NONCE_BYTES:]
    return AESGCM(key).decrypt(nonce, ciphertext, context.encode())


@dataclass(frozen=True)
class Sealed:
    """A blob encrypted by a master key, with the version needed to open it."""

    key_version: int
    blob: bytes


class MasterKeys:
    def __init__(self, keys: dict[int, bytes]) -> None:
        if not keys or any(len(key) != ENCRYPTION_KEY_BYTES for key in keys.values()):
            raise ValueError("MASTER_KEYS needs at least one 32-byte key.")
        self._keys = keys
        self.current_version = max(keys)

    @classmethod
    def parse(cls, text: str) -> "MasterKeys":
        """Parse ``1:base64;2:base64``."""
        keys: dict[int, bytes] = {}
        for part in filter(None, re.split(r"[;,\s]+", text)):
            version, _, encoded = part.partition(":")
            try:
                keys[int(version)] = base64.b64decode(encoded, validate=True)
            except (ValueError, binascii.Error):
                # ``from None``: the message must not carry any key material.
                raise ValueError("MASTER_KEYS must look like 1:<base64>") from None
        return cls(keys)

    def _derive(self, version: int, purpose: str) -> bytes:
        """One key per use, so the same key never protects two kinds of data."""
        return HKDF(
            algorithm=hashes.SHA256(),
            length=ENCRYPTION_KEY_BYTES,
            salt=None,
            info=purpose.encode(),
        ).derive(self._keys[version])

    def seal(self, purpose: str, plaintext: bytes, context: str) -> Sealed:
        version = self.current_version
        key = self._derive(version, purpose)
        return Sealed(version, encrypt(key, plaintext, context))

    def open(self, purpose: str, sealed: Sealed, context: str) -> bytes:
        key = self._derive(sealed.key_version, purpose)
        return decrypt(key, sealed.blob, context)
