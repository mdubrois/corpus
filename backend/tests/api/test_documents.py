"""Documents: sent in parts, linked, read, exported and erased."""

# system imports
import asyncio
import io
import json
import zipfile
from typing import Any

# third-party imports
import pytest
from httpx import Response

from app.adapters.outbound.files.local import InMemoryFileStorage

# local imports
from app.domain.errors import NotFound, Unavailable
from app.domain.records import MAX_DOCUMENT_BYTES, MAX_STORAGE_PER_TWIN, PART_BYTES
from tests.support import (
    Browser,
    FakeClock,
    FakeEmbedder,
    FakeExpander,
    FakeReader,
    FakeWriter,
    make_app,
    png,
)

IMAGE = png()


@pytest.fixture
def files() -> InMemoryFileStorage:
    return InMemoryFileStorage()


@pytest.fixture
def browser(files: InMemoryFileStorage) -> Browser:
    return Browser(make_app(files=files)).sign_in()


def start(browser: Browser, *contents: bytes, **changes: Any) -> Response:
    sizes = [len(content) for content in contents or (IMAGE,)]
    body = {"name": "IRM", "mime_type": "image/png", "sizes": sizes, **changes}
    return browser.call("POST", "/documents", json=body)


def send(browser: Browser, document_id: str, number: int, part: bytes) -> Response:
    path = f"/documents/{document_id}/parts/{number}"
    return browser.call("PUT", path, content=part)


def upload(browser: Browser, *contents: bytes, **changes: Any) -> dict[str, Any]:
    contents = contents or (IMAGE,)
    document_id = start(browser, *contents, **changes).json()["id"]
    content = b"".join(contents)
    for number, at in enumerate(range(0, len(content), PART_BYTES)):
        part = content[at : at + PART_BYTES]
        assert send(browser, document_id, number, part).status_code == 204
    done = browser.call("POST", f"/documents/{document_id}/completion")
    assert done.status_code == 200
    return done.json()


def documents(browser: Browser) -> list[dict[str, Any]]:
    page = browser.call("GET", "/entries", params={"kind": "document"})
    return page.json()["items"]


def code(response: Response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def test_an_image_sequence_larger_than_a_part_comes_back_whole(
    browser: Browser, files: InMemoryFileStorage
) -> None:
    contents = (png(size=PART_BYTES), IMAGE, png(size=100))
    document = upload(browser, *contents)
    assert document["sizes"] == [len(content) for content in contents]
    assert documents(browser) == [document]
    assert "file_id" not in document
    parts = [
        browser.call("GET", f"/documents/{document['id']}/parts/{number}")
        for number in range(2)
    ]
    assert b"".join(part.content for part in parts) == b"".join(contents)
    assert parts[0].headers["Content-Type"] == "application/octet-stream"
    assert parts[0].headers["Content-Disposition"] == "attachment"
    assert parts[0].headers["Cache-Control"] == "no-store"
    missing = browser.call("GET", f"/documents/{document['id']}/parts/2")
    assert missing.status_code == 404
    assert all(b"IHDR" not in blob for blob in files.blobs.values())


def test_a_document_is_hidden_until_its_content_is_complete(browser: Browser) -> None:
    document_id = start(browser).json()["id"]
    finish = f"/documents/{document_id}/completion"
    assert code(browser.call("POST", finish)) == (409, "document_incomplete")
    assert documents(browser) == []
    assert send(browser, document_id, 0, IMAGE).status_code == 204
    assert browser.call("POST", finish).status_code == 200
    assert len(documents(browser)) == 1
    assert code(send(browser, document_id, 0, IMAGE)) == (409, "document_complete")


@pytest.mark.parametrize("name", [b"/JavaScript", b"/J#61vaScript"])
@pytest.mark.parametrize("before", [1, 4])  # 4 cuts the code of the escaped one
def test_a_forbidden_name_cut_between_two_parts_is_refused(
    browser: Browser, name: bytes, before: int
) -> None:
    head = b"%PDF-1.7\n".ljust(PART_BYTES - before, b" ")
    content = head + name + b" (x)"
    document_id = start(browser, content, mime_type="application/pdf").json()["id"]
    for number, part in enumerate((content[:PART_BYTES], content[PART_BYTES:])):
        assert send(browser, document_id, number, part).status_code == 204
    done = browser.call("POST", f"/documents/{document_id}/completion")
    assert code(done) == (422, "document_not_anonymized")
    assert documents(browser) == []


def test_a_clean_pdf_larger_than_a_part_is_accepted(browser: Browser) -> None:
    content = b"%PDF-1.7\n".ljust(PART_BYTES + 100, b" ")
    assert upload(browser, content, mime_type="application/pdf")["sizes"]


def test_abandoned_uploads_are_deleted(files: InMemoryFileStorage) -> None:
    clock = FakeClock()
    app = make_app(clock, files=files)
    browser = Browser(app).sign_in()
    document_id = start(browser).json()["id"]
    send(browser, document_id, 0, IMAGE)
    clock.tick(days=2)
    again = Browser(app).sign_in()
    upload(again)
    assert send(again, document_id, 0, IMAGE).status_code == 404
    assert len(files.blobs) == 1


def test_several_documents_are_linked_to_an_appointment_and_a_condition(
    browser: Browser,
) -> None:
    visit = browser.add(kind="appointment", category="mri").json()["id"]
    knee = browser.add(kind="condition").json()["id"]
    first = upload(browser, appointment_ids=[visit, visit], condition_ids=[knee])
    second = upload(browser, name="Compte rendu", appointment_ids=[visit])
    assert (first["appointment_ids"], first["condition_ids"]) == ([visit], [knee])
    # They are listed on their own, not among the entries.
    assert browser.call("GET", "/entries").json()["total"] == 2
    found = {"kind": "document", "condition_id": knee}
    page = browser.call("POST", "/entries/search", json=found).json()
    assert [item["id"] for item in page["items"]] == [first["id"]]

    body = {"name": "Radio", "description": "Face", "condition_ids": [knee]}
    changed = browser.call("PUT", f"/documents/{second['id']}", json=body).json()
    assert (changed["name"], changed["condition_ids"]) == ("Radio", [knee])
    assert changed["appointment_ids"] == []

    # A document outlives what it was linked to.
    assert browser.call("DELETE", f"/entries/{visit}").status_code == 204
    left = {item["id"]: item for item in documents(browser)}
    assert left[first["id"]]["appointment_ids"] == []
    assert left[first["id"]]["condition_ids"] == [knee]


def test_links_must_point_to_the_right_kind(browser: Browser) -> None:
    visit = browser.add(kind="appointment").json()["id"]
    wrong = {"condition_ids": [visit]}
    assert code(start(browser, **wrong)) == (404, "linked_item_not_found")
    document = upload(browser)
    body = {"name": "x", **wrong}
    refused = browser.call("PUT", f"/documents/{document['id']}", json=body)
    assert code(refused) == (404, "linked_item_not_found")


@pytest.mark.parametrize(
    "changes",
    [
        {"name": " "},
        {"mime_type": "image/svg+xml"},
        {"mime_type": "text/html"},
        {"mime_type": "application/pdf", "sizes": [10, 10]},
        {"sizes": []},
        {"sizes": [0]},
        {"sizes": [1] * 501},
        {"sizes": [MAX_DOCUMENT_BYTES, 1]},
        {"file_id": "chosen"},
        {"ready": True},
    ],
)
def test_invalid_documents_are_refused(
    browser: Browser, changes: dict[str, Any]
) -> None:
    assert start(browser, **changes).status_code == 422


def test_invalid_parts_are_refused(
    browser: Browser, files: InMemoryFileStorage
) -> None:
    exif = png((b"eXIf", b"GPS"))
    dirty = start(browser, exif).json()["id"]
    assert code(send(browser, dirty, 0, exif)) == (422, "document_not_anonymized")
    page = b"<html>".ljust(len(IMAGE))
    document_id = start(browser).json()["id"]
    assert code(send(browser, document_id, 0, page)) == (422, "unsupported_file")
    assert send(browser, document_id, 0, IMAGE[:-1]).status_code == 422
    assert send(browser, document_id, 1, IMAGE).status_code == 404
    large = send(browser, document_id, 0, b"x" * (PART_BYTES + 1))
    assert code(large) == (413, "body_too_large")
    # The larger limit is for parts only.
    other = browser.call("POST", "/documents", content=b"x" * 100_000)
    assert other.status_code == 413
    assert files.blobs == {}


def test_the_space_of_a_twin_is_limited(
    browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "app.application.documents.MAX_STORAGE_PER_TWIN", len(IMAGE) * 2 - 1
    )
    upload(browser)
    assert code(start(browser)) == (409, "storage_full")


def test_the_storage_tells_what_each_kind_of_data_takes() -> None:
    app = make_app()
    browser = Browser(app).sign_in()
    empty = browser.call("GET", "/storage").json()
    assert empty.pop("documents_limit") == MAX_STORAGE_PER_TWIN
    assert set(empty.values()) == {0}
    document_id = upload(browser, IMAGE, IMAGE)["id"]
    start(browser)  # not finished: it counts too, like for the limit
    used = browser.call("GET", "/storage").json()
    assert used["documents"] == len(IMAGE) * 3
    assert used["records"] > 0
    parts = ("documents", "records", "search_index", "investigations")
    assert used["total"] == sum(used[part] for part in parts)
    assert browser.call("DELETE", f"/documents/{document_id}").status_code == 204
    assert browser.call("GET", "/storage").json()["documents"] == len(IMAGE)
    other = Browser(app).sign_in("Paul")
    assert other.call("GET", "/storage").json()["total"] == 0


def test_a_user_cannot_reach_the_documents_of_another(
    files: InMemoryFileStorage,
) -> None:
    app = make_app(files=files)
    marie, paul = Browser(app).sign_in("Marie"), Browser(app).sign_in("Paul")
    path = f"/documents/{upload(marie)['id']}"
    pending = f"/documents/{start(marie).json()['id']}"
    for refused in (
        paul.call("GET", f"{path}/parts/0"),
        paul.call("PUT", path, json={"name": "x"}),
        paul.call("DELETE", path),
        paul.call("PUT", f"{pending}/parts/0", content=IMAGE),
        paul.call("POST", f"{pending}/completion"),
    ):
        assert code(refused) == (404, "not_found")
    assert documents(paul) == []
    assert len(documents(marie)) == 1


def test_deleting_a_document_deletes_its_content(
    browser: Browser, files: InMemoryFileStorage
) -> None:
    path = f"/documents/{upload(browser)['id']}"
    # Not as an entry: its content would stay.
    entry = path.replace("documents", "entries")
    assert browser.call("DELETE", entry).status_code == 404
    assert browser.call("DELETE", path).status_code == 204
    assert (documents(browser), files.blobs) == ([], {})


def test_deleting_a_document_removes_the_links_to_it(browser: Browser) -> None:
    document_id = upload(browser)["id"]
    note = browser.add(
        kind="note",
        name="x",
        date_time="2026-01-10T12:00:00Z",
        document_ids=[document_id],
    )
    assert note.status_code == 201, note.text
    assert browser.call("DELETE", f"/documents/{document_id}").status_code == 204
    [kept] = browser.call("GET", "/entries?kind=note").json()["items"]
    assert kept["document_ids"] == []


def test_the_export_has_the_files(browser: Browser) -> None:
    document_id = upload(browser)["id"]
    url = browser.call("POST", "/exports").json()["url"].removeprefix("/api")
    response = browser.call("GET", url)
    assert response.headers["Cache-Control"] == "no-store"
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.read(f"documents/{document_id}.png") == IMAGE


def test_erasing_the_account_erases_the_files(
    browser: Browser, files: InMemoryFileStorage
) -> None:
    upload(browser)
    start(browser)
    assert browser.call("DELETE", "/account").status_code == 204
    assert files.blobs == {}


def test_an_erasure_that_fails_can_be_tried_again(
    browser: Browser, files: InMemoryFileStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def down(_: object) -> None:
        raise Unavailable("documents_unavailable")

    upload(browser)
    with monkeypatch.context() as patch:
        patch.setattr(files, "delete", down)
        assert browser.call("DELETE", "/account").status_code == 503
        assert len(documents(browser)) == 1
    assert browser.call("DELETE", "/account").status_code == 204
    assert files.blobs == {}


def test_documents_are_off_without_a_storage_once_deployed() -> None:
    app = make_app(
        vercel=True,
        auth_dev_login=False,
        app_url="https://corpus.example",
        database_url="postgresql://u:p@localhost/x?sslmode=require",
        google_client_id="id",
        google_client_secret="secret",
    )
    assert not app.state.container.documents.enabled


def reading(reader: FakeReader, name: str = "Marie") -> Browser:
    app = make_app(files=InMemoryFileStorage(), reader=reader)
    return Browser(app).sign_in(name)


def read(browser: Browser, document_id: str) -> Response:
    return browser.call("POST", f"/documents/{document_id}/text")


def found(browser: Browser, words: str) -> list[str]:
    body = {"kind": "document", "name": words}
    page = browser.call("POST", "/entries/search", json=body).json()
    return [item["id"] for item in page["items"]]


def test_a_document_is_found_by_what_is_written_in_it() -> None:
    reader = FakeReader()
    browser = reading(reader)
    browser.consent("ai_analysis")
    contents = (IMAGE, png(size=100))
    document = upload(browser, *contents)
    assert (document["text_read"], found(browser, "menisque")) == (False, [])

    answer = read(browser, document["id"]).json()
    assert (answer["text_read"], answer["text_partial"]) == (True, False)
    assert "text" not in answer
    assert reader.asked == [("image/png", list(contents))]
    assert found(browser, "menisque fissure") == [document["id"]]
    assert found(browser, "IRM interne") == [document["id"]]
    assert found(browser, "epaule") == []
    # A document is read once.
    assert read(browser, document["id"]).status_code == 200
    assert len(reader.asked) == 1


def test_reading_needs_the_ai_consent() -> None:
    reader = FakeReader()
    browser = reading(reader)
    document_id = upload(browser)["id"]
    assert code(read(browser, document_id)) == (403, "ai_consent_required")
    assert reader.asked == []


def test_identity_left_in_a_picture_is_not_kept() -> None:
    reader = FakeReader()
    reader.text = "Patient : MARIE marie@example.com, genou"
    browser = reading(reader)
    browser.consent("ai_analysis")
    document_id = upload(browser)["id"]
    read(browser, document_id)
    assert found(browser, "genou") == [document_id]
    assert found(browser, "marie") == []


def test_the_export_has_the_text() -> None:
    browser = reading(FakeReader())
    browser.consent("ai_analysis")
    read(browser, upload(browser)["id"])
    url = browser.call("POST", "/exports").json()["url"].removeprefix("/api")
    with zipfile.ZipFile(io.BytesIO(browser.call("GET", url).content)) as archive:
        assert "Ménisque interne" in archive.read("corpus.json").decode()


def test_nothing_is_read_without_a_key(browser: Browser) -> None:
    browser.consent("ai_analysis")
    document_id = upload(browser)["id"]
    assert code(read(browser, document_id)) == (403, "ai_key_missing")


def indexed(reader: FakeReader, embedder: FakeEmbedder) -> Browser:
    app = make_app(files=InMemoryFileStorage(), reader=reader, embedder=embedder)
    return Browser(app).sign_in("Marie")


def add_read(browser: Browser, reader: FakeReader, text: str) -> str:
    reader.text = text
    document_id = upload(browser)["id"]
    assert read(browser, document_id).json()["text_read"] is True
    return document_id


def lines(response: Any) -> list[dict[str, Any]]:
    return [json.loads(line) for line in response.text.splitlines()]


def search(
    browser: Browser, query: str, *, ai: bool = True
) -> list[tuple[str, str | None]]:
    body = {"query": query, "ai": ai}
    response = browser.call("POST", "/documents/search", json=body)
    assert response.status_code == 200
    return [(i["document_id"], i["passage"]) for i in response.json()["items"]]


def test_a_document_is_found_by_meaning() -> None:
    reader, embedder = FakeReader(), FakeEmbedder()
    browser = indexed(reader, embedder)
    browser.consent("ai_analysis")
    knee = add_read(browser, reader, "Fissure du ménisque")
    blood = add_read(browser, reader, "Bilan : cholestérol total")
    # None of these words is in a document.
    assert search(browser, "knee pain") == [(knee, "Fissure du ménisque")]
    assert search(browser, "blood") == [(blood, "Bilan : cholestérol total")]
    assert search(browser, "vaccination") == []
    # Words that are written are found too, with where they are.
    assert search(browser, "bilan") == [(blood, "Bilan : cholestérol total")]


def test_a_simple_search_sends_nothing_and_the_ai_one_needs_consent() -> None:
    reader, embedder = FakeReader(), FakeEmbedder()
    browser = indexed(reader, embedder)
    browser.consent("ai_analysis")
    knee = add_read(browser, reader, "Fissure du ménisque")
    sent = len(embedder.asked)
    assert search(browser, "knee", ai=False) == []
    assert search(browser, "menisque", ai=False) == [(knee, "Fissure du ménisque")]
    browser.consent("ai_analysis", granted=False)
    body = {"query": "knee", "ai": True}
    response = browser.call("POST", "/documents/search", json=body)
    assert code(response) == (403, "ai_consent_required")
    assert len(embedder.asked) == sent


def test_identity_is_not_sent_with_a_search() -> None:
    embedder = FakeEmbedder()
    reader = FakeReader()
    browser = indexed(reader, embedder)
    browser.consent("ai_analysis")
    add_read(browser, reader, "Fissure")
    search(browser, "genou de Marie")
    assert embedder.asked[-1] == ["genou de […]"]


def test_words_are_still_found_when_the_ai_is_down() -> None:
    reader, embedder = FakeReader(), FakeEmbedder()
    browser = indexed(reader, embedder)
    browser.consent("ai_analysis")
    embedder.error = Unavailable("agent_unavailable")
    document_id = upload(browser)["id"]
    assert code(read(browser, document_id)) == (503, "agent_unavailable")
    # The text was kept: the next attempt indexes it without reading it again.
    assert search(browser, "menisque") == [(document_id, "Ménisque interne fissuré")]
    embedder.error = None
    assert read(browser, document_id).json()["text_read"] is True
    assert len(reader.asked) == 1
    assert search(browser, "knee")[0][0] == document_id


def test_the_images_of_a_scan_are_not_sent_to_be_read() -> None:
    reader = FakeReader()
    browser = indexed(reader, FakeEmbedder())
    browser.consent("ai_analysis")
    document = upload(browser, has_text=False)
    assert document["text_read"] is True  # nothing is left to read
    assert read(browser, document["id"]).status_code == 200
    assert reader.asked == []


def test_a_document_read_before_the_search_by_meaning_can_be_indexed() -> None:
    reader, embedder = FakeReader(), FakeEmbedder()
    browser = indexed(reader, embedder)
    browser.consent("ai_analysis")
    document_id = add_read(browser, reader, "Fissure du ménisque")
    embedder.model = "another-model"
    page = browser.call("POST", "/entries/search", json={"kind": "document"}).json()
    assert page["items"][0]["text_read"] is False
    assert search(browser, "knee") == []  # vectors of two models are not compared
    assert read(browser, document_id).json()["text_read"] is True
    assert search(browser, "knee")[0][0] == document_id


def test_the_chunks_are_encrypted_and_deleted_with_the_document() -> None:
    reader = FakeReader()
    app = make_app(files=InMemoryFileStorage(), reader=reader, embedder=FakeEmbedder())
    browser = Browser(app).sign_in("Marie")
    browser.consent("ai_analysis")
    document_id = add_read(browser, reader, "Fissure du ménisque")
    store = app.state.container.documents._index._store
    [twin] = store.chunks
    [(_, owner, blob)] = asyncio.run(store.chunk_rows(twin))
    assert owner == document_id
    assert b"[0, " not in blob
    browser.call("DELETE", f"/documents/{document_id}")
    assert all(not blobs for blobs in store.chunks.values())
    assert search(browser, "knee") == []


def test_a_document_is_found_by_a_related_word() -> None:
    reader, expander = FakeReader(), FakeExpander()
    app = make_app(
        files=InMemoryFileStorage(),
        reader=reader,
        embedder=FakeEmbedder(),
        expander=expander,
    )
    browser = Browser(app).sign_in("Marie")
    browser.consent("ai_analysis")
    ticket = add_read(browser, reader, "Billet. " * 60 + "Les chiens sont admis.")
    [(document_id, passage)] = search(browser, "Animal")
    assert document_id == ticket
    assert passage and "chiens" in passage and passage.startswith("… ")
    assert expander.asked == ["Animal"]
    assert search(browser, "Animal", ai=False) == []
    assert len(expander.asked) == 1


def test_an_answer_is_written_from_what_a_search_found() -> None:
    reader, writer = FakeReader(), FakeWriter()
    app = make_app(
        files=InMemoryFileStorage(),
        reader=reader,
        embedder=FakeEmbedder(),
        writer=writer,
    )
    browser = Browser(app).sign_in("Marie")
    browser.consent("ai_analysis")
    add_read(browser, reader, "Genou : fissure du ménisque")
    second = add_read(browser, reader, "Genou opéré")

    body = {"query": "genou de Marie", "ai": True, "document_ids": [second]}
    items = browser.call("POST", "/documents/search", json=body).json()["items"]
    assert [item["document_id"] for item in items] == [second]
    assert writer.asked == []  # the documents do not wait for the answer

    sources = [{k: item[k] for k in ("document_id", "positions")} for item in items]
    body = {"query": "genou de Marie", "sources": sources}
    response = browser.call("POST", "/documents/answer", json=body)
    assert response.headers["content-type"] == "application/x-ndjson"
    assert response.headers["cache-control"] == "no-store"
    assert lines(response) == [
        {"type": "start", "documents": 1},
        {"type": "text", "text": "Ans"},
        {"type": "text", "text": "wer"},
        {"type": "done", "source_ids": [second], "urgent": False},
    ]
    [(question, excerpts, _)] = writer.asked
    assert question == "genou de […]"
    assert [excerpt.text for excerpt in excerpts] == ["Genou opéré"]

    writer.error = Unavailable("agent_busy")
    response = browser.call("POST", "/documents/answer", json=body)
    # Already sending: the failure is a line.
    assert lines(response)[-1] == {"type": "error", "code": "agent_busy"}
    browser.consent("ai_analysis", granted=False)
    response = browser.call("POST", "/documents/answer", json=body)
    assert code(response) == (403, "ai_consent_required")


def test_an_answer_is_not_written_from_the_documents_of_someone_else() -> None:
    reader, writer = FakeReader(), FakeWriter()
    app = make_app(files=InMemoryFileStorage(), reader=reader, writer=writer)
    marie = Browser(app).sign_in("Marie")
    marie.consent("ai_analysis")
    document_id = add_read(marie, reader, "Genou opéré")
    other = Browser(app).sign_in("Paul")
    other.consent("ai_analysis")
    body = {
        "query": "genou",
        "sources": [{"document_id": document_id, "positions": [0]}],
    }
    response = other.call("POST", "/documents/answer", json=body)
    assert lines(response) == [{"type": "start", "documents": 0}]
    assert writer.asked == []


async def test_the_agent_gets_only_the_images_it_asks_for() -> None:
    app = make_app()
    browser = Browser(app).sign_in()
    service = app.state.container.documents
    contents = (png(size=PART_BYTES), png(size=100), png(size=200))
    scan = upload(browser, *contents)
    [twin_id] = service._health._store.keys
    kind, found = await service.pictures(twin_id, scan["id"], [3, 1, 4])
    assert (kind, found) == ("image/png", {3: contents[2], 1: contents[0]})
    with pytest.raises(NotFound):
        await service.pictures("another-twin", scan["id"], [1])
    unfinished = start(browser).json()["id"]
    with pytest.raises(NotFound):
        await service.pictures(twin_id, unfinished, [1])
