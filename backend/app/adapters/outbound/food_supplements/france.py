"""French food supplements: the public list of declared products (Compl'Alim, DGAL),
searched through the tabular API of data.gouv.fr."""

# system imports
import json
import re
from typing import Any

# local imports
from app.adapters.outbound.constants import (
    FRANCE_SUPPLEMENTS_API_URL,
    FRANCE_SUPPLEMENTS_ATTEMPTS,
    FRANCE_SUPPLEMENTS_CACHE_ENTRIES,
    FRANCE_SUPPLEMENTS_CACHE_SECONDS,
    FRANCE_SUPPLEMENTS_MAX_QUERY_WORDS,
    FRANCE_SUPPLEMENTS_MAX_RESULTS,
    FRANCE_SUPPLEMENTS_MIN_QUERY_LENGTH,
    FRANCE_SUPPLEMENTS_PAGE,
    FRANCE_SUPPLEMENTS_PATH,
    FRANCE_SUPPLEMENTS_RETRY_DELAY_SECONDS,
    FRANCE_SUPPLEMENTS_SOURCE_ID,
    FRANCE_SUPPLEMENTS_TIMEOUT_SECONDS,
)
from app.adapters.outbound.food_supplements.nutrients import nutrient
from app.adapters.outbound.reference_api import (
    Params,
    ReferenceApi,
    ReferenceApiSettings,
)
from app.domain.errors import InvalidInput
from app.domain.food_supplement import FoodSupplementProduct
from app.domain.medication import MedicationSource
from app.domain.records import MAX_INGREDIENTS, MAX_NAME, fold

_INGREDIENTS = (
    *("plantes", "nutriments", "substances"),
    *("micro_organismes", "autres_ingredients_actifs"),
)
_COLUMNS = (
    *("id", "nom_commercial", "marque", "decision", "forme_galenique"),
    *("dose_journaliere", *_INGREDIENTS),
)
_WITHDRAWN = "Retiré du marché"


class FrenchFoodSupplementProvider(ReferenceApi):
    api = ReferenceApiSettings(
        base_url=FRANCE_SUPPLEMENTS_API_URL,
        unavailable="food_supplements_unavailable",
        timeout_seconds=FRANCE_SUPPLEMENTS_TIMEOUT_SECONDS,
        attempts=FRANCE_SUPPLEMENTS_ATTEMPTS,
        retry_delay_seconds=FRANCE_SUPPLEMENTS_RETRY_DELAY_SECONDS,
        cache_seconds=FRANCE_SUPPLEMENTS_CACHE_SECONDS,
        cache_entries=FRANCE_SUPPLEMENTS_CACHE_ENTRIES,
    )
    source = MedicationSource(
        id=FRANCE_SUPPLEMENTS_SOURCE_ID,
        country="FR",
        name="Déclarations de compléments alimentaires (Compl'Alim, DGAL)",
        licence="Licence Ouverte / Etalab 2.0",
        url=FRANCE_SUPPLEMENTS_PAGE,
        language="fr",
        capabilities=frozenset({"search"}),
    )

    async def search(self, query: str) -> list[FoodSupplementProduct]:
        """Products whose name or brand has every word."""
        # Letters and digits only: the others have a meaning in the filters.
        words = re.findall(r"[^\W_]+", query.casefold())
        if len(" ".join(words)) < FRANCE_SUPPLEMENTS_MIN_QUERY_LENGTH:
            raise InvalidInput("query_too_short")
        words = words[:FRANCE_SUPPLEMENTS_MAX_QUERY_WORDS]
        products = await self._products(
            [
                *(("or", _has(word)) for word in words),
                ("decision__sort", "asc"),  # withdrawn products last
                ("page_size", str(FRANCE_SUPPLEMENTS_MAX_RESULTS)),
            ]
        )
        start = fold(" ".join(words))

        def rank(product: FoodSupplementProduct) -> tuple[bool, bool]:
            """Names that start with the search first, then marketed ones."""
            return (not fold(product.name).startswith(start), not product.marketed)

        return sorted(products, key=rank)

    async def get(self, supplement_id: str) -> FoodSupplementProduct | None:
        number = supplement_id.removeprefix(f"{FRANCE_SUPPLEMENTS_SOURCE_ID}:")
        if not (number.isascii() and number.isdigit() and len(number) <= 9):
            return None
        products = await self._products([("id__exact", number)])
        return products[0] if products else None

    async def _products(self, filters: Params) -> list[FoodSupplementProduct]:
        params = [*filters, ("columns", ",".join(_COLUMNS))]
        payload = await self._fetch(FRANCE_SUPPLEMENTS_PATH, params)
        return [_to_product(row) for row in (payload or {}).get("data") or []]


def _has(word: str) -> str:
    """The source ignores the case but not the accents: both spellings are tried."""
    spellings = dict.fromkeys((word, fold(word)))
    columns = ("nom_commercial", "marque")
    tests = [f"{name}__contains.{text}" for name in columns for text in spellings]
    return f"({','.join(tests)})"


def _to_product(row: dict[str, Any]) -> FoodSupplementProduct:
    items = [item for name in _INGREDIENTS for item in _list(row.get(name))]
    names = {fold(text): text for item in items if (text := _ingredient(item))}
    forms = (_name(item) for item in _list(row.get("nutriments")))
    nutrients = dict.fromkeys(nutrient(form) for form in forms if form)
    return FoodSupplementProduct(
        id=f"{FRANCE_SUPPLEMENTS_SOURCE_ID}:{row['id']}",
        name=_text(row.get("nom_commercial")),
        brand=_text(row.get("marque")),
        form=_text(row.get("forme_galenique")),
        daily_dose=_text(row.get("dose_journaliere")),
        ingredients=list(names.values())[:MAX_INGREDIENTS],
        nutrients=list(nutrients)[:MAX_INGREDIENTS],
        marketed=row.get("decision") != _WITHDRAWN,
        source=FRANCE_SUPPLEMENTS_SOURCE_ID,
        country="FR",
        language="fr",
    )


def _text(value: object) -> str:
    return " ".join(str(value or "").split())[:MAX_NAME].strip()


def _list(value: object) -> list[Any]:
    """Some columns hold a list, others the JSON text of one."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return []
    return value if isinstance(value, list) else []


def _name(item: object) -> str:
    return _text(item.get("nom") if isinstance(item, dict) else item)


def _ingredient(item: object) -> str:
    if not isinstance(item, dict):
        return _text(item)
    if item.get("genre"):
        # Without its quantity: many are wrong there, such as 3 bacteria a day.
        parts = (item.get(key) for key in ("genre", "espece", "souche"))
        return _text(" ".join(str(part) for part in parts if part))
    name = item.get("nom")
    quantity = item.get("quantité_par_djr")
    if not name or not isinstance(quantity, int | float) or not quantity:
        return _text(name)
    unit = item.get("unite") or ""
    return _text(f"{name} ({f'{quantity:.10g} {unit}'.strip()})")
