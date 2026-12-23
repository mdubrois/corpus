"""The backend refuses to start with unsafe settings."""

# system imports
from typing import Any

# third-party imports
import pytest
from pydantic import ValidationError

# local imports
from app.config import Settings

DEPLOYED: dict[str, Any] = {
    "vercel": True,
    "auth_dev_login": False,
    "app_url": "https://corpus.example",
    "database_url": "postgresql://u:p@db.example/corpus?sslmode=require",
    "google_client_id": "id",
    "google_client_secret": "secret",
}


def test_a_complete_deployment_is_accepted() -> None:
    settings = Settings(_env_file=None, **DEPLOYED)
    assert settings.secure_cookies
    assert settings.allowed_hosts == ["corpus.example"]


@pytest.mark.parametrize(
    "change",
    [
        {"auth_dev_login": True},
        {"database_url": ""},
        {"database_url": "postgresql://u:p@db.example/corpus"},
        {"app_url": "http://corpus.example"},
        {"google_client_secret": ""},
        {"google_client_id": "", "google_client_secret": ""},
        {"session_secret": "short"},
    ],
)
def test_unsafe_deployments_are_refused(change: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{**DEPLOYED, **change})


def test_secrets_are_not_printed() -> None:
    assert "u:p@db" not in repr(Settings(_env_file=None, **DEPLOYED))
