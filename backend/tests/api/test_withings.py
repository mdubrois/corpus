"""Withings over HTTP: who gives access, what is imported, which source wins."""

# system imports
import io
import logging
import zipfile
from datetime import date, timedelta
from typing import Any

# third-party imports
import pytest

# local imports
from app.domain.errors import Unavailable
from app.domain.records import DailySummary, DailyWeight
from app.domain.tracker import TrackerData
from tests.support import (
    T0,
    TRACKER_KEY,
    Browser,
    FakeClock,
    FakeTracker,
    FakeWithings,
    make_app,
)

PATH = "/trackers/withings"


class Garmin(FakeTracker):
    """Copies a weight, wrong by a kilo, every day."""

    async def read(self, api_key: str, start: date, end: date) -> TrackerData:
        days = [
            DailySummary(
                date=(T0 - timedelta(days=ago)).date(),
                source=self.id,
                weight=DailyWeight(weight_kg=71.5),
            )
            for ago in (1, 2)
        ]
        return TrackerData(days=days)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def withings() -> FakeWithings:
    found = FakeWithings()
    found.reading("group-1", T0 - timedelta(days=1), weight=70.5, fat_ratio=18.2)
    found.reading("group-2", T0 - timedelta(hours=9), systolic_pressure=121)
    found.reading("group-3", T0 - timedelta(hours=1), systolic_pressure=128)
    return found


@pytest.fixture
def app(clock: FakeClock, withings: FakeWithings) -> Any:
    return make_app(clock, Garmin(), withings=withings)


@pytest.fixture
def browser(app: Any) -> Browser:
    return Browser(app).sign_in()


def sync(browser: Browser) -> Any:
    return browser.call("POST", f"{PATH}/sync")


def import_all(browser: Browser, code: str = "marie") -> Any:
    browser.connect_withings(code)
    browser.call("POST", f"{PATH}/confirmation")
    return sync(browser).json()


def readings(browser: Browser) -> Any:
    params = {"kind": "reading"}
    return browser.call("GET", "/entries", params=params).json()


def series(browser: Browser, metric: str) -> Any:
    found = browser.call("GET", "/metrics", params={"days": 30}).json()
    [points] = [item["points"] for item in found if item["metric"] == metric]
    return [(point["value"], point["source"]) for point in points]


def code_of(response: Any) -> str:
    return str(response.json()["error"]["code"])


def test_nothing_is_imported_before_the_person_is_confirmed(browser: Browser) -> None:
    connected = browser.connect_withings().json()
    assert connected["needs_confirmation"] is True
    assert connected["last_weighing"]["weight_kg"] == 70.5
    assert connected["key_ending"] is None  # that would be the refresh token
    assert code_of(sync(browser)) == "tracker_not_confirmed"
    confirmed = browser.call("POST", f"{PATH}/confirmation").json()
    assert (confirmed["needs_confirmation"], confirmed["last_weighing"]) == (
        False,
        None,
    )
    assert sync(browser).json()["last_synced_at"] is not None
    assert readings(browser)["total"] == 3


def test_readings_are_imported_once_then_only_what_changed(
    browser: Browser, withings: FakeWithings, clock: FakeClock
) -> None:
    withings.skipped = 2
    assert import_all(browser)["skipped"] == 2
    clock.tick(minutes=30)
    assert sync(browser).is_success
    assert readings(browser)["total"] == 3
    assert withings.asked[0][2] is None
    assert withings.asked[1][2] == T0 - timedelta(days=1)


def test_each_sync_uses_the_last_refresh_token_even_after_a_failure(
    browser: Browser, withings: FakeWithings
) -> None:
    import_all(browser)
    withings.error = Unavailable("withings_unavailable")
    assert sync(browser).status_code == 503
    withings.error = None
    assert sync(browser).is_success
    assert withings.renewed == ["refresh-0", "refresh-1", "refresh-2"]


def test_withings_wins_and_garmin_fills_the_gaps(browser: Browser) -> None:
    browser.add(kind="measurement", metric="weight", value=69)
    browser.call("PUT", "/trackers/garmin", json={"api_key": TRACKER_KEY})
    browser.call("POST", "/trackers/garmin/sync")
    assert series(browser, "weight") == [
        (71.5, "garmin"),
        (71.5, "garmin"),
        (69, None),
    ]
    import_all(browser)
    assert series(browser, "weight") == [
        (71.5, "garmin"),
        (70.5, "withings"),
        (69, None),
    ]
    assert [v for v, _ in series(browser, "systolic_pressure")] == [121, 128]


def test_two_sources_that_sync_at_once_both_keep_their_import(
    browser: Browser, withings: FakeWithings, monkeypatch: pytest.MonkeyPatch
) -> None:
    browser.connect_withings()
    browser.call("POST", f"{PATH}/confirmation")
    browser.call("PUT", "/trackers/garmin", json={"api_key": TRACKER_KEY})
    read = withings.read

    async def slow(*args: Any) -> TrackerData:
        service = browser.http.app.state.container.trackers  # type: ignore[attr-defined]
        [twin_id] = service._health._store.keys
        await service.sync(twin_id, "garmin", "Marie")
        return await read(*args)

    monkeypatch.setattr(withings, "read", slow)
    assert sync(browser).json()["last_synced_at"] is not None
    garmin = browser.call("GET", "/trackers/garmin").json()
    assert garmin["last_synced_at"] is not None
    days = browser.call("GET", "/entries", params={"kind": "daily_summary"}).json()
    assert (days["total"], readings(browser)["total"]) == (2, 3)


def test_the_data_of_two_people_never_mix(browser: Browser) -> None:
    import_all(browser)
    assert code_of(browser.connect_withings("paul")) == "tracker_other_person"
    browser.call("DELETE", PATH)
    assert readings(browser)["total"] == 3
    assert code_of(browser.connect_withings("paul")) == "tracker_other_person"
    # The same person again needs no second confirmation.
    assert browser.connect_withings("marie").json()["needs_confirmation"] is False
    assert browser.call("DELETE", f"{PATH}/data").status_code == 204
    assert readings(browser)["total"] == 0
    assert browser.call("GET", PATH).json()["connected"] is False
    assert browser.connect_withings("paul").json()["needs_confirmation"] is True


def test_deleting_withings_data_leaves_the_rest(browser: Browser) -> None:
    browser.add(kind="note")
    browser.call("PUT", "/trackers/garmin", json={"api_key": TRACKER_KEY})
    browser.call("POST", "/trackers/garmin/sync")
    import_all(browser)
    browser.call("DELETE", f"{PATH}/data")
    assert browser.call("GET", "/trackers/garmin").json()["connected"] is True
    days = browser.call("GET", "/entries", params={"kind": "daily_summary"}).json()
    assert days["total"] == 2
    assert browser.call("GET", "/entries").json()["total"] == 1


@pytest.mark.parametrize("path", [PATH, f"{PATH}/data", "/account"])
def test_the_access_is_given_back(
    browser: Browser, withings: FakeWithings, path: str
) -> None:
    browser.connect_withings()
    assert browser.call("DELETE", path).status_code == 204
    assert withings.revoked == ["user-marie"]


def test_the_connection_ends_where_it_started(app: Any, browser: Browser) -> None:
    path = f"{PATH}/authorization"
    body = {"code": "marie", "state": "forged"}
    assert code_of(browser.call("PUT", path, json=body)) == "withings_connection_failed"
    browser.call("POST", path)
    assert code_of(browser.call("PUT", path, json=body)) == "withings_connection_failed"
    assert code_of(browser.connect_withings("forged")) == "withings_connection_failed"
    assert browser.call("GET", PATH).json()["connected"] is False


def test_without_a_withings_app_it_cannot_start() -> None:
    browser = Browser(make_app()).sign_in()
    refused = browser.call("POST", f"{PATH}/authorization")
    assert (refused.status_code, code_of(refused)) == (403, "withings_disabled")
    assert browser.call("GET", PATH).json()["connected"] is False


def test_readings_are_read_only_and_do_not_bury_the_timeline(browser: Browser) -> None:
    import_all(browser)
    assert browser.call("GET", "/entries").json()["total"] == 0
    [first, *_] = readings(browser)["items"]
    assert first["values"] == {"systolic_pressure": 128}
    assert "source_ref" not in first and "person_ref" not in first
    refused = browser.call("DELETE", f"/entries/{first['id']}")
    assert code_of(refused) == "imported_entry"


def test_the_export_has_the_readings_and_no_secret(browser: Browser) -> None:
    import_all(browser)
    url = browser.call("POST", "/exports").json()["url"].removeprefix("/api")
    archive = zipfile.ZipFile(io.BytesIO(browser.call("GET", url).content))
    content = "".join(archive.read(name).decode() for name in archive.namelist())
    assert "reading.csv" in archive.namelist()
    assert "fat_ratio" in content
    for hidden in ("refresh-", "user-marie", "group-1", "person_ref"):
        assert hidden not in content


def test_nothing_secret_is_logged(
    browser: Browser, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    import_all(browser)
    browser.call("DELETE", f"{PATH}/data")
    assert '"tracker_data_deleted"' in caplog.text
    for hidden in ("refresh-", "user-marie"):
        assert hidden not in caplog.text


def test_needs_the_storage_consent_and_a_key_is_no_way_in(app: Any) -> None:
    browser = Browser(app).sign_in(consent=False)
    for method, path in (
        ("GET", PATH),
        ("POST", f"{PATH}/authorization"),
        ("POST", f"{PATH}/confirmation"),
        ("DELETE", f"{PATH}/data"),
    ):
        assert browser.call(method, path).status_code == 403
    browser.consent("health_storage")
    key = browser.call("PUT", PATH, json={"api_key": TRACKER_KEY})
    assert key.status_code == 422
    assert browser.call("DELETE", "/trackers/garmin/data").status_code == 422
