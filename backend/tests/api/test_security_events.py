"""What each account can see of what happened on it, and what is never kept."""

# system imports
import json
import logging
from typing import Any

# third-party imports
import pytest

# local imports
from app.adapters.outbound.files.local import InMemoryFileStorage
from app.domain.security import SecurityEventKind
from tests.api.test_admin import SETTINGS, google, users
from tests.api.test_documents import IMAGE, upload
from tests.support import SYMPTOM, T0, Browser, FakeClock, make_app

FIREFOX = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:140.0) Firefox/140.0"


def events(browser: Browser, **body: Any) -> list[dict[str, Any]]:
    page = browser.call("POST", "/security-events/search", json=body)
    items: list[dict[str, Any]] = page.json()["items"]
    return items


def kinds(browser: Browser) -> list[str]:
    return [event["kind"] for event in events(browser)]


def test_a_sign_in_shows_when_and_from_where() -> None:
    browser = Browser(make_app())
    browser.http.headers["User-Agent"] = FIREFOX
    browser.sign_in(consent=False)
    [event] = events(browser)
    del event["id"]
    assert event == {
        "kind": "sign_in",
        "at": T0.isoformat().replace("+00:00", "Z"),
        "ip": "testclient",
        "device": "Firefox, Windows",
    }


def test_a_sign_in_with_google_is_recorded() -> None:
    marie = google(make_app(**SETTINGS), "marie")
    assert kinds(marie) == ["consent_granted", "sign_in"]


def test_events_belong_to_one_account_and_come_in_pages() -> None:
    app = make_app()
    marie, paul = Browser(app).sign_in("Marie"), Browser(app).sign_in("Paul")
    marie.call("POST", "/exports")
    assert kinds(marie) == ["export_requested", "consent_granted", "sign_in"]
    assert kinds(paul) == ["consent_granted", "sign_in"]
    assert [e["kind"] for e in events(marie, limit=1, offset=1)] == ["consent_granted"]
    too_many = marie.call("POST", "/security-events/search", json={"limit": 51})
    assert too_many.status_code == 422


def test_opening_documents_is_recorded_once_per_session() -> None:
    marie = Browser(make_app(files=InMemoryFileStorage())).sign_in()
    upload(marie, IMAGE)
    page = marie.call("GET", "/entries", params={"kind": "document"}).json()
    path = f"/documents/{page['items'][0]['id']}/parts/0"
    assert "documents_opened" not in kinds(marie)
    for _ in range(3):
        assert marie.call("GET", path).is_success
    assert kinds(marie).count("documents_opened") == 1
    marie.sign_in(consent=False)
    marie.call("GET", path)
    assert kinds(marie).count("documents_opened") == 2


def test_refusals_are_recorded_once_per_session() -> None:
    marie = Browser(make_app()).sign_in()
    good, marie.csrf = marie.csrf, "wrong"
    for _ in range(3):
        assert marie.add(**SYMPTOM).status_code == 403
    marie.csrf = good
    assert kinds(marie).count("permission_denied") == 1


def test_signing_out_everywhere_needs_no_recent_sign_in() -> None:
    clock = FakeClock()
    app = make_app(clock=clock)
    here, there = Browser(app).sign_in("Marie"), Browser(app).sign_in("Marie")
    paul = Browser(app).sign_in("Paul")
    clock.tick(minutes=30)
    assert here.call("DELETE", "/sessions").status_code == 204
    for browser in (here, there):
        assert browser.call("GET", "/session").status_code == 401
    assert paul.call("GET", "/session").is_success
    assert kinds(here.sign_in("Marie", consent=False))[1] == "sign_out_everywhere"


def test_events_are_deleted_within_12_months() -> None:
    clock = FakeClock()
    marie = Browser(make_app(clock=clock)).sign_in()
    clock.tick(days=300)
    marie.sign_in(consent=False)
    assert len(events(marie)) == 3
    clock.tick(days=65)
    marie.sign_in(consent=False)
    assert len(events(marie)) == 2


def test_a_deleted_account_leaves_one_event_that_names_nobody() -> None:
    app = make_app(**SETTINGS)
    paul, zoe, marie = (google(app, name) for name in ("paul", "zoe", "marie"))
    assert paul.call("DELETE", "/account").status_code == 204
    target = users(marie)["zoe@example.com"]["id"]
    assert marie.call("DELETE", f"/admin/users/{target}").status_code == 204
    identities = app.state.container.security_log._identities
    [owner] = identities.accounts
    assert {account for account, _ in identities._events} == {None, owner}
    kept = [event for account, event in identities._events if account is None]
    assert [event.kind for event in kept] == [SecurityEventKind.ACCOUNT_DELETED] * 2
    assert all(event.ip is None and event.device is None for event in kept)
    assert kinds(marie)[0] == "account_deleted_by_admin"
    assert zoe.call("GET", "/session").status_code == 401


def test_a_failure_to_record_does_not_block_the_user(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    app = make_app()

    async def fail(*_: object) -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr(app.state.container.security_log._identities, "add_event", fail)
    Browser(app).sign_in()
    assert "unhandled_error" in caplog.text
    assert "secret detail" not in caplog.text


def test_the_server_logs_hash_who_and_where(caplog: pytest.LogCaptureFixture) -> None:
    browser = Browser(make_app())
    with caplog.at_level(logging.INFO, "corpus.security"):
        browser.sign_in("Marie", consent=False)
        browser.call("DELETE", "/session")
        browser.http.cookies.set("corpus-session", "stolen")
        assert browser.call("GET", "/session").status_code == 401
    lines = [r.message for r in caplog.records if r.name == "corpus.security"]
    signed_in, signed_out, refused = map(json.loads, lines)
    assert signed_in["actor"]
    assert signed_in["actor"] == signed_out["actor"]
    assert signed_in["ip"] == refused["ip"]
    assert (refused["event"], refused["actor"]) == ("session_refused", None)
    assert "testclient" not in "".join(lines)
    assert "stolen" not in "".join(lines)


def test_events_are_sorted_by_each_column_in_both_directions() -> None:
    clock = FakeClock()
    marie = Browser(make_app(clock=clock))
    marie.http.headers["User-Agent"] = FIREFOX
    marie.sign_in()
    clock.tick(minutes=1)
    marie.http.headers["User-Agent"] = "curl"
    marie.call("POST", "/exports")
    latest = ["export_requested", "consent_granted", "sign_in"]
    assert kinds(marie) == latest

    def by(sort: str, descending: bool, **more: Any) -> list[str]:
        found = events(marie, sort=sort, descending=descending, **more)
        return [event["kind"] for event in found]

    assert by("date", False)[-1] == "export_requested"
    names = ["sign_in", "export_requested", "consent_granted"]
    assert by("event", False, kind_order=names) == names
    assert by("event", True, kind_order=names) == names[::-1]
    assert by("event", True, kind_order=names, limit=1, offset=1) == [names[1]]
    # Among equals, the latest first in both directions.
    assert by("device", False) == latest
    assert by("device", True) == ["consent_granted", "sign_in", "export_requested"]


def test_an_export_has_everything_and_needs_a_recent_sign_in() -> None:
    clock = FakeClock()
    marie = Browser(make_app(clock=clock)).sign_in()
    for _ in range(30):
        marie.consent("ai_analysis")
    page = marie.call("POST", "/security-events/export", json={}).json()
    assert page["total"] == len(page["items"]) == 33
    assert page["items"][0]["kind"] == "events_exported"
    clock.tick(minutes=11)
    refused = marie.call("POST", "/security-events/export", json={})
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "recent_sign_in_required"
