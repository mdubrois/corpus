"""French connector, against recorded responses (no network), and saved entries."""

# system imports
import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

# third-party imports
import httpx
import pytest
from pydantic import TypeAdapter

# local imports
from app.adapters.outbound.food_supplements.france import FrenchFoodSupplementProvider
from app.adapters.outbound.food_supplements.nutrients import nutrient
from app.domain.errors import InvalidInput, Unavailable
from app.domain.records import FoodSupplement

ROWS = json.loads(
    (Path(__file__).parents[1] / "fixtures/complalim_search.json").read_text()
)
Handler = Callable[[httpx.Request], httpx.Response]


def provider(handler: Handler) -> FrenchFoodSupplementProvider:
    return FrenchFoodSupplementProvider(httpx.MockTransport(handler))


async def test_search_is_normalised_ranked_and_cached() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json=ROWS)

    connector = provider(handler)
    found = await connector.search("Citrate")
    await connector.search("citrate")
    assert len(calls) == 1
    assert calls[0].url.host == "tabular-api.data.gouv.fr"
    assert found[0].id == "fr-complalim:175300"
    assert found[0].brand == "Solgar"
    assert [product.marketed for product in found][-1] is False


async def test_every_word_is_looked_for_in_the_name_and_the_brand() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"data": []})

    assert await provider(handler).search("magnésium),id__exact.1 solgar") == []
    assert calls[0].url.params.get_list("or")[0] == (
        "(nom_commercial__contains.magnésium,nom_commercial__contains.magnesium,"
        "marque__contains.magnésium,marque__contains.magnesium)"
    )
    # What could change the filter is taken out of the words.
    assert calls[0].url.params.get_list("or")[1:] == [
        f"(nom_commercial__contains.{word},marque__contains.{word})"
        for word in ("id", "exact", "1", "solgar")
    ]


async def test_ingredients_of_every_shape_are_read() -> None:
    row = {
        "id": 1,
        "nom_commercial": "Test",
        "plantes": [{"nom": "Ginkgo", "quantité_par_djr": 120.0, "unite": "mg"}],
        "nutriments": ["Zinc", "ZINC", ""],
        "substances": [{"nom": "glucose", "quantité_par_djr": None, "unite": "mg"}],
        "micro_organismes": json.dumps(
            [
                {
                    "genre": "Lactobacillus",
                    "espece": "casei",
                    "souche": "",
                    "quantité_par_djr": 3.0,
                }
            ]
        ),
        "autres_ingredients_actifs": "not json",
    }
    connector = provider(lambda _: httpx.Response(200, json={"data": [row]}))
    product = await connector.get("fr-complalim:1")
    assert product is not None
    assert product.ingredients == [
        "Ginkgo (120 mg)",
        "ZINC",
        "glucose",
        "Lactobacillus casei",
    ]


async def test_what_is_not_a_search_or_an_id_never_reaches_the_source() -> None:
    connector = provider(lambda _: pytest.fail("called"))
    with pytest.raises(InvalidInput):
        await connector.search("a(.")
    for bad in ("fr-complalim:../admin", "fr-complalim:", "other:1"):
        assert await connector.get(bad) is None


async def test_outage_falls_back_on_an_expired_answer() -> None:
    up = True

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=ROWS) if up else httpx.Response(503)

    connector = provider(handler)
    found = await connector.search("citrate")
    up = False
    for cached in connector._cache.values():
        cached.fetched_at = float("-inf")
    assert await connector.search("citrate") == found
    with pytest.raises(Unavailable, match="food_supplements_unavailable"):
        await connector.search("spiruline")


@pytest.mark.parametrize(
    ("form", "name"),
    [
        ("Oxyde de magnésium", "Magnésium"),
        ("Acide L-ascorbique", "Vitamine C"),
        ("D-pantothénate de calcium", "Vitamine B5"),
        ("Pantéthine", "Vitamine B5"),
        ("Cholécalciférol", "Vitamine D"),
        ("Iodure de potassium", "Iode"),
        ("Molybdate de sodium", "Molybdène"),
        ("Pyridoxal 5'-phosphate", "Vitamine B6"),
        ("Fumarate ferreux", "Fer"),
        ("Forme inconnue", "Forme inconnue"),
    ],
)
def test_nutrients_have_a_plain_name(form: str, name: str) -> None:
    assert nutrient(form) == name


async def test_a_nutrient_in_several_forms_is_given_once() -> None:
    connector = provider(lambda _: httpx.Response(200, json=ROWS))
    found = {product.id: product for product in await connector.search("magn")}
    rescue = found["fr-complalim:387430"]
    assert rescue.nutrients == ["Vitamine B6", "Magnésium"]
    assert "Oxyde de magnésium" in rescue.ingredients


def test_an_entry_saved_before_these_fields_still_opens() -> None:
    saved = b'{"name":"Zinc","start_date":"2026-01-01","kind":"food_supplement"}'
    entry = TypeAdapter(FoodSupplement).validate_json(saved)
    assert entry == FoodSupplement(name="Zinc", start_date=date(2026, 1, 1))
    assert entry.source == "manual"


@pytest.mark.parametrize("name", ["ingredients", "nutrients"])
def test_lists_are_bounded(name: str) -> None:
    for texts in (["x"] * 101, ["x" * 201]):
        fields: dict[str, Any] = {name: texts}
        with pytest.raises(InvalidInput):
            FoodSupplement(name="Zinc", start_date=date(2026, 1, 1), **fields)
