"""The pages of the admin: who can open them, what they show, and the erasure."""

# system imports
import json
import logging
from dataclasses import replace
from datetime import timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

# third-party imports
import pytest

# local imports
from app.adapters.outbound.files.local import InMemoryFileStorage
from tests.api.test_documents import IMAGE, start, upload
from tests.support import SYMPTOM, T0, Browser, FakeClock, make_app

SETTINGS = {
    "auth_allowed_emails": "marie@example.com; paul@example.com; zoe@example.com",
    "auth_admin_emails": "Marie@example.com, eve@example.com",
}


def google(app: Any, name: str) -> Browser:
    """Sign in with Google, and agree to the storage."""
    browser = Browser(app)
    begun = browser.call("GET", "/auth/google/start")
    state = parse_qs(urlsplit(begun.headers["location"]).query)["state"][0]
    params = {"state": state, "code": f"{name}@example.com"}
    browser.call("GET", "/auth/google/callback", params=params)
    session = browser.call("GET", "/session")
    if session.is_success:
        browser.csrf = session.json()["csrf_token"]
        browser.consent("health_storage")
    return browser


def users(admin: Browser, **params: int) -> dict[str, dict[str, Any]]:
    page = admin.call("GET", "/admin/users", params=params).json()
    return {user["email"]: user for user in page["items"]}


def error(response: Any) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def test_only_the_admin_can_list_or_delete_users(
    caplog: pytest.LogCaptureFixture,
) -> None:
    app = make_app(**SETTINGS)
    marie, paul = google(app, "marie"), google(app, "paul")
    target = users(marie)["marie@example.com"]["id"]
    assert marie.call("GET", "/session").json()["is_admin"] is True
    assert paul.call("GET", "/session").json()["is_admin"] is False
    with caplog.at_level(logging.INFO, "corpus.security"):
        assert error(paul.call("GET", "/admin/users")) == (403, "admin_required")
    assert json.loads(caplog.messages[-1])["reason"] == "admin"
    refused = paul.call("DELETE", f"/admin/users/{target}")
    assert error(refused) == (403, "admin_required")
    assert marie.call("GET", "/session").is_success


def test_an_admin_must_also_be_allowed_to_sign_in() -> None:
    eve = google(make_app(**SETTINGS), "eve")
    assert eve.call("GET", "/admin/users").status_code == 401


def test_nobody_is_admin_by_default_nor_with_a_development_account() -> None:
    marie = google(make_app(auth_allowed_emails="marie@example.com"), "marie")
    assert error(marie.call("GET", "/admin/users")) == (403, "admin_required")
    developer = Browser(make_app(**SETTINGS)).sign_in("marie@example.com")
    assert error(developer.call("GET", "/admin/users")) == (403, "admin_required")


def test_the_admin_sees_totals_and_dates_but_no_health_data() -> None:
    clock = FakeClock()
    app = make_app(clock=clock, files=InMemoryFileStorage(), **SETTINGS)
    paul = google(app, "paul")
    paul.add(**SYMPTOM)
    upload(paul, IMAGE)
    start(paul)  # not finished: it takes space, but is not a document yet
    clock.tick(days=2)
    google(app, "paul")
    clock.tick(minutes=1)
    marie = google(app, "marie")

    response = marie.call("GET", "/admin/users").json()
    assert response["total"] == 2
    assert [user["email"] for user in response["items"]] == [
        "marie@example.com",
        "paul@example.com",
    ]
    own, other = response["items"]
    assert (own["is_admin"], own["is_self"]) == (True, True)
    assert (other["is_admin"], other["is_self"]) == (False, False)
    assert other["created_at"] == T0.isoformat().replace("+00:00", "Z")
    assert other["last_sign_in_at"] > other["created_at"]
    assert other["document_count"] == 1
    assert other["documents"] == len(IMAGE) * 2
    assert other["storage"] > other["documents"]
    assert set(other) == {
        "id",
        "name",
        "email",
        "is_admin",
        "is_self",
        "created_at",
        "last_sign_in_at",
        "document_count",
        "documents",
        "storage",
    }


def test_users_come_in_pages() -> None:
    app = make_app(**SETTINGS)
    google(app, "paul")
    google(app, "zoe")
    marie = google(app, "marie")
    first, second = users(marie, limit=2), users(marie, limit=2, offset=2)
    assert (len(first), len(second)) == (2, 1)
    assert not first.keys() & second.keys()
    too_many = marie.call("GET", "/admin/users", params={"limit": 51})
    assert too_many.status_code == 422


async def test_an_older_account_shows_its_first_consent() -> None:
    app = make_app(**SETTINGS)
    google(app, "paul")
    marie = google(app, "marie")
    identities = app.state.container.admin._identities
    for account in await identities.all():
        if account.email == "paul@example.com":
            old = replace(account, created_at=None, last_sign_in_at=None)
            await identities.update(old)
    paul = users(marie)["paul@example.com"]
    assert paul["created_at"] == T0.isoformat().replace("+00:00", "Z")
    assert paul["last_sign_in_at"] is None


def test_deleting_a_user_erases_everything_and_nobody_else(
    caplog: pytest.LogCaptureFixture,
) -> None:
    files = InMemoryFileStorage()
    app = make_app(files=files, **SETTINGS)
    paul, zoe, marie = (google(app, name) for name in ("paul", "zoe", "marie"))
    for browser in (paul, zoe):
        browser.add(**SYMPTOM)
        upload(browser, IMAGE)
    path = f"/admin/users/{users(marie)['paul@example.com']['id']}"
    with caplog.at_level(logging.INFO, "corpus.security"):
        assert marie.call("DELETE", path).status_code == 204
    event = json.loads(caplog.messages[-1])
    assert event["event"] == "account_deleted_by_admin"
    assert event["actor"] and event["target"] and event["actor"] != event["target"]

    assert paul.call("GET", "/session").status_code == 401
    assert set(users(marie)) == {"marie@example.com", "zoe@example.com"}
    assert zoe.call("GET", "/entries").json()["total"] == 1
    assert len(files.blobs) == 1
    assert error(marie.call("DELETE", path)) == (404, "not_found")
    # Still on the allowlist: they can come back, with an empty account.
    assert google(app, "paul").call("GET", "/entries").json()["total"] == 0


def test_deleting_a_user_needs_a_recent_sign_in_and_the_csrf_token() -> None:
    clock = FakeClock()
    app = make_app(clock=clock, **SETTINGS)
    paul, marie = google(app, "paul"), google(app, "marie")
    path = f"/admin/users/{users(marie)['paul@example.com']['id']}"
    good, marie.csrf = marie.csrf, "wrong"
    assert error(marie.call("DELETE", path)) == (403, "bad_csrf_token")
    marie.csrf = good
    clock.tick(minutes=11)
    assert error(marie.call("DELETE", path)) == (403, "recent_sign_in_required")
    assert paul.call("GET", "/session").is_success


def test_admins_cannot_delete_themselves_there() -> None:
    marie = google(make_app(**SETTINGS), "marie")
    path = f"/admin/users/{users(marie)['marie@example.com']['id']}"
    assert error(marie.call("DELETE", path)) == (409, "own_account")


def search(admin: Browser, **filters: Any) -> dict[str, Any]:
    response = admin.call("POST", "/admin/security-events/search", json=filters)
    assert response.is_success
    page: dict[str, Any] = response.json()
    return page


def test_the_admin_sees_the_events_of_everyone() -> None:
    app = make_app(**SETTINGS)
    paul, zoe, marie = (google(app, name) for name in ("paul", "zoe", "marie"))
    assert zoe.call("DELETE", "/account").status_code == 204
    refused = paul.call("POST", "/admin/security-events/search", json={})
    assert error(refused) == (403, "admin_required")

    page = search(marie)
    found = [(e["user"] and e["user"]["email"], e["kind"]) for e in page["items"]]
    assert page["total"] == len(found) == 7
    assert found[:3] == [
        ("marie@example.com", "admin_events_opened"),
        ("paul@example.com", "permission_denied"),
        (None, "account_deleted"),
    ]
    assert page["items"][2]["ip"] is None
    # Opened twice, kept once.
    assert search(marie)["total"] == 7


def test_events_are_filtered_by_user_kind_and_date() -> None:
    clock = FakeClock()
    app = make_app(clock=clock, **SETTINGS)
    google(app, "paul")
    clock.tick(days=40)
    google(app, "paul")
    marie = google(app, "marie")
    search(marie)

    assert search(marie, name="PAUL example")["total"] == 4
    assert search(marie, name="nobody")["total"] == 0
    assert search(marie, kind="sign_in")["total"] == 3
    assert search(marie, kind="sign_in", name="paul@")["total"] == 2
    page = search(marie, kind="sign_in", limit=1, offset=1)
    assert (len(page["items"]), page["total"]) == (1, 3)

    first = T0.isoformat()
    assert search(marie, start=first, end=first)["total"] == 2
    later = (T0 + timedelta(seconds=1)).isoformat()
    assert search(marie, start=later, kind="sign_in")["total"] == 2
    assert search(marie, end=first, name="marie")["total"] == 0
    for wrong in ({"kind": "other"}, {"start": "2026-01-01T00:00:00"}, {"x": 1}):
        response = marie.call("POST", "/admin/security-events/search", json=wrong)
        assert response.status_code == 422


def test_events_are_sorted_by_user_and_exported_as_filtered() -> None:
    clock = FakeClock()
    app = make_app(clock=clock, **SETTINGS)
    paul, marie = google(app, "paul"), google(app, "marie")
    path = "/admin/security-events/export"
    assert error(paul.call("POST", path, json={})) == (403, "admin_required")

    def owners(descending: bool) -> list[str]:
        page = search(marie, sort="user", descending=descending, kind="sign_in")
        return [event["user"]["email"] for event in page["items"]]

    assert owners(True) == owners(False)[::-1]
    assert set(owners(True)) == {"marie@example.com", "paul@example.com"}

    exported = marie.call("POST", path, json={"kind": "sign_in", "name": "paul"})
    assert [e["user"]["email"] for e in exported.json()["items"]] == [
        "paul@example.com"
    ]
    assert search(marie)["items"][0]["kind"] == "admin_events_exported"
    clock.tick(minutes=11)
    assert error(marie.call("POST", path, json={})) == (403, "recent_sign_in_required")
