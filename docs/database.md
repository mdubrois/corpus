# Database Schema

corpus uses one PostgreSQL database with four schemas, plus one table for the migration runner.

| Schema | Table | Holds |
| --- | --- | --- |
| `identity` | [`accounts`](#identityaccounts) | Who the user is, encrypted |
| `identity` | [`sessions`](#identitysessions) | Signed-in browsers |
| `identity` | [`consents`](#identityconsents) | History of consent decisions |
| `identity` | [`export_tickets`](#identityexport_tickets) | Pending export downloads |
| `health` | [`twins`](#healthtwins) | One digital twin per user, with its encrypted data key |
| `health` | [`records`](#healthrecords) | Every health record, encrypted |
| `health` | [`trackers`](#healthtrackers) | Tracker keys and sync state, encrypted |
| `health` | [`calendars`](#healthcalendars) | Calendar access and sync state, encrypted |
| `health` | [`document_chunks`](#healthdocument_chunks) | Parts of the text of documents, for the search, encrypted |
| `dotty` | [`cooks` and ten others](#dotty) | Graphs of the investigations, encrypted |
| `ops` | [`rate_limits`](#opsrate_limits) | Request counters |
| `public` | [`schema_migrations`](#publicschema_migrations) | Migrations already applied |

The schema is defined by the SQL files in `backend/app/adapters/outbound/postgres/migrations/`. `tables.py`, next to them, describes the same tables for queries only: it does not list constraints or indexes. This page reflects migration `0007_security_events`; update it with each new migration.

What a health record contains once decrypted is described in [Health data model](#health-data-model).

## Diagram

```mermaid
erDiagram
    "identity.accounts" ||--o{ "identity.sessions" : "account_id"
    "identity.accounts" ||--o{ "identity.consents" : "account_id"
    "identity.accounts" ||--o{ "identity.export_tickets" : "account_id"
    "identity.accounts" ||--o{ "identity.ai_usage" : "account_id"
    "identity.accounts" |o--o{ "identity.security_events" : "account_id"
    "health.twins" ||--o{ "health.records" : "twin_id"
    "health.twins" ||--o| "health.trackers" : "twin_id"
    "health.twins" ||--o| "health.calendars" : "twin_id"
    "health.twins" ||--o{ "health.document_chunks" : "twin_id"
    "health.records" ||--o{ "health.document_chunks" : "document_id"

    "identity.accounts" {
        uuid id PK
        bytea subject_hash UK
        integer key_version
        bytea sealed
    }
    "identity.sessions" {
        bytea token_hash PK
        uuid account_id FK
        timestamptz signed_in_at
        timestamptz last_seen_at
        timestamptz expires_at
    }
    "identity.consents" {
        bigint id PK
        uuid account_id FK
        text purpose
        boolean granted
        text text_version
        timestamptz recorded_at
    }
    "identity.export_tickets" {
        bytea ticket_hash PK
        uuid account_id FK
        timestamptz expires_at
    }
    "identity.ai_usage" {
        uuid account_id PK
        date month PK
        bigint input_tokens
        bigint output_tokens
    }
    "identity.security_events" {
        uuid id PK
        bigint position
        uuid account_id FK
        date month
        bytea once UK
        integer key_version
        bytea sealed
    }
    "health.twins" {
        uuid id PK
        integer key_version
        bytea wrapped_key
    }
    "health.records" {
        uuid id PK
        uuid twin_id FK
        bytea blob
    }
    "health.trackers" {
        uuid twin_id PK, FK
        bytea blob
    }
    "health.calendars" {
        uuid twin_id PK, FK
        bytea blob
    }
    "ops.rate_limits" {
        bytea key PK
        integer window_seconds PK
        timestamptz window_start PK
        integer hits
    }
    "public.schema_migrations" {
        text version PK
        timestamptz applied_at
    }
```

There is deliberately no foreign key between `identity` and `health`. The only link is the twin id, encrypted inside `identity.accounts.sealed`, so the database alone cannot tell whose health data is whose.

## Identity

### `identity.accounts`

One row per user.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `UUID` | Primary key | Random account id (UUID v4) |
| `subject_hash` | `BYTEA` | Not null, unique | Keyed hash of the Google subject, to find the account at sign-in |
| `key_version` | `INTEGER` | Not null | Version of the master key that encrypted `sealed` |
| `sealed` | `BYTEA` | Not null | Encrypted JSON, see below |

`sealed` contains `name`, `email`, `twin_id`, `is_dev`, `picture_url`, `language`, `body_model` (`female` or `male`, the figure shown on the body map), `unit_system` (`metric` or `imperial`, for display only) and `birth_date` (ISO date or null; a direct identifier, so it is neither exported with health data nor sent to the AI). It also contains `calendar_address`, the address of the connected [calendar](calendar.md) or null, set by an import. The language, body model, units and birth date are chosen in the settings and saved with `PUT /preferences`; a missing value in an older record reads as the default. For the [AI](health-agent.md#the-key-of-each-user), it has `currency` (`EUR` or `USD`), `ai_key` (the OpenRouter key, or null) and `ai_limit` (`amount` and `currency`, or null). `created_at` and `last_sign_in_at` are shown to the [admins](deployment.md#admins), and missing in accounts not used since they exist.

### `identity.sessions`

One row per signed-in browser. The token itself is only in the user's cookie.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `token_hash` | `BYTEA` | Primary key | Keyed hash of the session token |
| `account_id` | `UUID` | Not null, references `identity.accounts (id)`, on delete cascade | Owner |
| `signed_in_at` | `TIMESTAMPTZ` | Not null | Sign-in time; sensitive actions need a recent one |
| `last_seen_at` | `TIMESTAMPTZ` | Not null | Last activity, refreshed at most once a minute; a session ends after one hour without any |
| `expires_at` | `TIMESTAMPTZ` | Not null | 12 hours after sign-in |

Indexes: `sessions_account` on `account_id`, `sessions_expiry` on `expires_at`.

Signing out deletes the row. Expired rows are purged at the next sign-in, by any user.

### `identity.consents`

A history: each decision adds a row and none is updated. The latest row for a purpose is the one that counts, and only if it was granted for the current consent text.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `BIGINT` | Primary key, generated always as identity | Gives the order of decisions |
| `account_id` | `UUID` | Not null, references `identity.accounts (id)`, on delete cascade | Who decided |
| `purpose` | `TEXT` | Not null | `health_storage` or `ai_analysis`; checked by the app, not by the database |
| `granted` | `BOOLEAN` | Not null | Given (`true`) or refused / withdrawn (`false`) |
| `text_version` | `TEXT` | Not null | Version of the text shown, e.g. `2026-12-22` |
| `recorded_at` | `TIMESTAMPTZ` | Not null | When the decision was made |

Index: `consents_account` on `account_id`.

### `identity.export_tickets`

One row per export link not used yet.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `ticket_hash` | `BYTEA` | Primary key | Keyed hash of the ticket |
| `account_id` | `UUID` | Not null, references `identity.accounts (id)`, on delete cascade | The only account that can use it |
| `expires_at` | `TIMESTAMPTZ` | Not null | 5 minutes after the request |

Downloading deletes the row, which makes the link single-use. Expired rows are purged with the expired sessions.

### `identity.ai_usage`

Tokens used by the AI, one row per account and month. The price is not here: OpenRouter tells it.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `account_id` | `UUID` | Primary key with `month`, references `identity.accounts (id)`, on delete cascade | Whose key was used |
| `month` | `DATE` | Primary key with `account_id` | First day of the month, in UTC |
| `input_tokens` | `BIGINT` | Not null | Sent to the models |
| `output_tokens` | `BIGINT` | Not null | Written by the models |

Rows are readable, because totals of a month say nothing of someone's health. Those of past months are purged with the expired sessions.

### `identity.security_events`

What happened on each account, to understand an intrusion. The owner sees it in the settings, and the admins in the Admin page.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `UUID` | Primary key | Random |
| `position` | `BIGINT` | Generated | Order of arrival |
| `account_id` | `UUID` | References `identity.accounts (id)`, on delete cascade | Owner. Null for the deletion of an account, which does not say whose it was |
| `month` | `DATE` | Not null | First day of the month, in UTC, to delete old events |
| `once` | `BYTEA` | Unique | Keyed hash of the session and the kind, for events kept once per session |
| `key_version` | `INTEGER` | Not null | Master key that encrypts `sealed` |
| `sealed` | `BYTEA` | Not null | JSON with `kind`, `at`, `ip` and `device` |

The time is encrypted because, compared with files or records, it could tell whose they are. A trigger refuses every update except a rotation of the master key. It protects from mistakes, not from someone who owns the database. Events are kept for 12 months at most, and purged with the expired sessions.

## Health

### `health.twins`

One row per digital twin, created when the user consents to health storage.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `UUID` | Primary key | Random pseudonymous id (UUID v4) |
| `key_version` | `INTEGER` | Not null | Version of the master key that encrypted `wrapped_key` |
| `wrapped_key` | `BYTEA` | Not null | The twin's own data key, encrypted by the master key |

### `health.records`

One row per health record, whatever its kind.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `UUID` | Primary key | Random record id (UUID v4) |
| `twin_id` | `UUID` | Not null, references `health.twins (id)`, on delete cascade | The twin it belongs to |
| `blob` | `BYTEA` | Not null | The whole record, encrypted with the twin's data key |

Index: `records_twin` on `twin_id`.

The kind and the date of a record are inside `blob`, so SQL cannot filter or sort on them: the backend decrypts the twin's records and does it in memory. A twin is limited to 5,000 records. Never add a readable health column to this table.

Once decrypted, `blob` is JSON with `id`, `data`, `created_at`, `updated_at`, `created_by` and `updated_by`. The fields of `data` depend on its `kind`: see [Health data model](#health-data-model).

### `health.trackers`

At most one row per twin, for all its trackers.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `twin_id` | `UUID` | Primary key, references `health.twins (id)`, on delete cascade | The twin it belongs to |
| `blob` | `BYTEA` | Not null | The connections, encrypted with the twin's data key |

Once decrypted, `blob` is JSON with, for each source, `api_key`, `synced_through` (last day imported), `last_synced_at` and `import_version` (which kinds of data were imported). For Oura and Withings, `api_key` holds the refresh token, and there are also `user_id` (the person there), `confirmed`, `last_weighing` (until the user confirms) and `skipped`. There is deliberately no readable date: compared with `identity.sessions`, it could tell which account owns the twin.

A sync replaces `blob` only if it is still the one it read, in the same transaction as the imported records. This is what prevents two imports at once, without a lock.

### `health.calendars`

At most one row per twin. Same columns and same rules as [`health.trackers`](#healthtrackers).

Once decrypted, `blob` is `null` after a disconnection, or JSON with `refresh_token`, `last_synced_at` and `ignored` (keyed hashes of the titles that are not about health or a trip). See [Google Calendar](calendar.md).

### `health.document_chunks`

Parts of the text read in a document, with what the [search](documents.md#finding-a-document) needs. Defined in `0004`.

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | Primary key | Random id |
| `twin_id` | `UUID` | Not null, references `health.twins (id)`, on delete cascade | The twin it belongs to |
| `document_id` | `UUID` | Not null, references `health.records (id)`, on delete cascade | The document it comes from |
| `blob` | `BYTEA` | Not null | The chunk, encrypted with the twin's data key |

## Dotty

The tables of [Dotty](https://github.com/mdubrois/dotty), which holds the graph of each [investigation](investigations.md#storage). The app only reads and writes them through Dotty, except to erase them and to measure their size.

`dotty.cooks` has one row per investigation:

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | Primary key | The id of the investigation in `health.records` |
| `owner` | `TEXT` | Index | The twin id. No foreign key: Dotty owns this table |
| `revision` | `BIGINT` | Not null | Counts the changes |
| `lease_token`, `lease_expires_at` | `UUID`, `TIMESTAMPTZ` | | Set while it is being cooked, so that only one process does |
| `graph` | `BYTEA` | Not null | The graph, encrypted |

`records`, `cache`, `started`, `insertions`, `logs`, `messages`, `large_values`, `runs` and `events` hold its content, encrypted, and go with it (cascade). `schema_version` holds one number.

## Operations

### `ops.rate_limits`

One row per caller, window length and window start. The primary key covers all three.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `key` | `BYTEA` | Primary key (1 of 3) | Keyed hash of the limited action with an IP address or account id |
| `window_seconds` | `INTEGER` | Primary key (2 of 3) | Length of the window |
| `window_start` | `TIMESTAMPTZ` | Primary key (3 of 3) | Start of the window |
| `hits` | `INTEGER` | Not null | Requests counted in the window |

Index: `rate_limits_start` on `window_start`.

Windows that started more than two days ago are deleted when a new one opens.

### `public.schema_migrations`

Created by the migration runner (`migrate.py`), not by a migration file. It has no explicit schema, so it goes to the default one, normally `public`.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `version` | `TEXT` | Primary key | File name without `.sql`, e.g. `0001_identity_and_health` |
| `applied_at` | `TIMESTAMPTZ` | Not null, default `now()` | When it was applied |

## Encrypted and hashed columns

| Columns | Protection | Key |
| --- | --- | --- |
| `accounts.sealed`, `twins.wrapped_key` | AES-256-GCM | Derived from the master key, a different one for each column |
| `records.blob`, `trackers.blob`, `calendars.blob` | AES-256-GCM | The twin's data key |
| `document_chunks.blob` | AES-256-GCM | The twin's data key |
| `graph` and `data` in the schema `dotty` | AES-256-GCM, by Dotty | Derived from the twin's data key |
| `accounts.subject_hash` | HMAC-SHA-256 | Identity index key |
| `security_events.sealed` | AES-256-GCM | Master key |
| `sessions.token_hash`, `export_tickets.ticket_hash`, `security_events.once`, `rate_limits.key` | HMAC-SHA-256 | Session secret |

- Encrypted values are stored as a 12-byte random nonce followed by the ciphertext and its authentication tag.
- Each one is bound to its row id (and to the twin id for records), so a value copied to another row does not decrypt.
- Rotating the master key rewrites `accounts.sealed`, `security_events.sealed` and `twins.wrapped_key` only. Records stay as they are, because their data keys do not change.

## Erasure

Deleting an account takes two steps, health data first:

1. Delete the `health.twins` row. Its records, tracker and calendar connections go with it (cascade), and so does the only copy of their key in the live database. The rows of `dotty.cooks` of this owner are deleted in the same transaction.
2. Delete the `identity.accounts` row. Its sessions, consents, export tickets, counts of tokens and security events go with it (cascade).

Then one row is added to `identity.security_events`, without account, IP address nor device: an account was deleted.

`ops.rate_limits` is not linked to accounts: its rows expire on their own. See the [data inventory](data-inventory.md) for the purpose and retention of each field.

## Health data model

The digital twin holds these types of data. They are defined in `backend/app/domain/records.py`.

| Type | `kind` | Status |
| --- | --- | --- |
| Condition | `condition` | Implemented |
| Symptom | `symptom` | Implemented |
| Note | `note` | Implemented |
| Measurement | `measurement` | Implemented |
| Medication | `medication` | Implemented |
| Food supplement | `food_supplement` | Implemented |
| Activity (sport, yoga) | `activity` | Implemented, except hiding an imported one |
| Appointment | `appointment` | Implemented |
| Analysis | `analysis` | Implemented |
| Document | `document` | Implemented |
| Daily summary (Garmin) | `daily_summary` | Implemented, except hiding a day |
| Reading (Withings) | `reading` | Implemented |

!!! warning "Not implemented yet"
    `hidden` on daily summaries and activities, and `daily_summary_ids`. The API refuses these fields for now.

### Storage

Each item is one row of [`health.records`](#healthrecords), with all its fields and links encrypted in `blob`. There is no table per type and no link table: either would show in clear what kind of data a user has and how it is related. A new type or field needs no SQL migration.

Links are therefore not foreign keys. The backend checks them, see [Link rules](#link-rules).

### Common fields

Every item has these fields.

| Field | Type | Stored in | Description |
| --- | --- | --- | --- |
| `id` | UUID | Column `id`, and `blob` | Identifier of the item |
| `twin_id` | UUID | Column `twin_id` | The user identifier: the pseudonymous id of the owner |
| `created_at` | Timestamp with time zone | `blob` | When the item was created |
| `updated_at` | Timestamp with time zone | `blob` | When it was last changed; equals `created_at` at first |
| `created_by` | Text | `blob` | Who created it: the owner's `twin_id`, `agent`, or the source of imported data (`garmin`, `oura`, `withings`, `google_calendar`) |
| `updated_by` | Text | `blob` | Who last changed it, same values |

The server sets all six; a request that contains one is rejected. The API returns `id`, `created_at` and `updated_at`; the authors are only in the database and in the export.

`twin_id` is used instead of the account id because health data must never point to an identity. The server goes from the signed-in account to its twin, then to its records. The other direction, from a record to a person, is not possible from the database.

### Relationships

Each arrow goes from the item that holds the link to the item it refers to.

```mermaid
flowchart LR
    analysis --> condition
    analysis --> symptom
    analysis --> measurement
    analysis --> daily_summary
    analysis --> medication
    analysis --> food_supplement
    analysis --> activity
    analysis --> appointment
    analysis <--> note
    investigation --> symptom
    investigation --> condition
    investigation --> appointment
    note --> condition
    note --> medication
    note --> food_supplement
    note --> appointment
    note --> activity
    symptom --> condition
    symptom --> activity
    medication --> condition
    appointment --> condition
    document --> appointment
    document --> condition
```

### Fields by type

"Required" means a value must be given. A `description` can always be left empty, and a list of links too. A name typed by the user has at most 200 characters, a description 2,000. Dates without a time are `date`; moments are `timestamp` with time zone. Only an appointment, or the end of a condition or a treatment, can be in the future.

#### Condition

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `name` | Text | Yes | |
| `description` | Text | No | |
| `start_date` | Date | Yes | |
| `end_date` | Date | No | Empty while it is ongoing |
| `zone` | Body zone | No | Part of the body it is about |
| `pin` | Position and normal | No | Exact spot on the 3D body; needs a `zone` |

#### Symptom

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `name` | Text | Yes | |
| `description` | Text | No | |
| `date_time` | Timestamp | Yes | |
| `severity` | Integer, 0 to 10 | Yes | |
| `condition_ids` | List of conditions | List | |
| `activity_ids` | List of activities | List | Typed or imported ones |
| `zone`, `pin` | As today | As today | Kept: the body view needs them |

#### Note

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `name` | Text | Yes | |
| `description` | Text | No | |
| `date_time` | Timestamp | Yes | |
| `zone` | Body zone | No | Part of the body it is about |
| `pin` | Position and normal | No | Exact spot on the 3D body; needs a `zone` |
| `condition_ids` | List of conditions | List | |
| `activity_ids` | List of activities | List | |
| `medication_ids` | List of medications | List | |
| `food_supplement_ids` | List of food supplements | List | |
| `analysis_ids` | List of analyses | List | Analyses the note is about |
| `appointment_ids` | List of appointments | List | |

#### Measurement

A single value typed by the user, such as a temperature. Tracker data goes to the [daily summary](#daily-summary), and results that come with a report are a [document](#document) linked to an appointment. Charts can combine measurements and daily summaries.

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `name` | Text | Yes | |
| `description` | Text | No | |
| `value` | Number | Yes | |
| `unit` | Text | Yes | E.g. `°C`, `kg`; set by the server for a known metric. Always metric: a height is in `cm`, and the frontend converts it to inches if the user chose so |
| `date_time` | Timestamp | Yes | |
| `metric` | As today | No | Kept for known metrics: charts and value limits need a stable code, not a free name |

#### Daily summary

One day of tracker data from one source, imported by the backend (see [Trackers](trackers.md)). Garmin and Oura give some. It has no `name` or `description`: the date and the source identify it.

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `date` | Date | Yes | The user's local day, as given by the source |
| `source` | Text | Yes | `garmin` or `oura` |
| `person_ref` | Text | No | For Oura: same as in a [reading](#reading). Left out of the API and of exports |
| `hidden` | Boolean | Yes | `false` at first, `true` once the user hides the day |

Then one optional section per metric. A section or a value that the source does not provide is left out, never set to zero.

| Section | Values | Garmin field |
| --- | --- | --- |
| `steps` | `count`, `distance_m` | `movement.steps` |
| `floors` | `ascended`, `descended` | `movement.floorsAscended`, `movement.floorsDescended` |
| `calories` | `resting_kcal`, `active_kcal` | `calories` |
| `heart_rate` | `min_bpm`, `max_bpm`, `resting_bpm` | `heartRate` |
| `intensity_minutes` | `moderate`, `vigorous` | `intensityMinutes` |
| `stress` | `average`, `max` | `stress` |
| `body_battery` | `min`, `max`, `charged`, `drained` | `bodyBattery` |
| `respiration` | `average`, `min`, `max` (breaths per minute) | `respiration` |
| `spo2` | `average_pct`, `min_pct` | `pulseOx` |
| `sleep` | `start_time`, `end_time`, `duration_s` (asleep), `deep_s`, `light_s`, `rem_s`, `awake_s`, `awake_count`, `nap_s`, `score` (0 to 100): the night that ended on that day | Sleep summaries: `sleepStartTimestampGMT`, `sleepTimeSeconds`, `deepSleepSeconds`, `sleepScores.overall`… |
| `weight` | `weight_kg`, last weighing of the day | Weight range: `dailyWeightSummaries[].latestWeight.weight`, in grams |

Only from [Oura](trackers.md#oura-connector), which also fills `steps`, `calories`, `heart_rate`, `intensity_minutes`, `respiration`, `spo2` and `sleep`:

| Section | Values |
| --- | --- |
| `sleep` | Also `efficiency_pct`, `latency_s`, `average_heart_rate_bpm`, `average_hrv_ms`, `restless_periods` |
| `stress` | Also `high_s`, `recovery_s`, `level` |
| `spo2` | Also `breathing_disturbance_index` |
| `bedtime` | `advice`, `earliest_s`, `latest_s` (from midnight, negative if before) |
| `readiness` | `score`, `temperature_deviation_c`, `temperature_trend_c` |
| `resilience` | `level` |
| `movement` | `score`, `sedentary_s` |
| `cardio` | `vo2_max`, `vascular_age`, `pulse_wave_velocity_mps` |
| `profile` | `age`, `height_cm`, `weight_kg`, `biological_sex`, as declared at the source |
| `tags` | List of `name`, `code`, `comment`, `start_time`, `end_time` |
| `rest_mode` | `true` during a rest mode period |

Example with made-up values:

```json
{
  "kind": "daily_summary",
  "date": "2026-01-15",
  "source": "garmin",
  "hidden": false,
  "steps": { "count": 8000, "distance_m": 6100 },
  "heart_rate": { "min_bpm": 50, "max_bpm": 140, "resting_bpm": 55 },
  "stress": { "average": 30, "max": 80 }
}
```

- **One record per date and source.** Importing a day again updates its record, because values change until the day ends. The backend finds it after decrypting the records, so an import is saved only if no other one was saved in the meantime (see [`health.trackers`](#healthtrackers)).
- **Our names and units, not those of the source**, so that another source can fill the same sections. Each section has its own validated schema. Adding one, such as HRV, needs no SQL migration.
- **Do not assume that `resting_bpm` is at least `min_bpm`**: Garmin computes them differently.
- **Never store** the raw Garmin answer, nor its profile id, device ids, feedback codes or algorithm versions.
- **Summaries only.** Minute-by-minute values would make every read slower. If they are needed later, they go in a separate record, loaded only when a day is opened.
- **Read-only for the user**, who cannot delete a day. Hiding a day and showing it again is planned.
- **Planned: a hidden day keeps its record and its values.** It is left out of charts, the timeline and what the agent receives, and imports skip it, so it does not come back. It stays in the export, with its flag, and is erased with the account. The app must say "hide", not "delete", because the data is kept.
- **The first import covers the last year**, about 365 records.

#### Reading

What a device measured at once, imported from [Withings](trackers.md#withings-connector): a weighing with the body composition, a blood pressure, a temperature. Read-only.

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `date_time` | Date and time | Yes | When it was measured |
| `day` | Date | Yes | The user's local day, to compare with other sources |
| `source` | Text | Yes | `withings` |
| `source_ref` | Text | Yes | Keyed hash of the id in the source, to recognise it at the next import |
| `person_ref` | Text | Yes | Keyed hash of the person in the source, so that two people never mix. Left out of the API and of exports |
| `values` | Value by metric | Yes | In the units of `METRIC_UNITS` |

**Never store** the ids of the devices, nor the raw answer.

#### Medication

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `name` | Text | Yes | |
| `description` | Text | No | |
| `start_date` | Date | Yes | |
| `end_date` | Date | No | Empty while it is being taken |
| `posology` | Text | No | |
| `condition_ids` | List of conditions | List | |
| `medication_id`, `source`, `country`, `ingredients` | As today | As today | Kept: snapshot of the [medication reference](medications.md). `medication_id` is the reference code, not a link to an item |

#### Document

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `name` | Text | Yes | |
| `description` | Text | No | |
| `mime_type` | Text | Yes | `image/jpeg`, `image/png` or `application/pdf`, checked against the content |
| `sizes` | List of integers | Yes | Bytes of each file; several for an image sequence |
| `appointment_ids` | List of appointments | List | |
| `condition_ids` | List of conditions | List | |
| `file_id` | UUID | Set by the server | Random name of the content in the file storage. Never returned nor exported |
| `ready` | Boolean | Set by the server | `false` until all the content has arrived; the document is then not listed |
| `text` | Text | Set by the server | What the AI read in the content, to [search it](documents.md#reading-the-text). Null until read, empty for the images of a disc, which are not read. Never returned by the API; in the export |
| `indexed_with` | Text | Set by the server | Embedding model of the chunks of the text, for the [search](documents.md#finding-a-document). Empty: not indexed |
| `text_partial` | Boolean | Set by the server | Part of the content could not be read |

The chunks of the text and their vectors are in [`health.document_chunks`](documents.md#storage-of-the-vectors), encrypted.

The record describes the content; it does not contain it. The content, anonymised in the browser, goes to the file storage, encrypted with the twin's data key: see [Documents](documents.md). Its date is `created_at`.

The links are on the document, not on the appointment: an appointment imported from Google Calendar can so have documents although it is read-only.

#### Food supplement

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `name` | Text | Yes | |
| `description` | Text | No | |
| `start_date` | Date | Yes | |
| `end_date` | Date | No | Empty while it is being taken |
| `posology` | Text | No | Dosage |
| `supplement_id` | Text | Yes | Code in the [reference](food-supplements.md), such as `fr-complalim:175300`; `manual` if typed or read on a photo |
| `source` | Text | Yes | `fr-complalim` or `manual` |
| `country` | Text | No | Of the source |
| `brand` | Text | No | |
| `ingredients` | List of texts | No | With their quantities when known. At most 100 |
| `nutrients` | List of texts | No | Vitamins and minerals, such as `Magnésium (300 mg)`. At most 100. The user can change them, even with a source |

With a source, the name, the brand and the ingredients are a snapshot of the reference. Entries saved before these fields are read as `manual`.

#### Activity

One sport or wellness session, typed by the user or imported from Garmin or Oura. One record per session, so a day can have several.

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `name` | Text | Yes | For an import, empty until the user writes one: the app shows the sport, in the current language, then `source_title`, as in `Running - Village Morning run` |
| `description` | Text | No | Empty for an import, until the user writes one |
| `sport` | Text | Yes | Our own code: `running`, `cycling`, `open_water_swimming`, `yoga`, `racket_sports`… or `other` |
| `start_time` | Timestamp | Yes | With the local offset, to know the user's day |
| `end_time` | Timestamp | Yes | |
| `source` | Text | No | `garmin`; empty if typed by the user |
| `source_ref` | Text | No | Keyed hash of the Garmin activity id, to recognise the activity at the next import |
| `source_title` | Text | No | Garmin's `activityName`, without the words of the user's name. It often starts with a place, so the health agent does not get it |
| `source_url` | Text | No | Page of the activity on Garmin, which can be public. Not given to the health agent, and left out of exports |
| `hidden` | Boolean | Yes | Same rules as a hidden [daily summary](#daily-summary); for imported activities only |

Then the metrics, all optional. One that the source does not provide is left out, never set to zero.

| Metric | Unit | Garmin field |
| --- | --- | --- |
| `duration_s` | Seconds, pauses excluded | `duration` |
| `distance_m` (can also be typed) | Metres | `distance` |
| `average_speed_mps`, `max_speed_mps` | Metres per second; the app shows km/h or a pace | `averageSpeed`, `maxSpeed` |
| `elevation_gain_m` | Metres | `elevationGain` |
| `calories_kcal` (can also be typed) | Kilocalories | `calories` |
| `average_heart_rate_bpm`, `max_heart_rate_bpm` | Beats per minute | `averageHR`, `maxHR` |
| `heart_rate_zones_s` | Seconds in each of the five zones | `hrTimeInZone_1` to `hrTimeInZone_5` |
| `vo2_max` | ml/kg/min | `vO2MaxValue` |
| `aerobic_effect`, `anaerobic_effect` | Garmin score, 0 to 5 | `aerobicTrainingEffect`, `anaerobicTrainingEffect` |
| `training_load` | Garmin score | `activityTrainingLoad` |
| `moderate_minutes`, `vigorous_minutes` | Minutes | `moderateIntensityMinutes`, `vigorousIntensityMinutes` |
| `body_battery_change` | Points, often negative | `differenceBodyBattery` |

- **Import by day.** Importing a day again adds its new activities and updates the metrics of the known ones, matched by `source` and `source_ref`. It never overwrites the `name` or `description`, which belong to the user: they are all that the user can change. An activity deleted in Garmin stays here.
- **Metrics depend on the sport.** In the Garmin sample, only the run has a VO2 max, and the open water swim has no elevation.
- **Do not add activities to the daily summary:** its steps, calories and intensity minutes are expected to include them already.
- **Never store** the owner's name, pictures or ids, GPS positions, or the place fields of Garmin.
- **Left out as too detailed:** laps and splits, power, cadence, stride and stroke details, temperature.

#### Appointment

A visit to a health professional or a medical test, past or upcoming. The report and the images of a test are [documents](#document). Typed by the user, or imported from [Google Calendar](calendar.md), trips included.

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `name` | Text | Yes | |
| `description` | Text | No | |
| `date_time` | Timestamp | Yes | When it takes place. May be in the future, unlike the dates of today's records, which the backend refuses |
| `condition_ids` | List of conditions | List | |
| `hidden` | Boolean | Yes | `false` at first. A hidden appointment is left out of lists unless asked for |
| `all_day` | Boolean | Yes | Only the day counts; `date_time` is then noon UTC on that day |
| `category` | Text | No | `doctor`, `physiotherapist`, `blood_test`, `mri`, `ct_scan`, `travel`… Chosen by the user, or by the AI for imports |
| `category_edited` | Boolean | Yes | The user corrected the category of an import: the next ones keep it |
| `source` | Text | No | `google_calendar`; empty if typed by the user |
| `source_ref` | Text | No | Google event id, to recognise the event at the next import and link to it |
| `location` | Text | No | From the calendar, for imports only; 300 characters at most |

#### Analysis

An answer of the [health agent](health-agent.md). Its links are the data it relied on, filled in from the sources cited by its findings.

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `name` | Text | No | Title given by the agent; empty for a sample |
| `description` | Text | No | |
| `date_time` | Timestamp | Yes | |
| `condition_id` | Condition | No | Set when the findings cite exactly one condition |
| `symptom_ids` | List of symptoms | List | |
| `measurement_ids` | List of measurements | List | |
| `daily_summary_ids` | List of daily summaries | List | The days the analysis used |
| `appointment_ids` | List of appointments | List | |
| `medication_ids` | List of medications | List | |
| `food_supplement_ids` | List of food supplements | List | |
| `note_ids` | List of notes | List | Notes the analysis used; independent of `analysis_ids` on a note |
| `activity_ids` | List of activities | List | |
| `findings`, `questions`, `urgent`, `urgent_reason`, `model`, `is_sample` | As today | As today | Kept: the agent must explain, cite, state uncertainty and flag urgency |

#### Investigation

A discussion with the health agent about a symptom, a condition or an appointment: see [Investigations](investigations.md). The agent writes it. It is left out of lists of entries unless asked for by kind.

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `name` | Text | Yes | That of the entry when it started |
| `about` | Text | Yes | `symptom`, `condition` or `appointment` |
| `date_time` | Timestamp | Yes | When it started |
| `symptom_ids`, `condition_ids`, `appointment_ids` | Lists | List | One id in one of the three, or none once this entry is deleted |
| `model` | Text | Yes | |
| `turns` | List of turns | List | Id, id of the parent turn, question or option, reasoning steps with what they read, answer (empty until answered), options with their evidence, urgency, `merged_id` (first turn of the branch set aside, for a merge) |

### Link rules

- A link must point to an existing item of the right type in the same twin. Otherwise the request gets the same 404 (`linked_item_not_found`) whether the item is missing, is of another type or belongs to someone else.
- A link is stored on one side only. The other side ("all symptoms of this condition") is found in memory, once the records are decrypted.
- Deleting an item removes its id from the links of other items, in one transaction. No link is required, so any item can be deleted, except a daily summary, an imported activity or an imported appointment, which is hidden instead. Their real deletion is global only: it comes with the account.
- A link that a record already has is not checked again when the record is changed.
- Symptoms, notes, medications, appointments and documents can have several conditions; an analysis has one at most. Records written when they all had a single `condition_id` are converted to `condition_ids` when they are read, and saved in the new form at their next change.
- Records of the former kind `medical_test` are converted to appointments of the same category when they are read, and links to them too.
- Lists hold at most 50 links, and an end cannot be before its start.

### Health agent

The agent receives the entries of the last 90 days, plus the conditions, medications and food supplements that were still going on during that time, up to 300 entries. Appointments (medical tests included), documents, everything imported from Garmin, Oura or Withings and earlier analyses are not sent. An [investigation](investigations.md) reads more. Ids and links are replaced with short references, dates have no time, and authors are left out.

### To do with trackers

- **Consent:** the current text covers what the user types, documents, and Garmin daily summaries, sleep, weight and activities, Oura days, workouts and sessions, and Withings measurements. Update it, and `CONSENT_TEXT_VERSION`, before storing other tracker data, or sending documents or tracker data for a one-off analysis.
- **Limit of 5,000 records per twin:** daily summaries add 365 records a year per source, plus one per activity and per Withings reading. Raise the limit if long histories are imported.

### To decide

**Who is `created_by` once a twin is shared with a doctor or coach?** It must be a pseudonymous id, never their account id or name. To settle when sharing is built.
