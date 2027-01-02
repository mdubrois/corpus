"""French medications: Médicaments API, built on the public BDPM database (ANSM)."""

# system imports
from typing import Any

# local imports
from app.adapters.outbound.constants import (
    FRANCE_MEDICATIONS_API_URL,
    FRANCE_MEDICATIONS_ATTEMPTS,
    FRANCE_MEDICATIONS_CACHE_ENTRIES,
    FRANCE_MEDICATIONS_CACHE_SECONDS,
    FRANCE_MEDICATIONS_MAX_QUERY_WORDS,
    FRANCE_MEDICATIONS_MAX_RESULTS,
    FRANCE_MEDICATIONS_MIN_QUERY_LENGTH,
    FRANCE_MEDICATIONS_RETRY_DELAY_SECONDS,
    FRANCE_MEDICATIONS_SOURCE_ID,
    FRANCE_MEDICATIONS_TIMEOUT_SECONDS,
)
from app.adapters.outbound.reference_api import ReferenceApi, ReferenceApiSettings
from app.domain.errors import InvalidInput
from app.domain.medication import Medication, MedicationSource, Presentation

_PATH = "/v1/medicaments"


class FrenchMedicationProvider(ReferenceApi):
    api = ReferenceApiSettings(
        base_url=FRANCE_MEDICATIONS_API_URL,
        unavailable="medications_unavailable",
        timeout_seconds=FRANCE_MEDICATIONS_TIMEOUT_SECONDS,
        attempts=FRANCE_MEDICATIONS_ATTEMPTS,
        retry_delay_seconds=FRANCE_MEDICATIONS_RETRY_DELAY_SECONDS,
        cache_seconds=FRANCE_MEDICATIONS_CACHE_SECONDS,
        cache_entries=FRANCE_MEDICATIONS_CACHE_ENTRIES,
    )
    source = MedicationSource(
        id=FRANCE_MEDICATIONS_SOURCE_ID,
        country="FR",
        name="Base de données publique des médicaments (ANSM), via Médicaments API",
        licence="Licence Ouverte / Etalab 2.0",
        url=FRANCE_MEDICATIONS_API_URL,
        language="fr",
        capabilities=frozenset({"search", "lookup_by_code", "presentations"}),
    )

    async def search(self, query: str) -> list[Medication]:
        words = query.split()
        if len(" ".join(words)) < FRANCE_MEDICATIONS_MIN_QUERY_LENGTH:
            raise InvalidInput("query_too_short")
        search = " ".join(words[:FRANCE_MEDICATIONS_MAX_QUERY_WORDS]).casefold()
        payload = await self._fetch(_PATH, [("search", search)])
        found = [self._to_medication(item) for item in payload or []]

        def rank(medication: Medication) -> tuple[bool, bool]:
            """Names that start with the search first, then marketed ones."""
            starts = medication.name.casefold().startswith(search)
            return (not starts, not medication.marketed)

        return sorted(found, key=rank)[:FRANCE_MEDICATIONS_MAX_RESULTS]

    async def get(self, medication_id: str) -> Medication | None:
        cis = medication_id.removeprefix(f"{FRANCE_MEDICATIONS_SOURCE_ID}:")
        if not (cis.isascii() and cis.isdigit() and len(cis) == 8):
            return None
        payload = await self._fetch(f"{_PATH}/{cis}", [])
        return self._to_medication(payload) if payload else None

    async def get_by_code(self, code_type: str, code: str) -> Medication | None:
        if code_type == "CIS":
            return await self.get(code)
        if code_type not in {"CIP7", "CIP13"} or not (
            code.isascii() and code.isdigit()
        ):
            return None
        payload = await self._fetch(_PATH, [("cip", code)])
        item = payload[0] if isinstance(payload, list) and payload else payload
        return self._to_medication(item) if item else None

    @staticmethod
    def _to_medication(item: dict[str, Any]) -> Medication:
        # "SA" is an active substance; "FT" its therapeutic fraction (a duplicate).
        composition = [
            part
            for part in item.get("composition") or []
            if part.get("natureComposant") == "SA"
        ]
        return Medication(
            id=f"{FRANCE_MEDICATIONS_SOURCE_ID}:{item['cis']}",
            name=item["elementPharmaceutique"],
            form=item.get("formePharmaceutique") or "",
            routes=item.get("voiesAdministration") or [],
            ingredients=[part["denominationSubstance"] for part in composition],
            strengths=[part.get("dosage") or "" for part in composition],
            presentations=[
                Presentation(
                    label=entry.get("libelle") or "",
                    codes={
                        name: str(entry[field])
                        for name, field in (("CIP7", "cip7"), ("CIP13", "cip13"))
                        if entry.get(field)
                    },
                )
                for entry in item.get("presentation") or []
            ],
            marketed=item.get("etatComercialisation") == "Commercialisée",
            source=FRANCE_MEDICATIONS_SOURCE_ID,
            country="FR",
            language="fr",
        )
