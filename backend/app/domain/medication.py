"""Country-agnostic medication model. Connectors translate their source into it."""

# system imports
from dataclasses import dataclass, field


@dataclass(frozen=True)
class MedicationSource:
    """Static metadata of a connector. Licence and attribution are shown in the app."""

    id: str
    country: str
    name: str
    licence: str
    url: str
    language: str
    capabilities: frozenset[str]


@dataclass(frozen=True)
class Presentation:
    label: str
    codes: dict[str, str] = field(default_factory=dict)
    """Local packaging codes by type, e.g. ``{"CIP13": "3400936963504"}``."""


@dataclass(frozen=True)
class Medication:
    id: str
    """Source-prefixed id, e.g. ``fr-bdpm:61504672``."""
    name: str
    form: str
    routes: list[str]
    ingredients: list[str]
    strengths: list[str]
    presentations: list[Presentation]
    marketed: bool
    source: str
    country: str
    language: str
