# Medications (multi-country, multi-source)

The list of known medications is **not tied to a single API**. Corpus uses a medication provider abstraction layer with one connector per country and data source, so new countries and sources can be added without touching the rest of the app.

## Architecture

- The app (UI, health agent, timeline) only talks to a country-agnostic `MedicationProvider` interface in the backend. It never calls a third-party API directly.
- Each connector implements that interface and translates its source into a common, normalized medication model.
- Normalized model (minimum): internal source-prefixed ID (e.g. `fr-bdpm:61504672`), name, active ingredient(s) (with an international code such as ATC or INN when available), strength, form, route, packaging/presentations (with local codes such as CIS/CIP, CIP13, NDC, PZN), generic group, leaflet/SmPC link or sections, source, country, language, license/attribution, and last-updated date.
- Capabilities are declared per connector (search by name, lookup by code, generics, presentations, leaflet), and the app degrades gracefully when a connector does not support one.
- A registry maps country (and language) to an ordered list of connectors. Selection comes from the user's country setting (default: language-based guess, always editable). Several connectors can serve one country, with a priority order and fallback.
- Connector contract: `search(query, locale)`, `get(id)`, `get_by_code(code_type, code)`, `generics(id)`, `presentations(id)`, `leaflet(id, kind)`, plus `health()` and static metadata (country, source name, license, rate limits, supported languages).
- Adding a source = one connector module, its config, its attribution, and contract tests. No change in the UI or the health agent.
- Where possible, map local codes to an international standard (ATC for classes, INN/DCI for ingredients) so the health agent can reason about interactions across countries.
- If a medication is not found in any connector, the user can add it manually (name, dose, optional ingredient). Manual entries use the same normalized model with `source=manual`.

## Connectors

| Country | Source | Status | Notes |
|---|---|---|---|
| France (`FR`) | Médicaments API (https://medicaments-api.giygas.dev/, code: https://github.com/giygas/medicaments-api), built on BDPM / ANSM | First connector | Etalab 2.0 license, attribution required |
| Others (e.g. BE, CH, UK, DE, ES, IT, US, CA) | Official public registries or open APIs (to be selected per country) | Planned | One connector each, checked for license and terms before use |

French connector (Médicaments API) details:

- Use `/v1` endpoints only: `/v1/medicaments?search=` (name, up to 6 words), `/v1/medicaments/{cis}`, `/v1/medicaments?cip=`, `/v1/generiques`, `/v1/presentations/{cip}`, `/v1/medicaments/{cis}/rcp` and `/notice` (SmPC and patient leaflet as sectioned JSON).
- Legacy endpoints (`/database`, `/medicament/...`) were removed and answer `410 Gone`.
- The data covers medications authorized in France only.

## Integration rules (all connectors)

- Call third-party APIs from the backend only, never from the browser, through the connector's dedicated client with timeouts, retries with backoff, and a hard-coded host allowlist per connector (SSRF protection).
- Respect each source's rate limits and terms: cache responses (honor ETag/Last-Modified) and cache reference data server-side instead of calling on every keystroke.
- Privacy: only send the search text or a medication code. Never send the user's identity or pseudonymous ID, and never forward the user's medication list. Reference data is public and not sensitive, but which medications a user takes is (encrypted at rest like any health data).
- Each source is a third-party dependency: handle downtime gracefully (cached data, fallback connector, manual entry) and never block core features on it.
- Store a medication entry with its source-prefixed ID, country, and a snapshot of its name and ingredients, so the history stays valid if the reference data changes or a connector is replaced.
- Keep each source's license and attribution (e.g. Etalab 2.0 for France) in connector metadata and display it in the app.
- Medication text stays in the source language (see i18n): never machine-translate drug names, dosages, or leaflets silently.
- Connectors are tested against recorded fixtures (no live calls in CI) with a shared contract test suite that every connector must pass.
- The health agent can use the medication list, leaflets, and generic groups to flag possible interactions, side effects, or duplicates, always as information for a professional to confirm. It states which source and country the data comes from.
