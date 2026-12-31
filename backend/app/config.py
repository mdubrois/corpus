"""Settings, read from environment variables only (and ``backend/.env`` for local
dev)."""

# system imports
import re
from urllib.parse import parse_qs, urlsplit

# third-party imports
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_TLS_MODES = {"require", "verify-ca", "verify-full"}


def _addresses(value: str) -> frozenset[str]:
    parts = re.split(r"[;,]", value)
    return frozenset(part.strip().casefold() for part in parts if part.strip())


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    master_keys: SecretStr
    """Master encryption keys as ``version:base64`` pairs separated by ``;`` or ``,``.
    The highest version encrypts; older ones only decrypt, until keys are rewrapped."""

    identity_index_key: SecretStr = Field(min_length=32)
    """Keyed hash of Google subjects, to find an account without storing the subject.
    Never change it: existing accounts could not be found again."""

    session_secret: SecretStr = Field(min_length=32)
    """Keys the session, CSRF and rate-limit hashes. Changing it signs everyone out."""

    app_url: str = "http://localhost:5173"
    """Public origin of the app, used for the OAuth redirect and the origin check."""

    database_url: SecretStr | None = None
    """Postgres connection string. Unset: in-memory storage (local only)."""

    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    """OAuth web client. Unset: no Google sign-in."""

    withings_client_id: str | None = None
    withings_client_secret: SecretStr | None = None
    """Withings app. Unset: Withings cannot be connected."""

    oura_client_id: str | None = None
    oura_client_secret: SecretStr | None = None
    """Oura app. Unset: Oura cannot be connected."""

    auth_allowed_emails: str = ""
    """Google accounts that may sign in, separated by ``;`` or ``,``. Empty: nobody."""

    auth_admin_emails: str = ""
    """Those of the accounts above that also manage the site. Empty: nobody."""

    auth_dev_login: bool = False
    """Sign in with just a name. Refused on Vercel."""

    # Models of OpenRouter. The key is not here: each user gives their own.
    ai_model: str = "anthropic/claude-opus-5.6"
    """The health agent."""
    ai_calendar_model: str = "anthropic/claude-haiku-5.5"
    """Sorts the titles of calendar events."""
    ai_document_model: str = "anthropic/claude-haiku-5.5"
    """Reads the text of documents."""
    ai_search_model: str = "anthropic/claude-haiku-5.5"
    """Finds words related to what is searched in documents."""
    ai_answer_model: str = "anthropic/claude-haiku-5.5"
    """Answers a search from what the documents say."""
    embedding_model: str = "mongodb/voyage-4-lite"
    """Turns documents and searches into vectors. The similarity thresholds of
    ``domain/search.py`` were measured with this one."""

    blob_read_write_token: SecretStr | None = None
    """Private Vercel Blob store for documents. Unset: no document on Vercel, a folder
    locally."""
    documents_folder: str = ".documents"
    """Local only. Files in it are encrypted."""

    vercel: bool = False
    """Set to 1 by Vercel at runtime."""
    vercel_url: str | None = None
    vercel_branch_url: str | None = None
    """Hosts of this deployment, set by Vercel."""

    @property
    def allowed_emails(self) -> frozenset[str]:
        """``AUTH_ALLOWED_EMAILS`` as a set of lower-case addresses."""
        return _addresses(self.auth_allowed_emails)

    @property
    def admin_emails(self) -> frozenset[str]:
        """``AUTH_ADMIN_EMAILS``, in the same form."""
        return _addresses(self.auth_admin_emails)

    @property
    def allowed_origins(self) -> frozenset[str]:
        """Origins that may send state-changing requests."""
        hosts = [host for host in (self.vercel_url, self.vercel_branch_url) if host]
        return frozenset([self.app_url, *(f"https://{host}" for host in hosts)])

    @property
    def allowed_hosts(self) -> list[str]:
        """Values accepted in the ``Host`` header."""
        hosts = {urlsplit(origin).hostname or "" for origin in self.allowed_origins}
        return sorted(hosts if self.vercel else hosts | {"localhost", "127.0.0.1"})

    @property
    def secure_cookies(self) -> bool:
        """False only for plain-http local development."""
        return self.vercel or self.app_url.startswith("https://")

    @field_validator("app_url")
    @classmethod
    def _origin_only(cls, value: str) -> str:
        parts = urlsplit(value)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise ValueError("APP_URL must be an origin, e.g. https://example.com")
        return f"{parts.scheme}://{parts.netloc}"

    @field_validator(
        "database_url",
        "google_client_id",
        "google_client_secret",
        "withings_client_id",
        "withings_client_secret",
        "oura_client_id",
        "oura_client_secret",
        "blob_read_write_token",
        "vercel_url",
        "vercel_branch_url",
        mode="before",
    )
    @classmethod
    def _empty_is_unset(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @model_validator(mode="after")
    def _check(self) -> "Settings":
        if bool(self.google_client_id) != bool(self.google_client_secret):
            raise ValueError("Set both GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET.")
        if bool(self.withings_client_id) != bool(self.withings_client_secret):
            raise ValueError("Set both WITHINGS_CLIENT_ID and WITHINGS_CLIENT_SECRET.")
        if bool(self.oura_client_id) != bool(self.oura_client_secret):
            raise ValueError("Set both OURA_CLIENT_ID and OURA_CLIENT_SECRET.")
        if not self.google_client_id and not self.auth_dev_login:
            raise ValueError(
                "Configure Google (GOOGLE_CLIENT_ID) or enable AUTH_DEV_LOGIN."
            )
        token = self.blob_read_write_token
        if token and not re.fullmatch(
            r"vercel_blob_rw_[A-Za-z0-9]+_\w+", token.get_secret_value()
        ):
            raise ValueError("BLOB_READ_WRITE_TOKEN is not a Vercel Blob token.")
        if self.vercel:
            self._check_deployment()
        return self

    def _check_deployment(self) -> None:
        if self.auth_dev_login:
            raise ValueError("AUTH_DEV_LOGIN is for local development only.")
        if not self.app_url.startswith("https://"):
            raise ValueError("APP_URL must be the https origin of the deployment.")
        if self.database_url is None:
            raise ValueError("DATABASE_URL is required: instances share no memory.")
        query = parse_qs(urlsplit(self.database_url.get_secret_value()).query)
        if query.get("sslmode", [""])[0] not in _TLS_MODES:
            raise ValueError("DATABASE_URL must use TLS (sslmode=require).")
