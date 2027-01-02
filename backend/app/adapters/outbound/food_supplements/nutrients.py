"""Plain names of the nutrients that the French source gives in a chemical form."""

# system imports
import re

# local imports
from app.domain.records import fold

_FORMS = (
    # Vitamins and trace elements before the minerals that carry them: the calcium of
    # "D-pantothénate de calcium" is not what it is taken for.
    ("Vitamine A", r"retin(ol|yl)|carotene"),
    ("Vitamine B1", r"thiamine"),
    ("Vitamine B2", r"riboflavin"),
    ("Vitamine B3", r"nicotin|niacin"),
    ("Vitamine B5", r"pantothen|pantethine|panthenol"),
    ("Vitamine B6", r"pyridox"),
    ("Vitamine B8", r"biotin"),
    ("Vitamine B9", r"foli(que|nique)|folate|pteroyl"),
    ("Vitamine B12", r"cobalamin"),
    ("Vitamine C", r"ascorb"),
    ("Vitamine D", r"calciferol|calcifediol"),
    ("Vitamine E", r"tocopher|tocotrienol"),
    ("Vitamine K", r"menaquinone|phylloquinone|phytomenadione"),
    ("Iode", r"\biod"),
    ("Sélénium", r"selen"),
    ("Molybdène", r"molybd"),
    ("Chrome", r"\bchrom"),
    ("Manganèse", r"mangan"),
    ("Cuivre", r"cuivr|cupri"),
    ("Zinc", r"\bzinc"),
    ("Fer", r"\bfer\b|ferreux|ferrique"),
    ("Fluor", r"fluor"),
    ("Bore", r"\bbor"),
    ("Magnésium", r"magnes"),
    ("Calcium", r"calci"),
    ("Potassium", r"potass"),
    ("Silicium", r"silic"),
    ("Sodium", r"sodium|sodique"),
    ("Phosphore", r"phosph"),
)


def nutrient(form: str) -> str:
    """ "Oxyde de magnésium" gives "Magnésium". A form that is not known stays as it
    is."""
    text = fold(form)
    return next((name for name, test in _FORMS if re.search(test, text)), form)
