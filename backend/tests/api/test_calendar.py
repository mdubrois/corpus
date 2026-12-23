"""Calendar over HTTP: the access, the import, what is shown, who may do it."""

# system imports
import io
import logging
import zipfile
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any

# third-party imports
import pytest

# local imports
from app.domain.calendar import CalendarEvent
from app.domain.errors import InvalidState
from tests.support import (
    T0,
    Browser,
    FakeCalendar,
    FakeCategorizer,
    FakeClock,
    make_app,
)

SYNC = "/calendar/sync"
DISCONNECTED = {"connected": False, "last_synced_at": None}


def event(id: str, title: str, days: float = 0, **more: Any) -> CalendarEvent:
    when = T0 + timedelta(days=days)
    return CalendarEvent(id=id, title=title, date_time=when, **more)


@pytest.fixture
def calendar() -> FakeCalendar:
    fake = FakeCalendar()
    fake.items = [
        event("k1", "Kiné", -7),
        event("k2", "Kiné", 7),
        event("d1", "Dr Martin - Marie Curie", 30),
        event("v1", "Vol Paris Rome", 60, all_day=True),
        event("m1", "Réunion budget", 1),
    ]
    return fake


@pytest.fixture
def categorizer() -> FakeCategorizer:
    return FakeCategorizer()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def app(calendar: FakeCalendar, categorizer: FakeCategorizer, clock: FakeClock) -> Any:
    return make_app(clock, calendar=calendar, categorizer=categorizer)


@pytest.fixture
def browser(app: Any) -> Browser:
    browser = Browser(app).sign_in("Marie Curie")
    browser.consent("ai_analysis")
    return browser


@pytest.fixture
def synced(browser: Browser) -> Browser:
    assert browser.connect_calendar().status_code == 200
    assert browser.call("POST", SYNC).status_code == 200
    return browser


def entries(browser: Browser, **params: Any) -> dict[str, Any]:
    items = browser.call("GET", "/entries", params=params).json()["items"]
    return {item["name"] + item["date_time"][:10]: item for item in items}


def named(browser: Browser, name: str, **params: Any) -> list[Any]:
    found = entries(browser, **params).values()
    return [item for item in found if item["name"] == name]


def test_imports_health_and_travel_only(
    synced: Browser, calendar: FakeCalendar
) -> None:
    token, start, end = calendar.asked[0]
    assert token == "refresh-code"
    assert start == datetime.fromisoformat("2025-01-15T00:00:00Z")
    assert end == datetime.fromisoformat("2026-07-17T00:00:00Z")
    found = entries(synced)
    assert [(e["name"], e["category"], e["all_day"]) for e in found.values()] == [
        ("Vol Paris Rome", "travel", True),
        ("Dr Martin", "doctor", False),
        ("Kiné", "physiotherapist", False),
        ("Kiné", "physiotherapist", False),
    ]
    first = named(synced, "Dr Martin")[0]
    assert first["hidden"] is False
    assert first["source"] == "google_calendar"
    assert first["calendar_url"] == f"https://calendar.example/d1/{calendar.address}"


def test_each_title_is_categorized_once(
    synced: Browser, calendar: FakeCalendar, categorizer: FakeCategorizer
) -> None:
    # One request, without repetition nor the name of the user.
    assert categorizer.asked == [
        ["Kiné", "Dr Martin", "Vol Paris Rome", "Réunion budget"]
    ]
    synced.call("POST", SYNC)
    assert len(categorizer.asked) == 1
    calendar.items.append(event("m2", "Réunion équipe", 2))
    synced.call("POST", SYNC)
    assert categorizer.asked[1:] == [["Réunion équipe"]]
    assert len(entries(synced)) == 4


def test_changes_in_the_calendar_are_followed(
    synced: Browser, calendar: FakeCalendar
) -> None:
    doctor = named(synced, "Dr Martin")[0]
    note = synced.add(kind="note", appointment_ids=[doctor["id"]]).json()
    moved = replace(calendar.items[0], date_time=T0 + timedelta(days=3))
    calendar.items = [moved, *calendar.items[1:2], *calendar.items[3:]]  # no d1
    synced.call("POST", SYNC)
    assert named(synced, "Dr Martin") == []
    assert len(named(synced, "Kiné")) == 2
    assert "Kiné2026-01-18" in entries(synced)
    notes = synced.call("GET", "/entries", params={"kind": "note"}).json()["items"]
    assert [(n["id"], n["appointment_ids"]) for n in notes] == [(note["id"], [])]


def test_appointments_older_than_the_window_are_kept(
    app: Any, synced: Browser, calendar: FakeCalendar, clock: FakeClock
) -> None:
    clock.tick(days=400)
    calendar.items = []
    later = Browser(app).sign_in("Marie Curie")
    later.call("POST", SYNC)
    assert set(entries(later)) == {
        "Kiné2026-01-08",
        "Kiné2026-01-22",
        "Dr Martin2026-02-14",
    }


def test_a_hidden_appointment_stays_hidden(
    synced: Browser, calendar: FakeCalendar
) -> None:
    travel = named(synced, "Vol Paris Rome")[0]
    path = f"/appointments/{travel['id']}/hidden"
    assert synced.call("PUT", path, json={"hidden": True}).json()["hidden"] is True
    calendar.items[3] = replace(calendar.items[3], date_time=T0 + timedelta(days=50))
    synced.call("POST", SYNC)
    assert named(synced, "Vol Paris Rome") == []
    shown = named(synced, "Vol Paris Rome", include_hidden=True)[0]
    assert (shown["hidden"], shown["date_time"][:10]) == (True, "2026-03-06")
    assert synced.call("PUT", path, json={"hidden": False}).status_code == 200
    assert len(named(synced, "Vol Paris Rome")) == 1


def test_only_appointments_can_be_hidden_and_by_their_owner(
    app: Any, synced: Browser
) -> None:
    body = {"hidden": True}
    note = synced.add(kind="note").json()["id"]
    path = f"/appointments/{note}/hidden"
    assert synced.call("PUT", path, json=body).status_code == 404
    doctor = named(synced, "Dr Martin")[0]["id"]
    paul = Browser(app).sign_in("Paul")
    path = f"/appointments/{doctor}/hidden"
    assert paul.call("PUT", path, json=body).status_code == 404
    assert len(named(synced, "Dr Martin")) == 1


def test_a_typed_appointment_can_be_hidden_and_corrected(browser: Browser) -> None:
    entry = browser.add(kind="appointment", name="Bilan").json()
    assert (entry["source"], entry["category"]) == (None, None)
    path = f"/appointments/{entry['id']}/hidden"
    browser.call("PUT", path, json={"hidden": True})
    change = {"kind": "appointment", "name": "Bilan 2", "date_time": T0.isoformat()}
    fixed = browser.call("PUT", f"/entries/{entry['id']}", json=change).json()
    assert (fixed["name"], fixed["hidden"]) == ("Bilan 2", True)


def test_an_imported_appointment_is_read_only(synced: Browser) -> None:
    path = f"/entries/{named(synced, 'Dr Martin')[0]['id']}"
    change = {"kind": "appointment", "name": "X", "date_time": T0.isoformat()}
    for refused in (
        synced.call("DELETE", path),
        synced.call("PUT", path, json=change),
    ):
        assert refused.status_code == 409
        assert refused.json()["error"]["code"] == "imported_entry"


def test_an_imported_appointment_can_be_corrected(
    app: Any, synced: Browser, calendar: FakeCalendar
) -> None:
    condition = synced.add(
        kind="condition", name="Tendinite", start_date="2026-01-01"
    ).json()["id"]
    doctor = named(synced, "Dr Martin", kind="appointment")[0]["id"]
    path = f"/appointments/{doctor}/correction"
    linked = synced.call(
        "PUT", path, json={"category": "cardiologist", "condition_ids": [condition]}
    ).json()
    assert (linked["condition_ids"], linked["category"]) == (
        [condition],
        "cardiologist",
    )
    assert linked["name"] == "Dr Martin"

    index = next(i for i, e in enumerate(calendar.items) if e.id == "d1")
    moved = calendar.items[index].date_time + timedelta(days=1)
    calendar.items[index] = replace(calendar.items[index], date_time=moved)
    synced.call("POST", SYNC)
    after = named(synced, "Dr Martin", kind="appointment")[0]
    assert (after["condition_ids"], after["category"]) == ([condition], "cardiologist")
    assert datetime.fromisoformat(after["date_time"]) == moved

    # Only to a condition of the same twin.
    refused = synced.call(
        "PUT", path, json={"category": "doctor", "condition_ids": [doctor]}
    )
    assert refused.json()["error"]["code"] == "linked_item_not_found"
    paul = Browser(app).sign_in("Paul")
    for links in ([condition], []):
        body = {"category": "doctor", "condition_ids": links}
        assert paul.call("PUT", path, json=body).status_code == 404

    cleared = synced.call(
        "PUT", path, json={"category": "doctor", "condition_ids": []}
    ).json()
    assert cleared["condition_ids"] == []


def test_the_location_follows_the_calendar_and_is_not_sent_to_the_ai(
    synced: Browser, calendar: FakeCalendar, categorizer: FakeCategorizer
) -> None:
    assert named(synced, "Dr Martin")[0]["location"] == ""
    index = next(i for i, e in enumerate(calendar.items) if e.id == "d1")
    place = "3 rue Curie, Paris https://video.example/?pwd=1" + " x" * 200
    calendar.items[index] = replace(calendar.items[index], location=place)
    calendar.items.append(event("d2", "Dr House", 40, location="Princeton"))
    synced.call("POST", SYNC)
    location = named(synced, "Dr Martin")[0]["location"]
    assert location.startswith("3 rue Curie, Paris x")
    assert len(location) == 300
    assert named(synced, "Dr House")[0]["location"] == "Princeton"
    assert categorizer.asked[-1] == ["Dr House"]


def test_a_corrected_category_goes_for_the_same_title_and_survives_a_new_one(
    synced: Browser, calendar: FakeCalendar, categorizer: FakeCategorizer
) -> None:
    asked = len(categorizer.asked)
    first, second = named(synced, "Kiné")
    body = {"category": "osteopath", "condition_ids": []}
    synced.call("PUT", f"/appointments/{first['id']}/correction", json=body)
    synced.call("POST", SYNC)
    assert [e["category"] for e in named(synced, "Kiné")] == ["osteopath"] * 2
    assert len(categorizer.asked) == asked  # nothing sent again

    # Renamed in the calendar to what the categorizer finds irrelevant: only the one
    # that the user corrected stays.
    calendar.items = [
        replace(e, title="Dîner") if e.title == "Kiné" else e for e in calendar.items
    ]
    synced.call("POST", SYNC)
    left = named(synced, "Dîner")
    assert [(e["id"], e["category"]) for e in left] == [(first["id"], "osteopath")]
    assert second["id"] not in [e["id"] for e in entries(synced).values()]


def test_the_ai_consent_is_needed(app: Any, categorizer: FakeCategorizer) -> None:
    browser = Browser(app).sign_in()
    for method, path in (("POST", "/calendar/authorization"), ("POST", SYNC)):
        refused = browser.call(method, path)
        assert refused.json()["error"]["code"] == "ai_consent_required"
    body = {"code": "code", "state": "x"}
    assert browser.call("PUT", "/calendar", json=body).status_code == 403
    browser.consent("ai_analysis")
    browser.connect_calendar()
    browser.consent("ai_analysis", granted=False)
    assert browser.call("POST", SYNC).status_code == 403
    assert categorizer.asked == []
    assert browser.call("GET", "/calendar").json()["connected"] is True
    assert browser.call("DELETE", "/calendar").status_code == 204


def test_the_storage_consent_is_needed(app: Any) -> None:
    browser = Browser(app).sign_in(consent=False)
    browser.consent("ai_analysis")
    for method, path in (
        ("GET", "/calendar"),
        ("POST", "/calendar/authorization"),
        ("POST", SYNC),
        ("DELETE", "/calendar"),
    ):
        refused = browser.call(method, path)
        assert refused.json()["error"]["code"] == "consent_required"


def test_the_access_is_bound_to_the_browser_and_the_account(
    app: Any, browser: Browser
) -> None:
    def finish(who: Browser, state: str) -> str:
        body = {"code": "code", "state": state}
        response = who.call("PUT", "/calendar", json=body)
        assert response.status_code == 409
        return str(response.json()["error"]["code"])

    def start(who: Browser) -> str:
        url = who.call("POST", "/calendar/authorization").json()["url"]
        return str(url.split("state=")[1])

    attacker = Browser(app).sign_in("Eve")
    attacker.consent("ai_analysis")
    foreign = start(attacker)
    assert finish(browser, foreign) == "calendar_connection_failed"  # no cookie
    start(browser)
    assert finish(browser, foreign) == "calendar_connection_failed"
    # Another account in the same browser, with the cookie of the first one.
    state = start(browser)
    browser.sign_in("Paul")
    browser.consent("ai_analysis")
    assert finish(browser, state) == "calendar_connection_failed"
    assert browser.connect_calendar("forged").status_code == 409
    assert browser.call("GET", "/calendar").json() == DISCONNECTED


def test_a_failed_import_changes_nothing(
    synced: Browser, calendar: FakeCalendar
) -> None:
    before = synced.call("GET", "/calendar").json()
    calendar.error = InvalidState("calendar_access_expired")
    calendar.items = []
    failed = synced.call("POST", SYNC)
    assert failed.status_code == 409
    assert failed.json()["error"]["code"] == "calendar_access_expired"
    assert synced.call("GET", "/calendar").json() == before
    assert len(entries(synced)) == 4


def test_disconnecting_revokes_the_access_and_keeps_the_appointments(
    synced: Browser, calendar: FakeCalendar
) -> None:
    assert synced.call("DELETE", "/calendar").status_code == 204
    assert calendar.revoked == ["refresh-code"]
    assert synced.call("GET", "/calendar").json() == DISCONNECTED
    assert synced.call("POST", SYNC).status_code == 404
    found = entries(synced).values()
    assert len(found) == 4
    assert {item["calendar_url"] for item in found} == {None}


def test_deleting_the_account_revokes_the_access(
    synced: Browser, calendar: FakeCalendar
) -> None:
    assert synced.call("DELETE", "/account").status_code == 204
    assert calendar.revoked == ["refresh-code"]


def test_an_old_sign_in_deletes_nothing(
    synced: Browser, calendar: FakeCalendar, clock: FakeClock
) -> None:
    clock.tick(minutes=11)
    assert synced.call("DELETE", "/account").status_code == 403
    assert calendar.revoked == []
    assert synced.call("GET", "/calendar").json()["connected"] is True


def test_the_export_has_the_event_id_but_no_address_nor_token(synced: Browser) -> None:
    url = synced.call("POST", "/exports").json()["url"].removeprefix("/api")
    archive = zipfile.ZipFile(io.BytesIO(synced.call("GET", url).content))
    content = "".join(archive.read(name).decode() for name in archive.namelist())
    assert '"source_ref": "d1"' in content
    for secret in (FakeCalendar.address, "refresh-code", "Curie", "budget"):
        assert secret not in content


def test_users_do_not_share_a_calendar(app: Any, synced: Browser) -> None:
    paul = Browser(app).sign_in("Paul")
    paul.consent("ai_analysis")
    assert paul.call("GET", "/calendar").json() == DISCONNECTED
    assert paul.call("POST", SYNC).status_code == 404
    assert paul.call("DELETE", "/calendar").status_code == 204
    assert synced.call("GET", "/calendar").json()["connected"] is True


def test_sync_is_rate_limited(browser: Browser) -> None:
    codes = [browser.call("POST", SYNC).status_code for _ in range(31)]
    assert codes[-2:] == [404, 429]


def test_nothing_personal_is_logged(
    browser: Browser, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    browser.connect_calendar()
    browser.call("POST", SYNC)
    browser.call("DELETE", "/calendar")
    assert '"calendar_connected"' in caplog.text
    assert '"calendar_disconnected"' in caplog.text
    for secret in ("refresh-code", "Kiné", FakeCalendar.address):
        assert secret not in caplog.text
