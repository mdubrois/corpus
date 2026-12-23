"""French medications: Médicaments API, built on the public BDPM database (ANSM)."""

# system imports
import asyncio
import time
from dataclasses import dataclass
from typing import Any

# third-party imports
import httpx

# local imports
from app.domain.errors import InvalidInput, Unavailable
from app.domain.medication import Medication, MedicationSource, Presentation

_BASE_URL = "https://medicaments-api.giygas.dev"
"""Hard-coded, and redirects are not followed: no other host can be reached."""
_CACHE_SECONDS = 3600
_CACHE_ENTRIES = 500
_ATTEMPTS = 2
_MAX_RESULTS = 40
_MIN_QUERY, _MAX_WORDS = 3, 6
_SOURCE_ID = "fr-bdpm"


@dataclass
class _Cached:
    payload: Any
    etag: str | None
    fetched_at: float


class FrenchMedicationProvider:
    source = MedicationSource(
        id=_SOURCE_ID,
        country="FR",
        name="Base de données publique des médicaments (ANSM), via Médicaments API",
        licence="Licence Ouverte / Etalab 2.0",
        url=_BASE_URL,
        language="fr",
        capabilities=frozenset({"search", "lookup_by_code", "presentations"}),
    )

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport
        self._cache: dict[str, _Cached] = {}

    async def search(self, query: str) -> list[Medication]:
        words = query.split()
        if len(" ".join(words)) < _MIN_QUERY:
            raise InvalidInput("query_too_short")
        search = " ".join(words[:_MAX_WORDS]).casefold()
        payload = await self._fetch({"search": search})
        found = [self._to_medication(item) for item in payload or []]

        def rank(medication: Medication) -> tuple[bool, bool]:
            """Names that start with the search first, then marketed ones."""
            starts = medication.name.casefold().startswith(search)
            return (not starts, not medication.marketed)

        return sorted(found, key=rank)[:_MAX_RESULTS]

    async def get(self, medication_id: str) -> Medication | None:
        cis = medication_id.removeprefix(f"{_SOURCE_ID}:")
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
        if cached and time.monotonic() - cached.fetched_at < _CACHE_SECONDS:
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
        if len(self._cache) >= _CACHE_ENTRIES:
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
            base_url=_BASE_URL,
            timeout=6,
            follow_redirects=False,
            transport=self._transport,
        ) as client:
            for attempt in range(_ATTEMPTS):
                if attempt:
                    await asyncio.sleep(0.3 * 2**attempt)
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
            id=f"{_SOURCE_ID}:{item['cis']}",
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
            source=_SOURCE_ID,
            country="FR",
            language="fr",
        )
