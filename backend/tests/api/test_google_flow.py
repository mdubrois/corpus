"""The redirect flow with Google, with a fake provider."""

# system imports
from urllib.parse import parse_qs, urlsplit

# third-party imports
import pytest
from httpx import Response

# local imports
from tests.support import Browser, make_app

ALLOWED = {"auth_allowed_emails": "Marie@example.com; paul@example.com"}


def start(browser: Browser, next_path: str = "/timeline") -> str:
    response = browser.call("GET", "/auth/google/start", params={"next": next_path})
    assert response.status_code == 303
    return parse_qs(urlsplit(response.headers["location"]).query)["state"][0]


def finish(browser: Browser, state: str, code: str = "marie@example.com") -> Response:
    params = {"state": state, "code": code}
    return browser.call("GET", "/auth/google/callback", params=params)


def test_allowed_account_signs_in_and_returns_to_its_page() -> None:
    browser = Browser(make_app(**ALLOWED))
    response = finish(browser, start(browser))
    assert response.headers["location"] == "/timeline"
    assert browser.call("GET", "/session").json()["email"] == "marie@example.com"


def test_signing_in_again_finds_the_same_twin() -> None:
    app = make_app(**ALLOWED)
    first, second = Browser(app), Browser(app)
    for browser in (first, second):
        finish(browser, start(browser))
        browser.csrf = browser.call("GET", "/session").json()["csrf_token"]
    first.consent("health_storage")
    first.add(kind="note", name="Bonjour")
    assert second.call("GET", "/entries").json()["total"] == 1


@pytest.mark.parametrize(
    ("settings", "code", "error"),
    [
        (ALLOWED, "eve@example.com", "account_not_allowed"),
        ({}, "marie@example.com", "account_not_allowed"),  # empty list: nobody
        (ALLOWED, "forged", "sign_in_failed"),
        (ALLOWED, "", "sign_in_failed"),
    ],
)
def test_refused_sign_ins(settings: dict[str, str], code: str, error: str) -> None:
    browser = Browser(make_app(**settings))
    response = finish(browser, start(browser), code)
    assert response.headers["location"] == f"/login?error={error}"
    assert browser.call("GET", "/session").status_code == 401


def test_state_must_match_this_browser() -> None:
    app = make_app(**ALLOWED)
    victim, attacker = Browser(app), Browser(app)
    start(victim)
    response = finish(victim, start(attacker))
    assert response.headers["location"] == "/login?error=sign_in_failed"


def test_callback_cannot_be_replayed() -> None:
    browser = Browser(make_app(**ALLOWED))
    state = start(browser)
    finish(browser, state)
    assert "error" in finish(browser, state).headers["location"]


@pytest.mark.parametrize("target", ["https://evil.example", "//evil.example", "/a?b=c"])
def test_next_only_accepts_pages_of_the_app(target: str) -> None:
    response = Browser(make_app(**ALLOWED)).call(
        "GET", "/auth/google/start", params={"next": target}
    )
    assert response.status_code == 422


def test_each_user_gets_their_own_picture() -> None:
    app = make_app(**ALLOWED)
    for name in ("marie", "paul"):
        browser = Browser(app)
        finish(browser, start(browser), f"{name}@example.com")
        assert browser.call("GET", "/session").json()["has_picture"] is True
        response = browser.call("GET", "/session/picture")
        assert response.content.decode().endswith(name)
        assert response.headers["content-type"] == "image/png"
        assert response.headers["cache-control"] == "no-store"


def test_language_is_english_then_kept_across_sign_ins() -> None:
    app = make_app(**ALLOWED)
    first, second, paul = Browser(app), Browser(app), Browser(app)
    finish(first, start(first))
    session = first.call("GET", "/session").json()
    assert session["language"] == "en"
    first.csrf = session["csrf_token"]
    assert first.call("PUT", "/preferences", json={"language": "fr"}).is_success
    finish(second, start(second))
    assert second.call("GET", "/session").json()["language"] == "fr"
    finish(paul, start(paul), "paul@example.com")
    assert paul.call("GET", "/session").json()["language"] == "en"


def test_body_model_is_female_then_kept_across_sign_ins() -> None:
    app = make_app(**ALLOWED)
    first, second = Browser(app), Browser(app)
    finish(first, start(first))
    session = first.call("GET", "/session").json()
    assert session["body_model"] == "female"
    first.csrf = session["csrf_token"]
    assert first.call("PUT", "/preferences", json={"body_model": "male"}).is_success
    session = first.call("GET", "/session").json()
    assert session["body_model"] == "male"
    assert session["language"] == "en"  # a partial save keeps the other fields
    finish(second, start(second))
    assert second.call("GET", "/session").json()["body_model"] == "male"


def test_units_are_metric_then_kept_across_sign_ins() -> None:
    app = make_app(**ALLOWED)
    first, second = Browser(app), Browser(app)
    finish(first, start(first))
    session = first.call("GET", "/session").json()
    assert session["unit_system"] == "metric"
    first.csrf = session["csrf_token"]
    change = {"unit_system": "imperial"}
    assert first.call("PUT", "/preferences", json=change).is_success
    assert first.call("PUT", "/preferences", json={"language": "fr"}).is_success
    finish(second, start(second))
    assert second.call("GET", "/session").json()["unit_system"] == "imperial"


def test_preferences_are_checked() -> None:
    browser = Browser(make_app()).sign_in()
    assert browser.call("GET", "/session").json()["has_picture"] is False
    assert browser.call("GET", "/session/picture").status_code == 404
    for body in (
        {"language": "xx"},
        {"body_model": "other"},
        {"unit_system": "other"},
        {"language": "fr", "name": "x"},
        {},
    ):
        assert browser.call("PUT", "/preferences", json=body).status_code == 422
    browser.csrf = "wrong"
    refused = browser.call("PUT", "/preferences", json={"language": "fr"})
    assert refused.status_code == 403


def test_birth_date_is_saved_checked_and_erased() -> None:
    browser = Browser(make_app()).sign_in()

    def saved() -> str | None:
        return browser.call("GET", "/session").json()["birth_date"]

    def save(body: dict[str, str | None]) -> int:
        return browser.call("PUT", "/preferences", json=body).status_code

    assert saved() is None
    assert save({"birth_date": "1980-05-17"}) == 204
    assert save({"language": "fr"}) == 204  # a partial save keeps it
    assert saved() == "1980-05-17"
    for refused in ("2999-01-01", "1899-12-31", "17/05/1980"):
        assert save({"birth_date": refused}) == 422
    assert saved() == "1980-05-17"
    assert save({"birth_date": None}) == 204
    assert saved() is None


def test_sign_in_returns_only_to_a_page_or_a_settings_section() -> None:
    browser = Browser(make_app(**ALLOWED))

    def status(next_path: str) -> int:
        return browser.call(
            "GET", "/auth/google/start", params={"next": next_path}
        ).status_code

    assert status("/?settings=export") == 303
    assert status("/medications?settings=appearance") == 303
    assert status("/admin?tab=security-events") == 303
    assert status("/admin?tab=security-events&settings=appearance") == 303
    for refused in (
        "//evil.example",
        "/?next=//evil.example",
        "/?settings=a&x=1",
        "/?tab=//x",
    ):
        assert status(refused) == 422
