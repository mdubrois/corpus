"""Oura over HTTP: how it connects, what is imported, which source is shown."""

# system imports
import io
import zipfile
from datetime import timedelta
from typing import Any

# third-party imports
import pytest

# local imports
from app.domain.records import (
    Activity,
    DailyCardio,
    DailyReadiness,
    DailySteps,
    DailySummary,
    DailyTag,
    Sport,
)
from tests.support import (
    T0,
    TRACKER_KEY,
    Browser,
    FakeOura,
    FakeTracker,
    FakeWithings,
    make_app,
)

PATH = "/trackers/oura"
YESTERDAY = (T0 - timedelta(days=1)).date()


def run(source: str, minutes_late: int = 0, **values: Any) -> Activity:
    start = T0 - timedelta(hours=5) + timedelta(minutes=minutes_late)
    return Activity(
        name="",
        sport=Sport.RUNNING,
        start_time=start,
        end_time=start + timedelta(hours=1),
        source=source,
        source_ref=f"{source}-run-{minutes_late}",
        **values,
    )


@pytest.fixture
def garmin() -> FakeTracker:
    found = FakeTracker()
    found.activities = [run("garmin")]
    return found


@pytest.fixture
def oura() -> FakeOura:
    found = FakeOura()
    found.days = [
        DailySummary(
            date=YESTERDAY,
            source="oura",
            steps=DailySteps(count=9999),
            readiness=DailyReadiness(score=77, temperature_deviation_c=-0.2),
            cardio=DailyCardio(vascular_age=38),
            tags=[DailyTag(name="Kiné", comment="Marie va mieux")],
        )
    ]
    found.activities = [run("oura", 5), run("oura", 120)]
    return found


@pytest.fixture
def withings() -> FakeWithings:
    found = FakeWithings()
    found.reading("group-1", T0 - timedelta(days=1), vascular_age=35)
    return found


@pytest.fixture
def browser(garmin: FakeTracker, oura: FakeOura, withings: FakeWithings) -> Browser:
    return Browser(make_app(None, garmin, oura=oura, withings=withings)).sign_in()


def import_all(browser: Browser, code: str = "marie") -> None:
    assert browser.connect_oauth("oura", code).is_success
    assert browser.call("POST", f"{PATH}/sync").is_success


def import_garmin(browser: Browser) -> None:
    browser.call("PUT", "/trackers/garmin", json={"api_key": TRACKER_KEY})
    assert browser.call("POST", "/trackers/garmin/sync").is_success


def entries(browser: Browser, kind: str) -> Any:
    return browser.call("GET", "/entries", params={"kind": kind}).json()["items"]


def shown(browser: Browser, metric: str) -> Any:
    found = browser.call("GET", "/metrics", params={"days": 7}).json()
    [points] = [item["points"] for item in found if item["metric"] == metric]
    return points[-1]["value"], points[-1]["source"]


def code_of(response: Any) -> str:
    return str(response.json()["error"]["code"])


def test_one_person_per_account_needs_no_confirmation(browser: Browser) -> None:
    connected = browser.connect_oauth("oura").json()
    assert connected["connected"] is True
    assert connected["needs_confirmation"] is False
    assert connected["key_ending"] is None
    assert browser.call("POST", f"{PATH}/sync").json()["last_synced_at"] is not None
    [day] = entries(browser, "daily_summary")
    assert (day["source"], day["readiness"]["score"]) == ("oura", 77)
    assert day["tags"][0]["comment"] == "va mieux"  # without the user's name
    assert "person_ref" not in day


def test_garmin_then_oura_except_for_what_withings_measures(browser: Browser) -> None:
    import_all(browser)
    assert shown(browser, "steps") == (9999, "oura")
    assert shown(browser, "vascular_age") == (38, "oura")
    import_garmin(browser)
    assert shown(browser, "steps") == (8000, "garmin")
    assert shown(browser, "readiness_score") == (77, "oura")  # Garmin has none
    browser.connect_withings()
    browser.call("POST", "/trackers/withings/confirmation")
    assert browser.call("POST", "/trackers/withings/sync").is_success
    assert shown(browser, "vascular_age") == (35, "withings")


def test_the_same_run_is_listed_once(browser: Browser) -> None:
    import_all(browser)
    assert len(entries(browser, "activity")) == 2
    import_garmin(browser)
    sources = [item["source"] for item in entries(browser, "activity")]
    assert sorted(sources) == ["garmin", "oura"]  # the second run of Oura is another


def test_a_copy_that_the_user_wrote_on_stays(browser: Browser) -> None:
    import_all(browser)
    copy = min(entries(browser, "activity"), key=lambda item: item["start_time"])
    linked = browser.add(
        kind="symptom", zone="left_knee", severity=4, activity_ids=[copy["id"]]
    )
    assert linked.is_success
    import_garmin(browser)
    assert copy["id"] in {item["id"] for item in entries(browser, "activity")}


def test_the_data_of_two_people_never_mix(browser: Browser) -> None:
    import_all(browser)
    browser.call("DELETE", PATH)
    assert code_of(browser.connect_oauth("oura", "paul")) == "tracker_other_person"
    assert browser.connect_oauth("oura", "marie").is_success
    assert browser.call("DELETE", f"{PATH}/data").status_code == 204
    assert entries(browser, "daily_summary") == entries(browser, "activity") == []
    assert browser.connect_oauth("oura", "paul").is_success


def test_syncing_again_adds_nothing(browser: Browser, oura: FakeOura) -> None:
    import_all(browser)
    assert browser.call("POST", f"{PATH}/sync").is_success
    assert len(entries(browser, "daily_summary")) == 1
    assert len(entries(browser, "activity")) == 2
    assert oura.renewed == ["refresh-0", "refresh-1"]


@pytest.mark.parametrize("path", [PATH, f"{PATH}/data", "/account"])
def test_the_access_is_given_back(browser: Browser, oura: FakeOura, path: str) -> None:
    import_all(browser)
    assert browser.call("DELETE", path).status_code == 204
    assert oura.revoked == ["user-marie"]


def test_the_export_is_complete_without_the_person(browser: Browser) -> None:
    import_all(browser)
    url = browser.call("POST", "/exports").json()["url"].removeprefix("/api")
    archive = zipfile.ZipFile(io.BytesIO(browser.call("GET", url).content))
    content = "".join(archive.read(name).decode() for name in archive.namelist())
    assert "temperature_deviation_c" in content
    for hidden in ("person_ref", "refresh-", "user-marie", "oura-run"):
        assert hidden not in content


def test_without_an_oura_app_it_cannot_start() -> None:
    browser = Browser(make_app()).sign_in()
    refused = browser.call("POST", f"{PATH}/authorization")
    assert (refused.status_code, code_of(refused)) == (403, "oura_disabled")
