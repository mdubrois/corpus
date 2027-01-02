"""Food supplements over HTTP: search, entries, and the photo of the label."""

# system imports
import io
import zipfile
from typing import Any

# third-party imports
import pytest
from httpx import Response

# local imports
from app.adapters.inbound.dependencies import current_access
from app.adapters.outbound.agent.supplement_label import ClaudeLabelReader
from app.domain.food_supplement import SupplementLabel
from tests.support import (
    Browser,
    FakeFoodSupplements,
    FakeLabelReader,
    make_app,
    picture,
    png,
)

LABEL = "/food-supplements/label"
PRODUCT = "fr-complalim:175300"


@pytest.fixture
def source() -> FakeFoodSupplements:
    return FakeFoodSupplements()


@pytest.fixture
def reader() -> FakeLabelReader:
    return FakeLabelReader()


@pytest.fixture
def marie(source: FakeFoodSupplements, reader: FakeLabelReader) -> Browser:
    return Browser(make_app(food_supplements=source, label_reader=reader)).sign_in()


def send(browser: Browser, image: bytes) -> Response:
    headers = {"Content-Type": "application/octet-stream"}
    answer: Any = browser.call("POST", LABEL, content=image, headers=headers)
    return answer


def allow_ai(browser: Browser) -> None:
    assert browser.consent("ai_analysis").status_code == 204
    assert browser.save_key().is_success


def test_search_then_save_a_snapshot(marie: Browser) -> None:
    found = marie.call("POST", "/food-supplements/search", json={"query": "citrate"})
    assert [item["id"] for item in found.json()["items"]] == [PRODUCT]
    saved = marie.add(
        kind="food_supplement", supplement_id=PRODUCT, name="Autre", posology="1 / jour"
    ).json()
    assert saved["name"] == "Citrate de Magnésium"
    assert saved["brand"] == "Solgar"
    assert saved["ingredients"] == ["Citrate de magnésium (400 mg)"]
    assert saved["posology"] == "1 / jour"
    [source] = marie.call("GET", "/food-supplement-sources").json()
    assert source["licence"] == "Etalab 2.0"


def test_nutrients_are_those_of_the_source_until_the_user_gives_amounts(
    marie: Browser,
) -> None:
    saved = marie.add(kind="food_supplement", supplement_id=PRODUCT).json()
    assert saved["nutrients"] == ["Magnésium"]
    change = {
        "kind": "food_supplement",
        "supplement_id": PRODUCT,
        "start_date": saved["start_date"],
    }
    path = f"/entries/{saved['id']}"
    for nutrients in (["Magnésium (300 mg)"], []):
        body = {**change, "nutrients": nutrients}
        assert marie.call("PUT", path, json=body).json()["nutrients"] == nutrients
        # Left out: what is saved stays.
        assert marie.call("PUT", path, json=change).json()["nutrients"] == nutrients


def test_the_export_has_every_field(marie: Browser) -> None:
    marie.add(kind="food_supplement", supplement_id=PRODUCT, posology="1 / jour")
    url = marie.call("POST", "/exports").json()["url"]
    content = marie.http.get(url).content
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        exported = archive.read("corpus.json").decode()
    for text in (PRODUCT, "Solgar", "Citrate de magnésium (400 mg)", "1 / jour"):
        assert text in exported


def test_a_label_without_a_key_is_refused() -> None:
    """With the real reader, which needs the key of the user."""
    app = make_app()
    twins = app.state.container.twins
    twins._label_reader = ClaudeLabelReader(access=current_access, model="claude")
    browser = Browser(app).sign_in()
    browser.consent("ai_analysis")
    assert send(browser, picture()).json()["error"]["code"] == "ai_key_missing"


def test_an_outage_does_not_block_what_the_user_has(
    marie: Browser, source: FakeFoodSupplements
) -> None:
    saved = marie.add(kind="food_supplement", supplement_id=PRODUCT).json()
    source.down = True
    change = {
        "kind": "food_supplement",
        "supplement_id": PRODUCT,
        "start_date": saved["start_date"],
        "end_date": saved["start_date"],
    }
    updated = marie.call("PUT", f"/entries/{saved['id']}", json=change)
    assert updated.status_code == 200
    assert updated.json()["end_date"] == saved["start_date"]
    assert updated.json()["ingredients"] == saved["ingredients"]
    search = marie.call("POST", "/food-supplements/search", json={"query": "citrate"})
    assert search.status_code == 503
    typed = marie.add(kind="food_supplement", name="Zinc", ingredients=["Zinc (15 mg)"])
    assert typed.status_code == 201
    assert typed.json()["source"] == "manual"


def test_unknown_or_nameless_supplements_are_refused(marie: Browser) -> None:
    unknown = marie.add(kind="food_supplement", supplement_id="fr-complalim:1")
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "food_supplement_not_found"
    assert marie.add(kind="food_supplement", name=None).status_code == 422


def test_a_label_fills_the_form_and_nothing_is_kept(
    marie: Browser, reader: FakeLabelReader
) -> None:
    allow_ai(marie)
    reader.label = SupplementLabel(
        "Zinc", "", "Pour Marie", ["Zinc", "Zinc", " "], ["Zinc (15 mg)"]
    )
    answer = send(marie, picture())
    assert answer.status_code == 200
    assert answer.json() == {
        "name": "Zinc",
        "brand": "",
        "posology": "Pour […]",
        "ingredients": ["Zinc"],
        "nutrients": ["Zinc (15 mg)"],
    }
    assert marie.call("GET", "/entries").json()["total"] == 0
    assert marie.call("GET", "/entries?kind=document").json()["total"] == 0


def test_an_empty_label_says_so(marie: Browser, reader: FakeLabelReader) -> None:
    allow_ai(marie)
    reader.label = SupplementLabel()
    assert send(marie, picture()).json()["error"]["code"] == "label_unreadable"


def test_a_label_needs_the_consent_and_the_key(
    marie: Browser, reader: FakeLabelReader
) -> None:
    assert send(marie, picture()).json()["error"]["code"] == "ai_consent_required"
    marie.consent("ai_analysis")
    assert reader.asked == []
    assert marie.http.post(f"/api{LABEL}", content=b"x").status_code == 403  # no CSRF


@pytest.mark.parametrize(
    ("image", "code"),
    [
        (b"", "unsupported_file"),
        (b"%PDF-1.7", "unsupported_file"),
        (png((b"eXIf", b"gps")), "document_not_anonymized"),
        (png(size=4 * 1024 * 1024), "body_too_large"),
    ],
)
def test_wrong_photos_never_reach_the_ai(
    marie: Browser, reader: FakeLabelReader, image: bytes, code: str
) -> None:
    allow_ai(marie)
    assert send(marie, image).json()["error"]["code"] == code
    assert reader.asked == []


def test_only_this_route_takes_a_photo(marie: Browser) -> None:
    allow_ai(marie)
    assert send(marie, png(size=100_000)).status_code == 200
    large = b"x" * 100_000
    for method, path in (("POST", "/food-supplements/search"), ("PUT", LABEL)):
        assert marie.call(method, path, content=large).status_code == 413
