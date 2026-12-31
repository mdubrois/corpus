"""French medications: Médicaments API, built on the public BDPM database (ANSM)."""

# system imports
import asyncio
import time
from dataclasses import dataclass
from typing import Any

# third-party imports
import httpx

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
from app.domain.errors import InvalidInput, Unavailable
from app.domain.medication import Medication, MedicationSource, Presentation


@dataclass
class _Cached:
    payload: Any
    etag: str | None
    fetched_at: float


class FrenchMedicationProvider:
    source = MedicationSource(
        id=FRANCE_MEDICATIONS_SOURCE_ID,
        country="FR",
        name="Base de données publique des médicaments (ANSM), via Médicaments API",
        licence="Licence Ouverte / Etalab 2.0",
        url=FRANCE_MEDICATIONS_API_URL,
        language="fr",
        capabilities=frozenset({"search", "lookup_by_code", "presentations"}),
    )

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport
        self._cache: dict[str, _Cached] = {}

    async def search(self, query: str) -> list[Medication]:
        words = query.split()
        if len(" ".join(words)) < FRANCE_MEDICATIONS_MIN_QUERY_LENGTH:
            raise InvalidInput("query_too_short")
        search = " ".join(words[:FRANCE_MEDICATIONS_MAX_QUERY_WORDS]).casefold()
        payload = await self._fetch({"search": search})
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
        payload = await self._fetch({}, path=f"/{cis}")
        return self._to_medication(payload) if payload else None

    async def get_by_code(self, code_type: str, code: str) -> Medication | None:
        if code_type == "CIS":
            return await self.get(code)
        if code_type not in {"CIP7", "CIP13"} or not (
            code.isascii() and code.isdigit()
        ):
            return None
        payload = await self._fetch({"cip": code})
        item = payload[0] if isinstance(payload, list) and payload else payload
        return self._to_medication(item) if item else None

    async def _fetch(self, params: dict[str, str], path: str = "") -> Any:
        """GET with cache, revalidation and retries. None if the source has no match.

        If the source is down, an expired cached answer is better than none.
        """
        key = f"{path}?{params}"
        cached = self._cache.get(key)
        if (
            cached
            and time.monotonic() - cached.fetched_at < FRANCE_MEDICATIONS_CACHE_SECONDS
        ):
            return cached.payload
        headers = {"If-None-Match": cached.etag} if cached and cached.etag else {}
        response = await self._get(f"/v1/medicaments{path}", params, headers)
        if response is None:
            if cached:
                return cached.payload
            raise Unavailable("medications_unavailable")
        if response.status_code == httpx.codes.NOT_MODIFIED and cached:
            cached.fetched_at = time.monotonic()
            return cached.payload
        found = response.status_code == httpx.codes.OK
        payload = response.json() if found else None
        if len(self._cache) >= FRANCE_MEDICATIONS_CACHE_ENTRIES:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = _Cached(
            payload, response.headers.get("etag"), time.monotonic()
        )
        return payload

    async def _get(
        self, path: str, params: dict[str, str], headers: dict[str, str]
    ) -> httpx.Response | None:
        """None when the source is unreachable, overloaded or refuses the request."""
        async with httpx.AsyncClient(
            base_url=FRANCE_MEDICATIONS_API_URL,
            timeout=FRANCE_MEDICATIONS_TIMEOUT_SECONDS,
            follow_redirects=False,
            transport=self._transport,
        ) as client:
            for attempt in range(FRANCE_MEDICATIONS_ATTEMPTS):
                if attempt:
                    await asyncio.sleep(
                        FRANCE_MEDICATIONS_RETRY_DELAY_SECONDS * 2**attempt
                    )
                try:
                    response = await client.get(path, params=params, headers=headers)
                except httpx.HTTPError:
                    continue
                if response.status_code in {200, 304, 404}:
                    return response
                if response.status_code < 500:
                    return None
        return None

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
