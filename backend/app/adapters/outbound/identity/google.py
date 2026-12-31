"""Google sign-in: OIDC authorization code flow with PKCE."""

# system imports
import hmac
import time
from typing import Any
from urllib.parse import urlsplit

# third-party imports
import httpx
import jwt
from authlib.common.errors import AuthlibBaseError
from authlib.integrations.httpx_client import AsyncOAuth2Client

# local imports
from app.adapters.outbound.constants import (
    GOOGLE_AUTHORIZE_URL,
    GOOGLE_ISSUERS,
    GOOGLE_JWKS_TIMEOUT_SECONDS,
    GOOGLE_JWKS_TTL_SECONDS,
    GOOGLE_JWKS_URL,
    GOOGLE_PICTURE_DOMAIN,
    GOOGLE_PICTURE_MAX_BYTES,
    GOOGLE_PICTURE_TIMEOUT_SECONDS,
    GOOGLE_PICTURE_URL_MAX_LENGTH,
    GOOGLE_SIGN_IN_SCOPE,
    GOOGLE_SIGN_IN_TIMEOUT_SECONDS,
    GOOGLE_TOKEN_URL,
)
from app.application.ports.identity import SignInAttempt
from app.domain.account import ExternalIdentity, Picture
from app.domain.errors import InvalidCredential


def _is_picture_url(url: object) -> bool:
    """Only Google's image hosts, over HTTPS: the server is going to call this URL."""
    if not isinstance(url, str) or len(url) > GOOGLE_PICTURE_URL_MAX_LENGTH:
        return False
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    return (
        parts.scheme == "https"
        and (parts.hostname or "").endswith(GOOGLE_PICTURE_DOMAIN)
        and port is None
        and parts.username is None
    )


def _image_type(content: bytes) -> str | None:
    """Type read from the bytes, not from what the server declares."""
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None


class GoogleIdentityProvider:
    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._transport = transport
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri
        self._keys: dict[str, Any] = {}
        self._fetched_at = 0.0

    def _client(self) -> AsyncOAuth2Client:
        return AsyncOAuth2Client(
            client_id=self._client_id,
            client_secret=self._client_secret,
            redirect_uri=self._redirect_uri,
            scope=GOOGLE_SIGN_IN_SCOPE,
            code_challenge_method="S256",
            timeout=GOOGLE_SIGN_IN_TIMEOUT_SECONDS,
        )

    def authorization_url(self, attempt: SignInAttempt) -> str:
        url, _ = self._client().create_authorization_url(
            GOOGLE_AUTHORIZE_URL,
            state=attempt.state,
            nonce=attempt.nonce,
            code_verifier=attempt.code_verifier,
            prompt="select_account",
        )
        return str(url)

    async def exchange(self, code: str, attempt: SignInAttempt) -> ExternalIdentity:
        try:
            async with self._client() as client:
                token = await client.fetch_token(
                    GOOGLE_TOKEN_URL, code=code, code_verifier=attempt.code_verifier
                )
            return await self.verify(str(token.get("id_token", "")), attempt.nonce)
        except (AuthlibBaseError, httpx.HTTPError, jwt.PyJWTError) as error:
            raise InvalidCredential("sign_in_failed") from error

    async def verify(self, id_token: str, nonce: str) -> ExternalIdentity:
        """Check signature, issuer, audience, expiry and nonce of an ID token."""
        key = await self._signing_key(jwt.get_unverified_header(id_token).get("kid"))
        claims = jwt.decode(
            id_token,
            key=key,
            algorithms=["RS256"],
            audience=self._client_id,
            issuer=GOOGLE_ISSUERS,
            options={"require": ["exp", "iat", "sub", "aud", "iss", "nonce"]},
        )
        if not hmac.compare_digest(str(claims["nonce"]), nonce):
            raise InvalidCredential("sign_in_failed")
        if not claims.get("email_verified", False):
            raise InvalidCredential("email_not_verified")
        email = claims.get("email")
        picture = claims.get("picture")
        return ExternalIdentity(
            subject=f"google:{claims['sub']}",
            name=claims.get("name") or claims.get("given_name") or email or "",
            email=email,
            picture_url=picture if _is_picture_url(picture) else None,
        )

    async def picture(self, url: str) -> Picture | None:
        """Download from Google's image hosts only. Redirects are not followed."""
        if not _is_picture_url(url):
            return None
        content = b""
        try:
            async with (
                httpx.AsyncClient(
                    timeout=GOOGLE_PICTURE_TIMEOUT_SECONDS,
                    transport=self._transport,
                ) as client,
                client.stream("GET", url) as response,
            ):
                if response.status_code != httpx.codes.OK:
                    return None
                async for chunk in response.aiter_bytes():
                    content += chunk
                    if len(content) > GOOGLE_PICTURE_MAX_BYTES:
                        return None
        except httpx.HTTPError:
            return None
        media_type = _image_type(content)
        return Picture(content, media_type) if media_type else None

    async def _signing_key(self, kid: str | None) -> Any:
        expired = time.monotonic() - self._fetched_at > GOOGLE_JWKS_TTL_SECONDS
        if expired or kid not in self._keys:
            async with httpx.AsyncClient(timeout=GOOGLE_JWKS_TIMEOUT_SECONDS) as client:
                response = await client.get(GOOGLE_JWKS_URL)
                response.raise_for_status()
            jwks = jwt.PyJWKSet.from_dict(response.json())
            self._keys = {key.key_id: key for key in jwks.keys if key.key_id}
            self._fetched_at = time.monotonic()
        key = self._keys.get(kid or "")
        if key is None:
            raise InvalidCredential("sign_in_failed")
        return key
