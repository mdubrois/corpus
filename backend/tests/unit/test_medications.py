"""French connector, against recorded responses (no network)."""

# system imports
import json
from collections.abc import Callable
from pathlib import Path

# third-party imports
import httpx
import pytest

# local imports
from app.adapters.outbound.medications.france import FrenchMedicationProvider
from app.domain.errors import InvalidInput, Unavailable

ITEMS = json.loads(
    (Path(__file__).parents[1] / "fixtures/medicaments_search.json").read_text()
)
Handler = Callable[[httpx.Request], httpx.Response]


def provider(handler: Handler) -> FrenchMedicationProvider:
    return FrenchMedicationProvider(httpx.MockTransport(handler))


async def test_search_is_normalised_ranked_and_cached() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json=ITEMS)

    connector = provider(handler)
    found = await connector.search("Doliprane")
    await connector.search("doliprane")
    assert len(calls) == 1
    assert calls[0].url.host == "medicaments-api.giygas.dev"
    assert [m.name.split()[0] for m in found] == [
        "DOLIPRANE",
        "DOLIPRANE",
        "CODOLIPRANE",
    ]
    assert [m.marketed for m in found] == [True, False, True]
    assert found[0].id == "fr-bdpm:60234100"
    assert found[0].ingredients == ["PARACÉTAMOL"]
    assert found[2].presentations[0].codes["CIP13"] == "3400927562396"


async def test_no_match_is_an_empty_list() -> None:
    assert await provider(lambda _: httpx.Response(404)).search("zzzz") == []


async def test_short_query_never_reaches_the_source() -> None:
    with pytest.raises(InvalidInput):
        await provider(lambda _: pytest.fail("called")).search("ab")


async def test_unknown_id_formats_never_reach_the_source() -> None:
    connector = provider(lambda _: pytest.fail("called"))
    for bad in ("fr-bdpm:../admin", "fr-bdpm:1", "other:60234100"):
        assert await connector.get(bad) is None


async def test_outage_falls_back_on_an_expired_answer() -> None:
    up = True

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=ITEMS) if up else httpx.Response(503)

    connector = provider(handler)
    await connector.search("doliprane")
    up = False
    for cached in connector._cache.values():
        cached.fetched_at = float("-inf")
    assert len(await connector.search("doliprane")) == 3
    with pytest.raises(Unavailable):
        await connector.search("ibuprofene")


async def test_redirects_are_not_followed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "medicaments-api.giygas.dev"
        return httpx.Response(302, headers={"Location": "http://169.254.169.254/"})

    with pytest.raises(Unavailable):
        await provider(handler).search("doliprane")
