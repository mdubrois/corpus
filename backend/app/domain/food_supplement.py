"""Country-agnostic food supplements. Connectors translate their source into it."""

# system imports
from dataclasses import dataclass, field


@dataclass(frozen=True)
class FoodSupplementProduct:
    id: str
    """Source-prefixed id, e.g. ``fr-complalim:233736``."""
    name: str
    brand: str
    form: str
    daily_dose: str
    """As declared by the manufacturer, in its own words."""
    ingredients: list[str]
    """Each with its quantity per daily dose, when it is known."""
    nutrients: list[str]
    """Vitamins and minerals by their plain name, such as "Magnésium"."""
    marketed: bool
    source: str
    country: str
    language: str


@dataclass(frozen=True)
class SupplementLabel:
    """What a photo of the packaging says. Empty where it could not be read."""

    name: str = ""
    brand: str = ""
    posology: str = ""
    ingredients: list[str] = field(default_factory=list)
    nutrients: list[str] = field(default_factory=list)
