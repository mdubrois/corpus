"""Rules of records, sessions and the export format."""

# system imports
import csv
import io
import json
import zipfile
from collections.abc import AsyncIterator, Callable
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

# third-party imports
import pytest

# local imports
from app.application.export import build_archive
from app.domain.account import CONSENT_TEXT_VERSION, Consent, ConsentPurpose, Session
from app.domain.errors import InvalidInput
from app.domain.records import (
    BodyPin,
    BodyZone,
    Condition,
    Document,
    DocumentType,
    FoodSupplement,
    HealthRecord,
    Measurement,
    Metric,
    Note,
    RecordData,
    Symptom,
    check_entry,
)
from tests.support import T0

TODAY = T0.date()


def _symptom(**values: Any) -> Symptom:
    defaults = {"name": "x", "date_time": T0, "zone": BodyZone.HEAD, "severity": 3}
    return Symptom(**{**defaults, **values})


def _note(**values: Any) -> Note:
    return Note(**{"name": "x", "date_time": T0, **values})


def _measure(metric: Metric | None, value: float) -> Measurement:
    return Measurement(name="x", date_time=T0, metric=metric, value=value, unit="u")


def _record(record_id: str, data: RecordData) -> HealthRecord:
    return HealthRecord(id=record_id, data=data, created_by="t", updated_by="t")


@pytest.mark.parametrize(
    "build",
    [
        lambda: _symptom(severity=11),
        lambda: _symptom(severity=-1),
        lambda: BodyPin((0.0, 5.0, 0.0), (0.0, 0.0, 1.0)),
        lambda: BodyPin((0.0, 1.0, 0.0), (0.0, float("nan"), 1.0)),
        lambda: _note(description="x" * 8001),
        lambda: _note(name="x" * 201),
        lambda: _measure(Metric.SLEEP_HOURS, 25),
        lambda: _measure(Metric.RESTING_HEART_RATE, 5),
        lambda: _measure(None, float("nan")),
        lambda: Condition(
            name="x", start_date=TODAY, end_date=TODAY - timedelta(days=1)
        ),
        lambda: check_entry(_note(name="   "), T0),
        lambda: check_entry(_note(date_time=T0 + timedelta(hours=1)), T0),
        lambda: check_entry(_note(date_time=T0.replace(tzinfo=None)), T0),
        lambda: check_entry(
            FoodSupplement(name="x", start_date=TODAY + timedelta(days=2)), T0
        ),
    ],
)
def test_invalid_values_are_refused(build: Callable[[], object]) -> None:
    with pytest.raises(InvalidInput):
        build()


def test_session_ends_when_idle_or_too_old() -> None:
    session = Session(b"", "a", signed_in_at=T0, last_seen_at=T0)
    assert session.is_active(T0 + timedelta(minutes=59))
    assert not session.is_active(T0 + timedelta(minutes=61))
    busy = Session(b"", "a", T0, last_seen_at=T0 + timedelta(hours=12))
    assert not busy.is_active(T0 + timedelta(hours=12, minutes=1))


def test_consent_to_an_older_text_is_not_valid() -> None:
    purpose = ConsentPurpose.AI_ANALYSIS
    assert Consent(purpose, True, CONSENT_TEXT_VERSION, T0).is_valid
    assert not Consent(purpose, True, "2020-01-01", T0).is_valid


async def _archive(*records: HealthRecord, content: bytes = b"") -> zipfile.ZipFile:
    async def read(_: Document) -> AsyncIterator[bytes]:
        for start in range(0, len(content), 4):
            yield content[start : start + 4]

    pieces = [piece async for piece in build_archive("twin", list(records), T0, read)]
    return zipfile.ZipFile(io.BytesIO(b"".join(pieces)))


async def test_archive_has_the_files_of_the_documents() -> None:
    sequence = Document(
        name="IRM",
        mime_type=DocumentType.PNG,
        sizes=[3, 6, 1],
        file_id="storage-name",
        ready=True,
    )
    unfinished = replace(sequence, ready=False)
    pdf = replace(sequence, mime_type=DocumentType.PDF, sizes=[10])
    records = [_record("d1", sequence), _record("d2", pdf), _record("d3", unfinished)]
    with await _archive(*records, content=b"0123456789") as archive:
        assert archive.testzip() is None
        files = {
            name: archive.read(name)
            for name in archive.namelist()
            if name.startswith("documents/")
        }
        document = json.loads(archive.read("corpus.json"))
    assert files == {
        "documents/d1/001.png": b"012",
        "documents/d1/002.png": b"345678",
        "documents/d1/003.png": b"9",
        "documents/d2.pdf": b"0123456789",
    }
    assert [record["files"] for record in document["records"]] == [
        list(files)[:3],
        list(files)[3:],
    ]
    assert "storage-name" not in json.dumps(document)


async def test_archive_has_json_and_csv_and_neutralises_formulas() -> None:
    records = [
        _record("r1", _note(description="=HYPERLINK(1)")),
        _record("r2", _measure(Metric.STEPS, 8000)),
    ]
    with await _archive(*records) as archive:
        assert set(archive.namelist()) == {"corpus.json", "note.csv", "measurement.csv"}
        document = json.loads(archive.read("corpus.json"))
        rows = list(csv.DictReader(io.StringIO(archive.read("note.csv").decode())))
    assert document["pseudonymous_id"] == "twin"
    assert document["records"][0]["description"] == "=HYPERLINK(1)"
    assert document["records"][0]["date_time"] == rows[0]["date_time"] == T0.isoformat()
    assert rows[0]["description"] == "'=HYPERLINK(1)"


def test_frontend_shows_the_consent_text_of_this_version() -> None:
    root = Path(__file__).parents[3]
    version = (root / "frontend/src/features/consent/version.ts").read_text()
    assert f"'{CONSENT_TEXT_VERSION}'" in version
