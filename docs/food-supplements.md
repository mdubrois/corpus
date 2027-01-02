# Food supplements

The page **Food supplements** adds a supplement in one of three ways: a search in a public database, a photo of the label, or by hand. Each one has a dosage, a start and, once it is over, an end. It is then in the timeline, and the health agent reads it like a medication.

## Search

As for [medications](medications.md), the app only talks to an interface, `FoodSupplementProvider`, with one connector per country. The [integration rules](medications.md#integration-rules-all-connectors) are the same: from the backend only, with a fixed host, a cache, and nothing about the user.

| Country | Source | Licence |
| --- | --- | --- |
| France (`FR`) | [Declarations of food supplements](https://www.data.gouv.fr/datasets/declarations-de-complements-alimentaires) (Compl'Alim, DGAL), through the tabular API of data.gouv.fr | Etalab 2.0, attribution required |

- Every word must be in the name or the brand. The source ignores the case but not the accents: `magnésium` also finds `magnesium`, but not the other way round.
- Products withdrawn from the market are shown last, and marked: someone may still take one.
- The source is sometimes down for a few seconds or more. The connector tries three times, then uses an expired answer if it has one. Typing and the photo never need it.
- An entry keeps a snapshot of the product (name, brand, ingredients). Correcting it does not ask the source again.

## Nutrients

An entry lists its nutrients (vitamins and minerals) apart from its ingredients, such as `Magnésium (300 mg)`.

- The French source gives their chemical form and no amount. `food_supplements/nutrients.py` turns the form into a plain name: `Acide L-ascorbique` gives `Vitamine C`. A form it does not know stays as it is.
- A salt counts for what it is taken for: `D-pantothénate de calcium` is vitamin B5, not calcium.
- A photo gives the amounts printed on the label, for the daily dose.
- The user can always change them, also for a product of the source, to add the amounts.

## Photo of the label

1. The browser draws the photo again from its pixels, smaller, as a JPEG: its hidden details (place, date, device) are left behind. The backend refuses a photo that still has some.
2. `POST /api/food-supplements/label` sends it to the model that reads documents (`AI_DOCUMENT_MODEL`), with zero retention. It needs the AI consent and the key of the user, and counts in the monthly limit.
3. The name, email and birth date of the user are taken out of the answer, which fills the form. The user checks it, then saves.

Neither the photo nor the answer is stored or logged. What is visible on the photo is sent as it is: the page asks to hide any name first.

## Limits

- No check of interactions with medications, and no barcode.
- Quantities are text, as declared or printed: they cannot be added up.
