"""Trackers over HTTP: the key, the sync, what is shown, who may do it."""

# system imports
import io
import logging
import zipfile
from dataclasses import replace
from datetime import date, timedelta
from typing import Any

# third-party imports
import pytest

# local imports
from app.domain.errors import InvalidState, Unavailable
from app.domain.records import Activity, Sport
from app.domain.tracker import TrackerConnection
from tests.support import (
    SYMPTOM,
    T0,
    TRACKER_KEY,
    Browser,
    FakeClock,
    FakeTracker,
    make_app,
)

PATH = "/trackers/garmin"
DISCONNECTED = {
    "connected": False,
    "key_ending": None,
    "last_synced_at": None,
    "needs_confirmation": False,
    "last_weighing": None,
    "skipped": 0,
}
TODAY = T0.date()
RUN = Activity(
    name="",
    sport=Sport.RUNNING,
    start_time=T0 - timedelta(hours=2),
    end_time=T0 - timedelta(hours=1),
    source="garmin",
    source_ref="garmin-id-555",
    source_title="Village Running with Marie",
    source_url="https://connect.garmin.com/app/activity/garmin-id-555",
    distance_m=10_000,
    average_heart_rate_bpm=150,
)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def tracker() -> FakeTracker:
    return FakeTracker()


@pytest.fixture
def app(clock: FakeClock, tracker: FakeTracker) -> Any:
    return make_app(clock, tracker)


@pytest.fixture
def browser(app: Any) -> Browser:
    return Browser(app).sign_in()


def connect(browser: Browser, key: str = TRACKER_KEY) -> Any:
    return browser.call("PUT", PATH, json={"api_key": key})


def days(browser: Browser) -> Any:
    params = {"kind": "daily_summary", "limit": 100}
    return browser.call("GET", "/entries", params=params).json()


def test_only_the_end_of_the_key_is_ever_shown(browser: Browser) -> None:
    assert browser.call("GET", PATH).json() == DISCONNECTED
    connected = connect(browser)
    assert connected.json() == {
        **DISCONNECTED,
        "connected": True,
        "key_ending": TRACKER_KEY[-3:],
    }
    assert browser.call("GET", PATH).json() == connected.json()


@pytest.mark.parametrize("key", ["", "short", "x" * 600, "with space " * 4, "é" * 30])
def test_a_malformed_key_never_reaches_the_source(browser: Browser, key: str) -> None:
    assert connect(browser, key).status_code == 422
    assert browser.call("GET", PATH).json() == DISCONNECTED


def test_a_refused_key_is_not_saved(browser: Browser, tracker: FakeTracker) -> None:
    connect(browser)
    tracker.error = InvalidState("garmin_key_refused")
    refused = connect(browser, "another-key-that-is-refused")
    # Not 401: the app would think that the session is over.
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "garmin_key_refused"
    assert browser.call("GET", PATH).json()["key_ending"] == TRACKER_KEY[-3:]


def test_first_sync_covers_a_year_then_only_what_is_new(
    browser: Browser, tracker: FakeTracker, clock: FakeClock
) -> None:
    connect(browser)
    synced = browser.call("POST", f"{PATH}/sync").json()
    assert synced["last_synced_at"].startswith("2026-01-15T12:00")
    tomorrow = TODAY + timedelta(days=1)
    assert tracker.asked == [(TRACKER_KEY, TODAY - timedelta(days=365), tomorrow)]
    assert days(browser)["total"] == 366

    clock.tick(minutes=30)
    tracker.steps = 9500  # today went on
    browser.call("POST", f"{PATH}/sync")
    assert tracker.asked[-1][1:] == (TODAY - timedelta(days=7), tomorrow)
    page = days(browser)
    assert page["total"] == 366  # updated, not duplicated
    assert page["items"][0]["date"] == TODAY.isoformat()
    assert page["items"][0]["steps"] == {"count": 9500, "distance_m": None}
    assert page["items"][0]["spo2"] is None


def test_a_renewed_key_goes_on_where_the_last_one_stopped(
    browser: Browser, tracker: FakeTracker
) -> None:
    connect(browser)
    browser.call("POST", f"{PATH}/sync")
    renewed = connect(browser, "renewed-key-for-the-tests-abc").json()
    assert renewed["key_ending"] == "abc"
    assert renewed["last_synced_at"] is not None
    browser.call("POST", f"{PATH}/sync")
    assert tracker.asked[-1][:2] == (
        "renewed-key-for-the-tests-abc",
        TODAY - timedelta(days=7),
    )


def test_after_a_long_absence_at_most_a_year_is_asked(
    app: Any, browser: Browser, tracker: FakeTracker, clock: FakeClock
) -> None:
    connect(browser)
    browser.call("POST", f"{PATH}/sync")
    clock.tick(days=800)
    browser = Browser(app).sign_in()
    browser.call("POST", f"{PATH}/sync")
    now = clock.now().date()
    assert tracker.asked[-1][1] == now - timedelta(days=365)


def test_a_failed_sync_keeps_everything_and_can_be_retried(
    browser: Browser, tracker: FakeTracker
) -> None:
    connect(browser)
    tracker.error = Unavailable("garmin_unavailable")
    failed = browser.call("POST", f"{PATH}/sync")
    assert failed.status_code == 503
    assert failed.json()["error"]["code"] == "garmin_unavailable"
    assert browser.call("GET", PATH).json()["last_synced_at"] is None
    assert browser.call("GET", "/metrics").status_code == 200
    tracker.error = None
    browser.call("POST", f"{PATH}/sync")
    assert tracker.asked[0][1] == TODAY - timedelta(days=365)


def test_sync_without_a_connection(browser: Browser) -> None:
    response = browser.call("POST", f"{PATH}/sync")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "tracker_not_connected"


def test_disconnecting_forgets_the_key_and_keeps_the_days(browser: Browser) -> None:
    connect(browser)
    browser.call("POST", f"{PATH}/sync")
    assert browser.call("DELETE", PATH).status_code == 204
    assert browser.call("GET", PATH).json() == DISCONNECTED
    assert days(browser)["total"] == 366
    assert browser.call("DELETE", PATH).status_code == 204


def test_imported_days_are_in_the_charts_but_do_not_bury_the_timeline(
    browser: Browser,
) -> None:
    browser.add(kind="measurement", metric="resting_heart_rate", value=61)
    connect(browser)
    browser.call("POST", f"{PATH}/sync")
    series = {
        s["metric"]: s
        for s in browser.call("GET", "/metrics", params={"days": 30}).json()
    }
    assert [p["value"] for p in series["steps"]["points"]] == [8000] * 29
    # Today's total is not final yet, but its resting heart rate is shown.
    assert len(series["resting_heart_rate"]["points"]) == 31  # one was typed
    heart = [p["value"] for p in series["resting_heart_rate"]["points"]]
    assert set(heart) == {55, 61}
    moments = [p["occurred_at"] for p in series["resting_heart_rate"]["points"]]
    assert moments == sorted(moments)
    everything = browser.call("GET", "/entries").json()
    assert [item["kind"] for item in everything["items"]] == ["measurement"]


def test_an_imported_day_is_read_only(browser: Browser) -> None:
    connect(browser)
    browser.call("POST", f"{PATH}/sync")
    path = f"/entries/{days(browser)['items'][0]['id']}"
    refused = browser.call("DELETE", path)
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "imported_entry"
    change = {**SYMPTOM, "date_time": T0.isoformat()}
    assert browser.call("PUT", path, json=change).status_code == 409


def activities(browser: Browser) -> list[Any]:
    params = {"kind": "activity"}
    items: list[Any] = browser.call("GET", "/entries", params=params).json()["items"]
    return items


def test_activities_are_imported_once_and_updated(
    browser: Browser, tracker: FakeTracker
) -> None:
    tracker.activities = [RUN]
    connect(browser)
    browser.call("POST", f"{PATH}/sync")
    [first] = activities(browser)
    assert (first["sport"], first["source"], first["name"]) == ("running", "garmin", "")
    assert first["average_heart_rate_bpm"] == 150
    assert "source_ref" not in first
    assert first["source_title"] == "Village Running with"  # the user is Marie
    assert first["source_url"] == RUN.source_url
    tracker.activities = [
        replace(RUN, distance_m=11_000),
        replace(RUN, source_ref="garmin-id-556", sport=Sport.YOGA),
    ]
    browser.call("POST", f"{PATH}/sync")
    found = {item["sport"]: item for item in activities(browser)}
    assert set(found) == {"running", "yoga"}
    assert found["running"]["id"] == first["id"]
    assert found["running"]["distance_m"] == 11_000


def test_only_the_texts_of_an_imported_activity_can_change(
    browser: Browser, tracker: FakeTracker
) -> None:
    tracker.activities = [RUN]
    connect(browser)
    browser.call("POST", f"{PATH}/sync")
    path = f"/entries/{activities(browser)[0]['id']}"
    body = {
        "kind": "activity",
        "name": "Morning run",
        "description": "Knee hurt",
        "sport": "yoga",
        "start_time": T0.isoformat(),
        "end_time": T0.isoformat(),
    }
    changed = browser.call("PUT", path, json=body).json()
    assert (changed["name"], changed["description"]) == ("Morning run", "Knee hurt")
    assert (changed["sport"], changed["distance_m"]) == ("running", 10_000)
    tracker.activities = [replace(RUN, distance_m=12_000)]
    browser.call("POST", f"{PATH}/sync")
    [synced] = activities(browser)
    assert (synced["name"], synced["distance_m"]) == ("Morning run", 12_000)
    unnamed = browser.call("PUT", path, json={**body, "name": ""}).json()
    assert (unnamed["name"], unnamed["source_title"]) == ("", "Village Running with")
    typed = browser.call("POST", "/entries", json={**body, "name": ""})
    assert typed.json()["error"]["code"] == "empty_name"
    refused = browser.call("DELETE", path)
    assert refused.json()["error"]["code"] == "imported_entry"


def test_a_symptom_can_be_linked_to_an_imported_activity(
    browser: Browser, tracker: FakeTracker
) -> None:
    tracker.activities = [RUN]
    connect(browser)
    browser.call("POST", f"{PATH}/sync")
    run = activities(browser)[0]["id"]
    body = {**SYMPTOM, "date_time": T0.isoformat(), "activity_ids": [run, run]}
    symptom = browser.call("POST", "/entries", json=body).json()
    assert symptom["activity_ids"] == [run]
    wrong = browser.call(
        "POST", "/entries", json={**body, "activity_ids": [symptom["id"]]}
    )
    assert wrong.json()["error"]["code"] == "linked_item_not_found"


def test_a_connection_from_before_activities_reads_the_year_again() -> None:
    before = TrackerConnection(
        api_key=TRACKER_KEY, synced_through=TODAY, last_synced_at=T0
    )
    assert before.days_to_sync(T0)[0] == TODAY - timedelta(days=365)
    assert before.synced(T0).days_to_sync(T0)[0] == TODAY - timedelta(days=7)


def test_imported_data_is_not_sent_for_an_analysis(
    browser: Browser, tracker: FakeTracker
) -> None:
    tracker.activities = [RUN]
    connect(browser)
    browser.call("POST", f"{PATH}/sync")
    browser.consent("ai_analysis")
    assert browser.call("GET", "/entries").json()["total"] == 1  # the activity
    response = browser.call("POST", "/analyses", json={"language": "en"})
    assert response.json()["error"]["code"] == "nothing_to_analyze"


def test_the_export_has_the_import_and_not_the_key(
    browser: Browser, tracker: FakeTracker
) -> None:
    tracker.activities = [RUN]
    connect(browser)
    browser.call("POST", f"{PATH}/sync")
    url = browser.call("POST", "/exports").json()["url"].removeprefix("/api")
    archive = zipfile.ZipFile(io.BytesIO(browser.call("GET", url).content))
    content = "".join(archive.read(name).decode() for name in archive.namelist())
    assert "daily_summary.csv" in archive.namelist()
    assert date(2025, 6, 1).isoformat() in content
    assert "activity.csv" in archive.namelist()
    assert "garmin-id-555" not in content  # neither the id nor the page
    assert "Village Running" in content
    assert TRACKER_KEY not in content


def test_a_user_never_sees_or_uses_the_connection_of_another(
    app: Any, browser: Browser
) -> None:
    connect(browser)
    browser.call("POST", f"{PATH}/sync")
    paul = Browser(app).sign_in("Paul")
    assert paul.call("GET", PATH).json() == DISCONNECTED
    assert paul.call("POST", f"{PATH}/sync").status_code == 404
    assert paul.call("DELETE", PATH).status_code == 204
    assert days(paul)["total"] == 0
    assert browser.call("GET", PATH).json()["connected"] is True


def test_trackers_need_the_storage_consent(app: Any) -> None:
    browser = Browser(app).sign_in(consent=False)
    for method, path in (("GET", PATH), ("POST", f"{PATH}/sync"), ("DELETE", PATH)):
        assert browser.call(method, path).status_code == 403
    assert connect(browser).status_code == 403


def test_unknown_sources_and_extra_fields_are_refused(browser: Browser) -> None:
    assert browser.call("GET", "/trackers/other").status_code == 422
    body = {"api_key": TRACKER_KEY, "twin_id": "x"}
    assert browser.call("PUT", PATH, json=body).status_code == 422


def test_sync_is_rate_limited(browser: Browser) -> None:
    codes = [browser.call("POST", f"{PATH}/sync").status_code for _ in range(31)]
    assert codes[-2:] == [404, 429]


def test_the_key_is_never_logged(
    browser: Browser, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    connect(browser)
    browser.call("POST", f"{PATH}/sync")
    browser.call("DELETE", PATH)
    assert '"tracker_connected"' in caplog.text
    assert '"tracker_disconnected"' in caplog.text
    assert TRACKER_KEY not in caplog.text
