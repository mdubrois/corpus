"""Ports for health data: the record store, medication sources and the agent."""

# system imports
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

# local imports
from app.domain.food_supplement import FoodSupplementProduct, SupplementLabel
from app.domain.medication import Medication, MedicationSource
from app.domain.records import Analysis, DocumentType, HealthRecord
from app.domain.storage import DatabaseSizes


class HealthRepository(Protocol):
    """Records of a digital twin. Implementations encrypt before persisting."""

    async def create_twin(self, twin_id: str) -> None:
        """Create the twin and its data key. Does nothing if it exists."""
        ...

    async def delete_twin(self, twin_id: str) -> None:
        """Delete the data key and every record."""
        ...

    async def all(self, twin_id: str) -> list[HealthRecord]:
        """Every record, most recent first."""
        ...

    async def count(self, twin_id: str) -> int: ...

    async def sizes(self, twin_id: str) -> DatabaseSizes:
        """The space taken in the database. Nothing is decrypted."""
        ...

    async def get(self, twin_id: str, record_id: str) -> HealthRecord | None: ...

    async def add(self, twin_id: str, record: HealthRecord) -> None: ...

    async def replace(self, twin_id: str, record: HealthRecord) -> bool:
        """Overwrite a record. False if this twin has no such record."""
        ...

    async def delete(
        self, twin_id: str, record_id: str, updates: list[HealthRecord]
    ) -> bool:
        """Delete a record and overwrite those that referred to it, all or nothing.
        False if this twin has no such record."""
        ...


class MedicationProvider(Protocol):
    """One connector per country and source. Never receives anything about the user."""

    @property
    def source(self) -> MedicationSource: ...

    async def search(self, query: str) -> list[Medication]: ...

    async def get(self, medication_id: str) -> Medication | None: ...

    async def get_by_code(self, code_type: str, code: str) -> Medication | None: ...


class FoodSupplementProvider(Protocol):
    """Same rules as ``MedicationProvider``."""

    @property
    def source(self) -> MedicationSource: ...

    async def search(self, query: str) -> list[FoodSupplementProduct]: ...

    async def get(self, supplement_id: str) -> FoodSupplementProduct | None: ...


class SupplementLabelReader(Protocol):
    async def read(self, mime_type: DocumentType, image: bytes) -> SupplementLabel:
        """Read a photo of the packaging. Nothing is kept."""
        ...


@dataclass(frozen=True)
class AgentRequest:
    """Minimised input: no name, email, account id or twin id."""

    records: list[HealthRecord]
    """With short references as ids and links."""
    language: str
    now: datetime


class HealthAgent(Protocol):
    async def analyze(self, request: AgentRequest) -> Analysis: ...
