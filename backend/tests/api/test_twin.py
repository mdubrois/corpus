"""Entries, metrics, medications, analyses, export and erasure."""

# system imports
import io
import json
import zipfile
from datetime import timedelta
from typing import Any

# third-party imports
import pytest

# local imports
from tests.support import SYMPTOM, T0, Browser, FakeClock, make_app


@pytest.fixture
def browser() -> Browser:
    return Browser(make_app()).sign_in()


def test_add_list_update_and_delete(browser: Browser) -> None:
    created = browser.add(**SYMPTOM)
    assert created.status_code == 201
    entry = created.json()
    path = f"/entries/{entry['id']}"
    body = {**SYMPTOM, "severity": 7, "date_time": entry["date_time"]}
    assert browser.call("PUT", path, json=body).json()["severity"] == 7
    assert browser.call("GET", "/entries").json()["items"][0]["severity"] == 7
    assert browser.call("DELETE", path).status_code == 204
    assert browser.call("GET", "/entries").json()["total"] == 0


PIN = {"position": [0.09, 0.5, 0.06], "normal": [0.0, 0.0, 1.0]}


@pytest.mark.parametrize("kind", ["symptom", "condition", "note"])
def test_an_entry_keeps_its_3d_pin(browser: Browser, kind: str) -> None:
    body = SYMPTOM if kind == "symptom" else {"kind": kind, "zone": "left_knee"}
    entry = browser.add(**body, pin=PIN).json()
    assert (entry["zone"], entry["pin"]) == ("left_knee", PIN)
    saved = browser.call("GET", "/entries").json()["items"][0]
    assert (saved["zone"], saved["pin"]) == ("left_knee", PIN)
    assert browser.add(**body).json()["pin"] is None


@pytest.mark.parametrize("kind", ["condition", "note"])
def test_the_zone_of_a_condition_or_a_note_is_optional(
    browser: Browser, kind: str
) -> None:
    entry = browser.add(kind=kind).json()
    assert (entry["zone"], entry["pin"]) == (None, None)


def _search(browser: Browser, **body: Any) -> list[str]:
    response = browser.call("POST", "/entries/search", json=body)
    assert response.status_code == 200
    assert response.json()["total"] == len(response.json()["items"])
    return [item["name"] for item in response.json()["items"]]


def test_entries_are_searched_by_name(browser: Browser) -> None:
    browser.add(kind="note", name="Séance de Kiné")
    browser.add(kind="appointment", name="Kiné Martin")
    browser.add(kind="note", name="Conseils", description="kiné")
    assert set(_search(browser, name=" KINE ")) == {"Séance de Kiné", "Kiné Martin"}
    assert _search(browser, name="martin kin") == ["Kiné Martin"]
    assert _search(browser, name="kine", kind="note") == ["Séance de Kiné"]
    assert len(_search(browser)) == 3
    too_long = browser.call("POST", "/entries/search", json={"name": "x" * 201})
    assert too_long.status_code == 422


def test_entries_are_searched_by_dates_of_the_user(browser: Browser) -> None:
    # West of Greenwich, 03:00 UTC on the 11th is still the 10th. A condition has a
    # day only: it stays on that day.
    browser.add(kind="note", name="evening", date_time="2026-01-11T03:00:00Z")
    browser.add(kind="note", name="next day", date_time="2026-01-11T05:00:00Z")
    browser.add(kind="condition", name="same day", start_date="2026-01-10")
    browser.add(kind="condition", name="day after", start_date="2026-01-11")
    browser.add(kind="condition", name="day before", start_date="2026-01-09")
    start, end = "2026-01-10T00:00:00-05:00", "2026-01-10T23:59:59.999-05:00"
    assert set(_search(browser, start=start, end=end)) == {"evening", "same day"}
    assert "day before" not in _search(browser, start=start)
    assert "next day" not in _search(browser, end=end)
    naive = browser.call(
        "POST", "/entries/search", json={"start": "2026-01-10T00:00:00"}
    )
    assert naive.status_code == 422


def test_entries_are_searched_by_condition(browser: Browser) -> None:
    knee, flu = (
        browser.add(kind="condition", name=name).json()["id"]
        for name in ("Tendinite", "Grippe")
    )
    browser.add(kind="note", name="both", condition_ids=[flu, knee])
    browser.add(kind="medication", name="knee only", condition_ids=[knee])
    browser.add(kind="appointment", name="flu only", condition_ids=[flu])
    browser.add(kind="note", name="none")
    assert set(_search(browser, condition_id=knee)) == {"both", "knee only"}
    assert _search(browser, condition_id=knee, kind="note") == ["both"]
    assert _search(browser, condition_id=knee, name="only") == ["knee only"]
    invalid = browser.call("POST", "/entries/search", json={"condition_id": "x"})
    assert invalid.status_code == 422


def test_a_search_shows_only_the_twin_of_the_user() -> None:
    app = make_app()
    Browser(app).sign_in("Marie").add(kind="note", name="Secret")
    assert _search(Browser(app).sign_in("Paul"), name="secret") == []


def test_a_search_by_the_condition_of_someone_else_finds_nothing() -> None:
    app = make_app()
    marie = Browser(app).sign_in("Marie")
    condition = marie.add(kind="condition").json()["id"]
    marie.add(kind="note", condition_ids=[condition])
    assert _search(Browser(app).sign_in("Paul"), condition_id=condition) == []


def test_the_kind_of_an_entry_cannot_change(browser: Browser) -> None:
    entry = browser.add(**SYMPTOM).json()
    note = {"kind": "note", "name": "x", "date_time": entry["date_time"]}
    response = browser.call("PUT", f"/entries/{entry['id']}", json=note)
    assert response.json()["error"]["code"] == "kind_cannot_change"


def test_tracking_dates_are_set_by_the_server() -> None:
    clock = FakeClock()
    browser = Browser(make_app(clock)).sign_in()
    entry = browser.add(**SYMPTOM).json()
    clock.tick(minutes=5)
    body = {**SYMPTOM, "date_time": entry["date_time"]}
    changed = browser.call("PUT", f"/entries/{entry['id']}", json=body).json()
    assert entry["created_at"] == entry["updated_at"] == changed["created_at"]
    assert changed["updated_at"] > changed["created_at"]


@pytest.mark.parametrize(
    "entry",
    [
        {"kind": "condition", "end_date": "2026-02-01"},
        {"kind": "food_supplement", "description": "Magnésium"},
        {"kind": "activity", "sport": "running", "distance_m": 9000.0},
        {
            "kind": "appointment",
            "date_time": "2026-03-01T09:00:00Z",
            "category": "dentist",
        },
        {"kind": "appointment", "name": "Genou", "category": "mri"},
        {"kind": "measurement", "name": "Température", "value": 37.5, "unit": "°C"},
    ],
)
def test_each_kind_is_kept_as_written(browser: Browser, entry: dict[str, Any]) -> None:
    created = browser.add(**entry)
    assert created.status_code == 201
    page = browser.call("GET", "/entries", params={"kind": entry["kind"]}).json()
    assert page["items"] == [created.json()]
    assert entry.items() <= created.json().items()


def test_a_known_metric_has_its_own_unit(browser: Browser) -> None:
    entry = browser.add(kind="measurement", metric="steps", value=10, unit="km").json()
    assert entry["unit"] == "steps"


def test_height_is_stored_in_centimetres(browser: Browser) -> None:
    entry = browser.add(kind="measurement", metric="height", value=180.5).json()
    assert (entry["value"], entry["unit"]) == (180.5, "cm")
    for refused in (1.8, 300):
        body = {"kind": "measurement", "metric": "height", "value": refused}
        assert browser.add(**body).status_code == 422


def test_links_are_checked_and_removed_with_their_target(browser: Browser) -> None:
    condition = browser.add(kind="condition", name="Tendinite").json()["id"]
    test = browser.add(kind="appointment").json()["id"]
    note = browser.add(
        kind="note", condition_ids=[condition], appointment_ids=[test, test]
    )
    assert note.json()["appointment_ids"] == [test]

    unknown = "00000000-0000-4000-8000-000000000001"
    for wrong in ({"condition_ids": [test]}, {"appointment_ids": [condition]}):
        assert browser.add(kind="note", **wrong).status_code == 404
    # The right kind in one field does not excuse the wrong one in another.
    assert (
        browser.add(
            kind="note", condition_ids=[condition], activity_ids=[condition]
        ).status_code
        == 404
    )
    refused = browser.add(**SYMPTOM, condition_ids=[unknown])
    assert refused.json()["error"]["code"] == "linked_item_not_found"

    assert browser.call("DELETE", f"/entries/{condition}").status_code == 204
    left = browser.call("GET", "/entries", params={"kind": "note"}).json()["items"][0]
    assert (left["condition_ids"], left["appointment_ids"]) == ([], [test])


@pytest.mark.parametrize(
    "entry",
    [
        SYMPTOM,
        {"kind": "note"},
        {"kind": "medication"},
        {"kind": "medication", "medication_id": "fr-bdpm:60234100"},
        {"kind": "appointment"},
    ],
)
def test_an_entry_can_have_several_conditions(
    browser: Browser, entry: dict[str, Any]
) -> None:
    first, second = (
        browser.add(kind="condition", name=name).json()["id"]
        for name in ("Tendinite", "Arthrose")
    )
    created = browser.add(**entry, condition_ids=[first, second, first])
    assert created.json()["condition_ids"] == [first, second]
    # Deleting one condition keeps the link to the other.
    assert browser.call("DELETE", f"/entries/{first}").status_code == 204
    page = browser.call("GET", "/entries", params={"kind": entry["kind"]}).json()
    assert page["items"][0]["condition_ids"] == [second]


def test_a_link_to_someone_else_is_refused_like_a_missing_one() -> None:
    app = make_app()
    marie, paul = Browser(app).sign_in("Marie"), Browser(app).sign_in("Paul")
    condition = marie.add(kind="condition").json()["id"]
    own = paul.add(**SYMPTOM).json()
    body = {**SYMPTOM, "date_time": own["date_time"], "condition_ids": [condition]}
    for refused in (
        paul.add(**SYMPTOM, condition_ids=[condition]),
        paul.call("PUT", f"/entries/{own['id']}", json=body),
    ):
        assert refused.status_code == 404
        assert refused.json()["error"]["code"] == "linked_item_not_found"


def test_filter_order_and_pages(browser: Browser) -> None:
    for day in range(3):
        at = (T0 - timedelta(days=day)).isoformat()
        browser.add(kind="note", name=f"jour {day}", date_time=at)
    browser.add(**SYMPTOM)
    params = {"kind": "note", "limit": 2, "offset": 1}
    page = browser.call("GET", "/entries", params=params).json()
    assert page["total"] == 3
    assert [item["name"] for item in page["items"]] == ["jour 1", "jour 2"]


@pytest.mark.parametrize(
    "entry",
    [
        {**SYMPTOM, "severity": 11},
        {**SYMPTOM, "zone": "tail"},
        {**SYMPTOM, "pin": {"position": [0, 9, 0], "normal": [0, 0, 1]}},
        {**SYMPTOM, "pin": {"position": [0, 1, 0], "normal": [0, 0, 3]}},
        {**SYMPTOM, "pin": {"position": [0, 1], "normal": [0, 0, 1]}},
        {"kind": "note", "pin": PIN},
        {"kind": "condition", "pin": PIN},
        {"kind": "condition", "zone": "tail"},
        {**SYMPTOM, "twin_id": "someone-else"},
        {**SYMPTOM, "date_time": "2030-01-01T00:00:00Z"},
        {**SYMPTOM, "date_time": "2026-01-01T00:00:00"},
        {**SYMPTOM, "created_by": "someone-else"},
        {**SYMPTOM, "condition_ids": ["not-an-id"]},
        {"kind": "note", "name": "  "},
        {
            "kind": "note",
            "medication_ids": ["00000000-0000-4000-8000-000000000001"] * 51,
        },
        {"kind": "condition", "start_date": "2026-01-10", "end_date": "2026-01-09"},
        {"kind": "condition", "start_date": "2026-01-17"},
        {"kind": "medical_test"},
        {"kind": "activity", "sport": "chess"},
        {"kind": "activity", "sport": "yoga", "end_time": "2026-01-15T10:00:00Z"},
        {"kind": "activity", "sport": "running", "distance_m": -1},
        {"kind": "measurement", "value": 37.5},
        {"kind": "document"},
        {"kind": "measurement", "metric": "sleep_hours", "value": 25},
        {"kind": "medication", "name": ""},
        {"kind": "medication", "medication_id": "../etc"},
        {"kind": "analysis", "description": "forged"},
    ],
)
def test_invalid_entries_are_refused(browser: Browser, entry: dict[str, Any]) -> None:
    assert browser.add(**entry).status_code == 422


def test_metrics_average_and_change(browser: Browser) -> None:
    for days, value in ((40, 90), (6, 70), (3, 66), (0, 64)):
        browser.add(
            kind="measurement",
            metric="resting_heart_rate",
            value=value,
            date_time=(T0 - timedelta(days=days)).isoformat(),
        )
    series = {
        s["metric"]: s
        for s in browser.call("GET", "/metrics", params={"days": 7}).json()
    }
    heart = series["resting_heart_rate"]
    assert [p["value"] for p in heart["points"]] == [70, 66, 64]
    assert heart["average"] == pytest.approx(66.667, abs=0.01)
    assert heart["change"] == -6
    assert series["steps"] == {
        "metric": "steps",
        "points": [],
        "average": None,
        "change": None,
    }


def test_medication_from_the_reference_list_is_snapshotted(browser: Browser) -> None:
    found = browser.call("POST", "/medications/search", json={"query": "doliprane"})
    item = found.json()["items"][0]
    entry = browser.add(
        kind="medication",
        medication_id=item["id"],
        name="Forged",
        posology="1 par jour",
    ).json()
    assert entry["name"] == "DOLIPRANE 1000 mg, comprimé"
    assert entry["ingredients"] == ["PARACÉTAMOL"]
    assert entry["posology"] == "1 par jour"
    unknown = browser.add(kind="medication", medication_id="fr-bdpm:99999999")
    assert unknown.status_code == 404


def test_medication_can_be_typed_by_hand(browser: Browser) -> None:
    entry = browser.add(kind="medication", name="Tisane").json()
    assert (entry["source"], entry["medication_id"]) == ("manual", "manual")


def test_analysis_needs_its_own_consent_and_some_data(browser: Browser) -> None:
    def analyze() -> Any:
        return browser.call("POST", "/analyses", json={"language": "fr"})

    assert analyze().json()["error"]["code"] == "ai_consent_required"
    browser.consent("ai_analysis")
    assert analyze().json()["error"]["code"] == "nothing_to_analyze"
    browser.add(**SYMPTOM)
    assert analyze().json()["is_sample"] is True
    analyses = browser.call("GET", "/entries", params={"kind": "analysis"}).json()
    assert analyses["total"] == 1


def test_export_is_pseudonymous_and_single_use(browser: Browser) -> None:
    browser.add(**SYMPTOM)
    url = browser.call("POST", "/exports").json()["url"].removeprefix("/api")
    response = browser.call("GET", url)
    assert response.headers["Content-Type"] == "application/zip"
    assert response.headers["Cache-Control"] == "no-store"
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        content = "".join(archive.read(n).decode() for n in archive.namelist())
        document = json.loads(archive.read("corpus.json"))
    assert document["records"][0]["zone"] == "left_knee"
    assert "Marie" not in content
    assert browser.call("GET", url).status_code == 404


def test_export_link_expires_and_needs_a_recent_sign_in() -> None:
    clock = FakeClock()
    browser = Browser(make_app(clock)).sign_in()
    url = browser.call("POST", "/exports").json()["url"].removeprefix("/api")
    clock.tick(minutes=6)
    assert browser.call("GET", url).status_code == 404
    clock.tick(minutes=5)
    for method, path in (("POST", "/exports"), ("DELETE", "/account")):
        response = browser.call(method, path)
        assert response.json()["error"]["code"] == "recent_sign_in_required"


def test_erasure_removes_everything() -> None:
    app = make_app()
    browser = Browser(app).sign_in()
    browser.add(**SYMPTOM)
    assert browser.call("DELETE", "/account").status_code == 204
    assert browser.call("GET", "/session").status_code == 401
    again = Browser(app).sign_in("Marie")
    assert again.call("GET", "/entries").json()["total"] == 0
