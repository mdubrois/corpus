"""Encryption at rest, with the in-memory store standing in for the database."""

# system imports
import base64
import json
from typing import Any

# third-party imports
import pytest
from cryptography.exceptions import InvalidTag

# local imports
from app.adapters.outbound.constants import (
    TWIN_KEY_PURPOSE,
)
from app.adapters.outbound.encryption import MasterKeys, encrypt
from app.adapters.outbound.health_repository import (
    EncryptedHealthRepository,
    _records,
)
from app.adapters.outbound.memory.stores import InMemoryRecordStore
from app.domain.records import (
    Appointment,
    AppointmentCategory,
    BodyZone,
    HealthRecord,
    MedicationIntake,
    Note,
    RecordData,
    Symptom,
)
from tests.support import T0

RECORD = HealthRecord(
    id="r1",
    data=Symptom(
        name="Genou",
        date_time=T0,
        zone=BodyZone.LEFT_KNEE,
        severity=4,
        description="Gêne au réveil",
    ),
    created_by="twin",
    updated_by="twin",
)


def encoded(byte: bytes) -> str:
    return base64.b64encode(byte * 32).decode()


@pytest.fixture
async def store() -> InMemoryRecordStore:
    store = InMemoryRecordStore()
    repository = EncryptedHealthRepository(store, MasterKeys({1: b"a" * 32}))
    await repository.create_twin("t1")
    await repository.add("t1", RECORD)
    return store


async def test_round_trip(store: InMemoryRecordStore) -> None:
    repository = EncryptedHealthRepository(store, MasterKeys({1: b"a" * 32}))
    assert await repository.all("t1") == [RECORD]
    assert await repository.get("t1", "r1") == RECORD


async def test_nothing_readable_is_stored(store: InMemoryRecordStore) -> None:
    blob = store.records["t1"]["r1"]
    for secret in (b"symptom", b"knee", "Gêne".encode(), b"2026"):
        assert secret not in blob


async def test_same_record_encrypts_differently(store: InMemoryRecordStore) -> None:
    repository = EncryptedHealthRepository(store, MasterKeys({1: b"a" * 32}))
    before = store.records["t1"]["r1"]
    await repository.replace("t1", RECORD)
    assert store.records["t1"]["r1"] != before


async def test_blob_moved_to_another_row_does_not_open(
    store: InMemoryRecordStore,
) -> None:
    repository = EncryptedHealthRepository(store, MasterKeys({1: b"a" * 32}))
    store.records["t1"]["r2"] = store.records["t1"]["r1"]
    with pytest.raises(InvalidTag):
        await repository.get("t1", "r2")


async def test_wrong_master_key_does_not_open(store: InMemoryRecordStore) -> None:
    repository = EncryptedHealthRepository(store, MasterKeys({1: b"b" * 32}))
    with pytest.raises(InvalidTag):
        await repository.all("t1")


async def test_new_master_key_still_reads_old_data(store: InMemoryRecordStore) -> None:
    keys = MasterKeys({1: b"a" * 32, 2: b"b" * 32})
    assert keys.current_version == 2
    assert await EncryptedHealthRepository(store, keys).all("t1") == [RECORD]


@pytest.mark.parametrize(("old", "new"), [("c1", ["c1"]), (None, [])])
@pytest.mark.parametrize(
    "data",
    [
        RECORD.data,
        Note(name="n", date_time=T0),
        Appointment(name="a", date_time=T0),
        MedicationIntake(
            medication_id="manual",
            name="d",
            source="manual",
            start_date=T0.date(),
        ),
    ],
)
async def test_the_single_condition_of_old_records_is_kept(
    store: InMemoryRecordStore, data: RecordData, old: str | None, new: list[str]
) -> None:
    record = HealthRecord(id="old", data=data, created_by="twin", updated_by="twin")
    document: dict[str, Any] = _records.dump_python(record, mode="json")
    del document["data"]["condition_ids"]
    document["data"]["condition_id"] = old
    read = await _read_back(store, document)
    assert getattr(read.data, "condition_ids", None) == new


async def _read_back(
    store: InMemoryRecordStore, document: dict[str, Any]
) -> HealthRecord:
    """Read a record as an older version of the app wrote it."""
    keys = MasterKeys({1: b"a" * 32})
    sealed = await store.twin_key("t1")
    assert sealed is not None
    key = keys.open(TWIN_KEY_PURPOSE, sealed, "t1")
    store.records["t1"]["old"] = encrypt(key, json.dumps(document).encode(), "t1/old")
    read = await EncryptedHealthRepository(store, keys).get("t1", "old")
    assert read is not None
    return read


@pytest.mark.parametrize(
    "category",
    [
        *("blood_test", "urine_test", "mri", "ct_scan", "x_ray", "ultrasound"),
        *("ecg", "endoscopy", "biopsy", "other", None),
    ],
)
async def test_old_medical_tests_are_appointments(
    store: InMemoryRecordStore, category: str | None
) -> None:
    data = {
        "kind": "medical_test",
        "name": "Bilan",
        "date_time": T0.isoformat(),
        "description": "À jeun",
        "condition_ids": ["c1"],
        "category": category,
    }
    authors = {"created_by": "twin", "updated_by": "twin"}
    read = await _read_back(store, {"id": "old", "data": data, **authors})
    assert read.data == Appointment(
        name="Bilan",
        date_time=T0,
        description="À jeun",
        condition_ids=["c1"],
        category=AppointmentCategory(category) if category else None,
    )


async def test_links_to_old_medical_tests_are_links_to_appointments(
    store: InMemoryRecordStore,
) -> None:
    note = Note(name="n", date_time=T0, appointment_ids=["a", "b"])
    record = HealthRecord(id="old", data=note, created_by="twin", updated_by="twin")
    document: dict[str, Any] = _records.dump_python(record, mode="json")
    document["data"]["medical_test_ids"] = ["b", "t"]
    read = await _read_back(store, document)
    assert isinstance(read.data, Note)
    assert read.data.appointment_ids == ["a", "b", "t"]


def test_parse_master_keys() -> None:
    keys = MasterKeys.parse(f"1:{encoded(b'a')}; 2:{encoded(b'b')}")
    assert keys.current_version == 2


@pytest.mark.parametrize("text", ["", "abc", "1:short", "1:c2hvcnQ="])
def test_bad_master_keys_are_refused_without_being_quoted(text: str) -> None:
    with pytest.raises(ValueError) as error:
        MasterKeys.parse(text)
    assert "c2hvcnQ" not in str(error.value)
