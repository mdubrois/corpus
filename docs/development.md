# Development

## Architecture

```mermaid
flowchart LR
    UI["React app"] -- "/api, same origin" --> In["Inbound adapters<br/>routers, security"]
    In --> App["Application<br/>accounts, twin, export"]
    App --> Dom["Domain"]
    App -. ports .-> Enc["Encrypted repository"]
    Enc --> PG[("Postgres<br/>health schema")]
    App -. ports .-> Id[("Postgres<br/>identity schema")]
    App -. ports .-> Ext["Google, Médicaments API, Claude"]
```

The backend is hexagonal: `domain` and `application` import no framework, and adapters implement the ports. `adapters/inbound/dependencies.py` is the only place that builds them.

## How data is protected

**Two separate stores.** `identity.accounts` holds the name, the email, the picture address, the language and the twin id in one encrypted blob. `health.twins` and `health.records` hold only random ids and ciphertext. No key or readable column links the two: the server has to decrypt the account to find the twin.

**Envelope encryption.** Each twin has a random AES-256 key that encrypts its records (AES-256-GCM, new nonce each time). That key is stored wrapped by a master key from `MASTER_KEYS`. The ids of the twin and of the record are authenticated, so a blob moved to another row does not open.

**Nothing readable.** The kind and the date of a record are encrypted too. Filtering and sorting happen in memory, on the server, with at most 5,000 records per twin. A search by name, date or linked condition goes through `POST /api/entries/search`: a name is health data, and an address ends up in logs. If this limit becomes too small, design an encrypted index rather than adding readable columns.

**Sessions.** The browser holds a random token in an `HttpOnly`, `SameSite=Strict` cookie; the database holds its keyed hash. Sessions end after one hour without activity, twelve hours at most, or on sign-out. State-changing requests also need an allowed `Origin` and a CSRF token bound to the session.

**Consent.** Health routes answer `consent_required` until the user accepts the storage text. The agent needs a second consent. Each decision is kept with its date and the version of the text.

**Documents** are anonymised in the browser, then encrypted like the records and kept in a file storage. See [Documents](documents.md).

**Admins.** The routes under `/api/admin` depend on `require_admin`, set once for the whole router in `main.py`: a new page for admins puts its routes there, and its path in `adminPages` (`AppShell.tsx`) and under `RequireAdmin` (`App.tsx`). They return totals, never health data nor the twin id. A development account is never an admin.

**Export and erasure** need a sign-in less than ten minutes old. The export link works once, for its owner, for five minutes; the archive is sent while it is built, one part of a file in memory at a time.

!!! note "Limit of the recent sign-in"
    The app sends the user through Google again, but Google may accept its own open session without asking for a password.

**Health agent.** The model gets entries of the last 90 days, and conditions and treatments still going on then, without appointments, documents or imported days, with short references (`e1`, `e2`), dates without times, and no name, email, account id or twin id. Free text is sent as typed, which the consent text says.

**Investigations** run a graph and an MCP server limited to one twin. The graph is kept encrypted in the schema `dotty`, and goes with the record. See [Investigations](investigations.md#security).

## Adding things

- **A medication source:** implement `MedicationProvider` in `adapters/outbound/medications/`, with recorded fixtures, and add it to the list in `dependencies.py`. Same for food supplements, with `FoodSupplementProvider` in `adapters/outbound/food_supplements/`.
- **A tracker:** see [Trackers](trackers.md#adding-a-source).
- **A language:** add `frontend/src/shared/i18n/locales/<code>/common.json`, register it in `i18n/index.ts`, and add the code to `Language` in `backend/app/domain/account.py`. Have the disclaimers and consents reviewed by a person.
- **A kind of entry:** a dataclass in `domain/records.py`, its request and response schemas, then the form and the texts. A link to another kind goes in `LINK_KINDS`. No migration is needed. Once there is real data, changing the shape of an existing kind means converting old records when they are read, in `health_repository.py`: they are encrypted, so SQL cannot do it. See the [data model](database.md#health-data-model).

## Tests

| Suite | What it covers |
| --- | --- |
| `backend/tests/unit` | Domain rules, encryption, checks of files, ID token checks, medication connector, agent input, settings |
| `backend/tests/api` | Every private route refuses anonymous calls; isolation between users; CSRF, origin, headers, limits; full journeys |
| `backend/tests/integration` | The same on Postgres; investigations with the real graph and MCP server, and a made-up model; no readable data in any table; key rotation |
| `frontend/src/**/*.test.*` | Sign-in, consent, forms, agent display, sign-out, unused translations |

Postgres tests run when `TEST_DATABASE_URL` is set. They empty the tables, so use a separate database:

```bash
docker compose up -d
docker compose exec postgres createdb -U corpus corpus_test
cd backend && TEST_DATABASE_URL=postgresql://corpus:corpus@localhost:5433/corpus_test uv run pytest
```
