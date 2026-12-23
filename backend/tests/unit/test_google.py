"""ID token checks, with a local signing key instead of Google's."""

# system imports
import time
from typing import Any
from urllib.parse import parse_qs, urlsplit

# third-party imports
import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

# local imports
from app.adapters.outbound.identity.google import GoogleIdentityProvider
from app.application.ports.identity import SignInAttempt
from app.domain.errors import InvalidCredential

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def google() -> GoogleIdentityProvider:
    provider = GoogleIdentityProvider(
        client_id="client", client_secret="unused", redirect_uri="https://app/cb"
    )
    provider._keys = {"k1": KEY.public_key()}
    provider._fetched_at = time.monotonic()
    return provider


def token(key: Any = KEY, **changes: Any) -> str:
    now = int(time.time())
    claims = {
        "iss": "https://accounts.google.com",
        "aud": "client",
        "sub": "42",
        "iat": now,
        "exp": now + 60,
        "nonce": "n",
        "email": "marie@example.com",
        "email_verified": True,
        "name": "Marie",
        **changes,
    }
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "k1"})


async def test_valid_token(google: GoogleIdentityProvider) -> None:
    identity = await google.verify(token(), "n")
    assert (identity.subject, identity.email) == ("google:42", "marie@example.com")


PICTURE = "https://lh3.googleusercontent.com/a/photo=s96-c"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


@pytest.mark.parametrize(
    ("url", "kept"),
    [
        (PICTURE, True),
        ("http://lh3.googleusercontent.com/a", False),
        ("https://googleusercontent.com.evil.example/a", False),
        ("https://evilgoogleusercontent.com/a", False),
        ("https://lh3.googleusercontent.com:8443/a", False),
        ("https://lh3.googleusercontent.com@169.254.169.254/a", False),
        ("https://[broken", False),
        (None, False),
    ],
)
async def test_only_google_pictures_are_kept(
    google: GoogleIdentityProvider, url: str | None, kept: bool
) -> None:
    identity = await google.verify(token(picture=url), "n")
    assert identity.picture_url == (url if kept else None)


@pytest.mark.parametrize(
    ("response", "media_type"),
    [
        (httpx.Response(200, content=PNG), "image/png"),
        (httpx.Response(200, content=b"\xff\xd8\xff0"), "image/jpeg"),
        (httpx.Response(200, content=b"<svg onload=x>"), None),
        (httpx.Response(200, content=PNG + b"0" * 600_000), None),
        (httpx.Response(302, headers={"location": "https://evil.example"}), None),
        (httpx.Response(404), None),
    ],
)
async def test_picture_download(
    response: httpx.Response, media_type: str | None
) -> None:
    hosts = []

    def answer(request: httpx.Request) -> httpx.Response:
        hosts.append(request.url.host)
        return response

    provider = GoogleIdentityProvider(
        client_id="client",
        client_secret="unused",
        redirect_uri="https://app/cb",
        transport=httpx.MockTransport(answer),
    )
    picture = await provider.picture(PICTURE)
    assert (picture.media_type if picture else None) == media_type
    assert await provider.picture("https://evil.example/a") is None
    assert hosts == ["lh3.googleusercontent.com"]


@pytest.mark.parametrize(
    "changes",
    [
        {"iss": "https://evil.example"},
        {"aud": "someone-else"},
        {"exp": 1},
        {"nonce": "replayed"},
        {"email_verified": False},
        {"key": OTHER_KEY},
    ],
)
async def test_bad_tokens_are_refused(
    google: GoogleIdentityProvider, changes: dict[str, Any]
) -> None:
    with pytest.raises((InvalidCredential, jwt.PyJWTError)):
        await google.verify(token(**changes), "n")


async def test_unsigned_token_is_refused(google: GoogleIdentityProvider) -> None:
    unsigned = jwt.encode({"sub": "42"}, None, algorithm="none", headers={"kid": "k1"})
    with pytest.raises(jwt.PyJWTError):
        await google.verify(unsigned, "n")


def test_authorization_url_uses_pkce_state_and_nonce(
    google: GoogleIdentityProvider,
) -> None:
    url = google.authorization_url(SignInAttempt("s", "n", "v" * 64, "/"))
    query = parse_qs(urlsplit(url).query)
    assert query["code_challenge_method"] == ["S256"]
    assert query["code_challenge"] != ["v" * 64]
    assert (query["state"], query["nonce"]) == (["s"], ["n"])
    assert query["scope"] == ["openid email profile"]
