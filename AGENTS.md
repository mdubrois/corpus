# AGENTS.md

Corpus is a web app that builds a **digital twin** of a person by hosting all of their health data in one place.
Users can visualize their data as charts, and have a **health agent** analyze it to detect potential problems (for example, analyzing MRI or CT scan results).

Corpus aims to give users a complete, private, and understandable view of their health, and to help them and their care providers spot issues earlier.

## Features

- Authentication via Google OAuth.
- Centralized storage of all health data in a single digital twin (one per user), pseudonymized: the user's identity (name, email) is never directly associated with their health data.
- Import of health data from multiple sources (wearables, apps, lab results, medical files).
- Integration with fitness trackers and smartwatches (Garmin, Oura and Withings, others later such as Apple Health, Fitbit) to continuously collect richer data, with encrypted access tokens.
- Upload and storage of medical documents and imaging (MRI, CT scan, X-ray, ultrasound, blood tests, reports) as images, image sequences or PDF, linked to appointments and conditions, and anonymized in the browser before they are sent, and searchable by the text read in them (see [docs/documents.md](./docs/documents.md)). A medical test is an appointment with a category such as MRI or blood test.
- Visualization of health data as interactive charts (trends over time, comparisons, ranges, anomalies).
- Health agent (AI) that analyzes the collected data and documents to detect problems, explain findings in plain language, and suggest follow-up questions for a medical professional.
- Investigations: from a symptom, a condition or an appointment and a question, the health agent shows its reasoning, answers, proposes options (possible causes, leads), opens one branch per option the user picks, and answers questions in each branch, to prepare an appointment. The whole discussion is shown like a git graph. See [docs/investigations.md](./docs/investigations.md).
- AI settings: each user gives their own OpenRouter API key, sees the price and the tokens of the month in their currency (EUR by default, or USD), and can set a monthly limit. See [docs/health-agent.md](./docs/health-agent.md#the-key-of-each-user).
- Account activity: each user sees the security events of their account (sign-ins, exports, documents opened) in the settings, and can sign out all devices. A route that does something sensitive calls `record_event`. See [docs/database.md](./docs/database.md#identitysecurity_events).
- Admin page, only for the admins of `AUTH_ADMIN_EMAILS`: every account with its storage, number of documents, creation date and last sign-in, and its deletion, and in a second tab the security events of the accounts. Totals only, never health data. See [docs/deployment.md](./docs/deployment.md#admins).
- Multilingual interface (i18n): the app supports several display languages. English (`en`, the default) and French (`fr`) are delivered; the user picks one in the settings.
- Interactive 3D human body view (front and back) where the user can pinpoint exactly where a pain or symptom is located, with its intensity (0-10) and description. The health agent identifies the precise anatomical name of the selected zone (muscle, joint, organ, region) and links it to related data (injuries, scans, activities).
- Medication tracking: the user searches and selects medications from a reference list (name, CIS/CIP code, dosage, generics, leaflet) provided by country-specific medication connectors (France first), instead of typing free text.
- Food supplements: searched in a public database (France first), read by the AI on a photo of the label, or typed, with their nutrients, a dosage, a start and an end. The photo is never stored. See [docs/food-supplements.md](./docs/food-supplements.md).
- Timeline of the user's health history (events, diagnoses, treatments, medications, injuries, milestones).
- Manual entries: symptoms, feelings, pain scale (0-10), medications, notes.
- Sharing of the digital twin (or part of it) with a doctor or coach, with revocable, fine-grained access.
- All health data is encrypted: every metric, entry, document, and image is encrypted at rest (application-level, before it is written to the database or object storage) and in transit (TLS). Nothing health-related is ever stored in plaintext.
- Data portability: the user can download all of their data at any time, self-service from the app (no request or approval needed), and can delete it at any time.
  - The export is pseudonymized, exactly like what is stored in the database: it is keyed by the pseudonymous ID and contains no name, email, or other direct identifier (identity data is kept in a separate store and is not part of the health data export).
  - The export is complete: all metrics, tracker data, manual entries, body-view pain history, timeline, agent analyses, and original uploaded documents and imaging.
  - Machine-readable formats (JSON/CSV for structured data, original files for documents and imaging, DICOM kept as-is), delivered as a single archive.
  - The export is generated server-side, decrypted in memory only for the authenticated owner, delivered over an authenticated, expiring, single-use download link (`Cache-Control: no-store`), and never stored in plaintext after delivery.
  - Exporting requires a recent re-authentication, is rate-limited, and is recorded in the security log.

## Workflow

### Initial Setup

- User authenticates via Google OAuth.
- User connects data sources (e.g. Garmin watch) and/or uploads existing medical documents.
- User starts the first import; the digital twin is built from the imported data.

### Regular Usage

- User authenticates via Google OAuth.
- User syncs sources or uploads new data (e.g. a new scan or lab result).
- User adds manual entries (symptoms, pain, notes) and medications picked from the medication reference list.
- User clicks on the body view to locate a pain; the agent names the anatomical zone and the pain is saved on the timeline.
- User explores charts and the health timeline.
- User asks the health agent to analyze new or existing data (e.g. an MRI report or scan).
- User investigates a symptom before an appointment: possible causes, branches, questions for the doctor.
- User shares selected data with a healthcare professional.
- User can download all of their data at any time.

## Tracker Data (Garmin and other wearables)

Trackers and smartwatches (Garmin first) feed the digital twin with continuous data: activities (without GPS tracks), heart rate and HRV, sleep, Body Battery and stress, steps, VO2 Max and training load, SpO2, weight, and menstrual cycle data. Each source is a pluggable connector with encrypted credentials, and data is normalized into a common schema.

Withings gives body composition, blood pressure, cardiovascular and nerve health, and temperature. Oura gives sleep, readiness, stress, activity, cardio, tags and sessions, never the ring model nor its battery.

The sources can copy each other's data: all of it is stored, and `domain/sources.py` says which source wins for each metric when it is read. A Withings account can hold several people: never import before the user has confirmed who they are.

Details: [docs/trackers.md](./docs/trackers.md)

## Medications (multi-country, multi-source)

Medications are never tied to one API. The app talks to a country-agnostic `MedicationProvider` interface, with one connector per country and data source (France first, via the Médicaments API) and a normalized medication model. Third-party calls are backend-only, cached, allowlisted, and never include user identity or the user's medication list.

Details: [docs/medications.md](./docs/medications.md)

## Health Agent

The agent analyzes structured data (metrics, labs, tracker data) and unstructured data (reports, imaging). It is an assistive tool, **not** a medical device and **not** a diagnosis: always show a disclaimer, explain findings in plain language, cite the data used, state uncertainty, flag urgent findings, and never prescribe or change treatment. Only pseudonymized, minimized data is sent to AI models.

A route that asks an AI depends on `allow_ai`: it checks the consent and the monthly limit, and gives the adapters the key of the caller. There is no key in the environment.

Details: [docs/health-agent.md](./docs/health-agent.md)

## Investigations (Dotty graphs)

Read [docs/investigations.md](./docs/investigations.md) before any work on this: it has the concept, the vocabulary, how it works and what is left to check.

- An **investigation** starts from one symptom, condition or appointment. Each question, with its reasoning (**steps**), answer and **options**, is a **turn**. Two turns after the same parent are two **branches**. A branch can be merged into others: it is set aside, and they are told that it is no longer relevant. An option is a lead for the doctor; a symptom becomes a condition only once a doctor finds the diagnosis.
- [Dotty](https://github.com/mdubrois/dotty) is the AI engine: one encrypted cook graph per investigation, which holds the whole history, in the Postgres schema `dotty`. A health record with the same id holds the discussion to show and export. Designs are JSON files in `backend/app/graph/`. Only outbound adapters import `dotty`.
- The model reads the data of one twin through a read-only MCP server (FastMCP, stdio).
- The model can look at the images of documents. They are attached when a request is sent (`adapters/outbound/agent/images.py`): never write them in the cook graph.
- The model can search the web. Its instructions forbid details about the person in searches: keep that rule.
- Adding a turn and answering it are two requests: a question is saved before the model is asked.

## Stack

- Backend: FastAPI
- AI graphs: Dotty (from GitHub, pinned to a tag), with a FastMCP server over stdio
- Frontend: React
- Database: PostgreSQL (or any preferred relational database)
- File storage: encrypted object storage for documents and imaging
- Medication reference data: provider abstraction with one connector per country/source (France: Médicaments API, https://medicaments-api.giygas.dev/)
- Authentication: Google OAuth
- Data Encryption: Refer to ./docs/security-guidelines.md
- Hosting: Vercel

## Internationalization (i18n)

The app is multilingual by design: English (`en`, the default) and French (`fr`). Code and identifiers stay in English; all user-facing text goes through the i18n layer with stable keys, locale-aware formatting, and a language preference (saved setting, else `en`). Medical disclaimers are written and reviewed per language.

Details: [docs/i18n.md](./docs/i18n.md)

## Graphic Style

- The web app design MUST follow Apple's **Liquid Glass** style: translucent, layered surfaces that blur and refract the content behind them, with soft highlights, subtle depth, rounded shapes, and fluid, spring-like animations.
  - Implement with CSS: `backdrop-filter: blur() saturate()`, semi-transparent backgrounds, thin light borders, soft inner highlights and shadows, large border radii. Use design tokens (CSS variables) so the glass look is defined once and reused.
  - Use glass for navigation bars, sidebars, cards, modals, popovers, and floating controls; keep content (charts, text, the body view) readable on top of it.
  - Accessibility first: sufficient text contrast (WCAG AA) over blurred backgrounds, a solid fallback when `backdrop-filter` is unsupported, and respect `prefers-reduced-transparency`, `prefers-reduced-motion`, and `prefers-contrast`.
  - Support light, dark and Lirk modes, each with its own tuned glass tokens. Lirk is as light as the light mode but softer and pinker, keeping cyan and blue-green nuances, for users who tire of glare or strong contrast; it still meets WCAG AA.
  - Keep performance in mind: limit nested blurs and the glass surface area, especially on mobile.
- Clean and modern design with intuitive navigation.
- Calm, trustworthy look suited to health data.
- The human body view must be anatomically accurate, smooth to rotate and zoom, inclusive (neutral body model, with sex and body-type options), and usable on touch screens.
- Charts must be clear, accessible (color-blind safe), and readable on mobile.
- It's for a webapp.

## Security & Privacy

- Health data is highly sensitive: treat all of it as personal and confidential.
- **Identity is separated from health data.** The user's name, email, and other identifying information must never be stored directly alongside health data.
  - Identity (Google account: name, email, thumbnail) lives in a separate store/table from health data.
  - Health data is linked only to a random, non-guessable pseudonymous ID (e.g. UUID v4), never to a name or email.
  - The link between identity and pseudonymous ID is restricted, encrypted, and only resolved server-side when strictly needed.
  - Health data, exports (including the user's own full export), shared data, logs, and analytics must not contain direct identifiers.
  - Data sent to the health agent or any AI model uses the pseudonymous ID only, never the user's name or email.
  - Uploaded documents (reports, scans) should have identifying metadata (name, birth date, patient ID in DICOM headers) stripped or redacted where possible before storage and analysis.
- Never log health data, tokens, or personal identifiers.
- Encrypt all health data and all access tokens; keys must never be committed.
  - Encryption applies to every health data type: tracker metrics, manual entries, pain locations, agent analyses, uploaded documents, and imaging (including thumbnails and derived files).
  - Encryption happens in the backend before persistence (application-level), in addition to disk/database encryption provided by the host.
  - Use authenticated encryption (e.g. AES-256-GCM) with per-user data keys, themselves protected by a master key kept outside the database (KMS or secret manager) and rotatable.
  - Decrypt only in memory, only when needed (display, analysis, export), and never write decrypted data to logs, caches, or temp files.
  - Details and algorithms: ./docs/security-guidelines.md.
- Respect applicable regulations (GDPR, HIPAA where relevant): explicit consent, data minimization, right to access, export, and erasure.
- Never commit `.env` files or real patient data; use synthetic data for development and tests.

### Detailed requirements

The security guidelines are mandatory (MUST / MUST NOT). If a requirement conflicts with a feature request, STOP and ask; never weaken a control to make code or tests pass.

- Full requirements: [docs/security-guidelines.md](./docs/security-guidelines.md)
- Summary for corpus, definition of done, and rules for coding agents: [docs/security-checklist.md](./docs/security-checklist.md)

## Repository layout

```
corpus/
├── backend/               FastAPI app, hexagonal architecture
│   ├── app/domain/        Records, accounts, medications, errors. Pure Python.
│   ├── app/application/   Use cases; ports/ holds the interfaces they depend on.
│   ├── app/adapters/      inbound: routers, schemas, security, wiring
│   │                      outbound: encryption, files, Postgres, Google, medications, agent
│   ├── app/graph/         Dotty graphs (JSON), cooked by adapters/outbound/agent
│   ├── scripts/           export_openapi.py, vercel_migrate.sh, try_investigation.py
│   └── tests/             unit (no I/O), api (HTTP), integration (Postgres)
├── frontend/              React, Vite, TypeScript, Tailwind v4 (Figma design)
│   ├── src/features/      One folder per feature: components, hooks, tests
│   ├── src/shared/        API client and generated types, i18n, theme, UI kit
│   └── openapi.json       Contract the TypeScript types are generated from
├── api/index.py           Vercel entrypoint for the backend
├── vercel.json            Build, function, routing and security headers
├── requirements.txt       Generated from backend/uv.lock, used by Vercel
└── docs/                  MkDocs site
```

## Hexagonal architecture rules

These are hard rules, not suggestions.

1. **Dependency direction points inward.** `adapters` depend on `application`, and `application` depends on `domain`. Nothing in `domain` or `application` imports FastAPI, SQLAlchemy, httpx, or any other infrastructure library.
2. **Ports are defined by the application.** Each outbound need is a `Protocol` in `application/ports/`. Outbound adapters implement it; they never leak their types into use cases.
3. **Use cases take and return domain objects or plain DTOs.** Never pass FastAPI `Request`, ORM models, or HTTP schemas into the application layer.
4. **Map at the boundary.** Inbound adapters convert HTTP schemas to commands and domain results back to responses. Outbound adapters convert ORM rows or API payloads to domain entities.
5. **Wiring happens in one place.** `main.py` (or a `dependencies` module it imports) constructs adapters and injects them into use cases. Routers get use cases through FastAPI `Depends`, not by instantiating adapters.
6. **Domain stays pure.** Domain code is deterministic and side-effect free where possible. Time, IDs, and randomness are injected.

When adding a feature, the order is usually: domain model → port (if I/O is needed) → use case → outbound adapter → inbound router → tests at each layer.

## Architecture rules

1. Dependencies point inward: `adapters` → `application` → `domain`. No FastAPI, SQLAlchemy or httpx outside `adapters`.
2. Each outbound need is a `Protocol` in `application/ports/`.
3. Wiring happens in `adapters/inbound/dependencies.py` only.
4. Time, ids and randomness are injected (`Clock`, `Secrets`).
5. Health records go through `EncryptedHealthRepository`. A store only sees ids and ciphertext: never add a readable health column, not even a kind or a date.
6. `identity` and `health` tables never reference each other.

When adding a feature: domain → port → use case → outbound adapter → router → tests at each layer.

## Conventions

- Python 3.14 (Dotty needs it), `uv`, `ruff`, `mypy`. Type hints and docstrings on public functions. Imports grouped under `# system imports`, `# third-party imports`, `# local imports`.
- Queries use SQLAlchemy Core with bound parameters. Migrations are numbered SQL files, additive, never edited once applied.
- Routes: response model, explicit status code, `extra="forbid"` on inputs. Anything outside `routers/public.py` needs a session and a CSRF token; anything in `routers/admin.py` also needs an admin.
- Errors are stable codes. Every code a user can meet has a text in `errors` of every locale file.
- Frontend: no hard-coded user-facing text, no `fetch` outside `shared/api/`, no health data in URLs or browser storage.
- When a consent text changes, bump `CONSENT_TEXT_VERSION` in both the backend and `features/consent/version.ts`.

## Commands

```bash
# Backend
cd backend && uv sync
cd backend && uv run uvicorn app.main:app --reload
cd backend && uv run pytest          # add TEST_DATABASE_URL=... for the Postgres tests
cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app
cd backend && uv run python -m app.adapters.outbound.postgres.migrate   # needs DATABASE_URL

# Try an investigation on made-up data (local Postgres, billed by OpenRouter)
cd backend && uv run --env-file .env python -m scripts.try_investigation

# After changing a route or a schema
cd backend && uv run python scripts/export_openapi.py ../frontend/openapi.json
cd frontend && npm run gen:api

# After changing backend dependencies
cd backend && uv export --no-dev --no-hashes --no-emit-project --frozen -o ../requirements.txt

# Frontend
cd frontend && npm install && npm run dev
cd frontend && npm run test && npm run lint && npm run build
```

## Dev servers (agents)

One backend (port 8000) and one frontend (port 5173), never a second copy.

- Before starting one, check the port: `lsof -nP -iTCP:8000 -sTCP:LISTEN` (same for 5173).
- If it is taken, use the running server (both reload on code changes). Do not restart or kill it without asking.
- If it is free and you need it, start it on that port, never on another one, and stop it before ending your turn.


## Coding Rules

- Use 4 spaces for indentation. No tabs.
- Keep line length under 88 characters where possible.
- Use snake_case for functions and variables, PascalCase for classes.
- Docstring for all public functions and classes.
- Avoid wildcard imports.
- Use f-strings for string interpolation.
- Prefer list/dict comprehensions over map/filter when readability is better.
- Keep imports grouped: standard library, third-party, local.
- Avoid mutable default arguments.
- Use type hints consistently, including for return types.
- Avoid line breaks when it's not required.
- Keep functions short and focused; prefer composition over long monolithic functions.
- Do not reinvent the wheel; Use the existing functions as much as possible.
- Import modules must follow the grouping and ordering rules: standard library first, then third-party, then local imports. And be preceded by a comment indicating the group.
```
# system imports

# third-party imports

# local imports
```

## Resources

- [docs/security-guidelines.md](./docs/security-guidelines.md): full security requirements
- [docs/security-checklist.md](./docs/security-checklist.md): security summary, definition of done, agent rules
- [docs/health-agent.md](./docs/health-agent.md): health agent behavior
- [docs/investigations.md](./docs/investigations.md): symptom investigations, Dotty graphs, MCP server
- [docs/medications.md](./docs/medications.md): medication providers and connectors
- [docs/food-supplements.md](./docs/food-supplements.md): food supplements, label photos
- [docs/trackers.md](./docs/trackers.md): Garmin and wearable data
- [docs/documents.md](./docs/documents.md): documents, anonymizing, storage
- [docs/calendar.md](./docs/calendar.md): Google Calendar import and categories
- [docs/i18n.md](./docs/i18n.md): internationalization
