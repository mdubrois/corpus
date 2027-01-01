# Deployment

corpus runs on Vercel: static files from `frontend/dist`, and one Python function (`api/index.py`) for `/api/*`, in Paris (`cdg1`). Data is in Postgres (Neon). Migrations run from GitHub Actions for Production and during the Vercel build for previews.

## 1. Database

1. In Vercel, **Storage → Create Database → Neon**, in an EU region. Connect it to the project.
2. Enable **preview branching**, so each preview has its own database. Never let previews share the production database.
3. `DATABASE_URL` must contain `sslmode=require`: the backend refuses to start without it.

For least privilege, create a role without schema rights and use it in the runtime `DATABASE_URL`. Keep the owner role for migrations only:

```sql
CREATE ROLE corpus_app LOGIN PASSWORD '...';
GRANT USAGE ON SCHEMA identity, health, ops TO corpus_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA identity, health, ops TO corpus_app;
```

Repeat the second `GRANT` after a migration that adds a table. For the schema `dotty`, migration `0005_dotty` gives these rights itself if the role `corpus_app` exists. If you create the role later or under another name, give them by hand:

```sql
GRANT USAGE ON SCHEMA dotty TO corpus_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA dotty TO corpus_app;
```

Without them, deleting an entry or an account fails.

### Documents

1. In Vercel, **Storage → Create Database → Blob**. Choose **Private** access and the Paris region (`cdg1`): neither can be changed later.
2. Connect it to the project. This sets `BLOB_READ_WRITE_TOKEN`. Use another store for Preview.

Without it, everything works except [documents](documents.md).

## 2. Google sign-in

1. In Google Cloud Console, **APIs & Services → Credentials → OAuth client ID → Web application**.
2. Add the **authorized redirect URIs** `https://<your domain>/api/auth/google/callback` and, for local use, `http://localhost:5173/api/auth/google/callback`.
3. Copy the client ID and the client secret.

Google accepts no wildcard, so sign-in works only on the addresses you list. Development sign-in is refused on Vercel, previews included: give previews a fixed alias and list it.

### Google Calendar

Needed only for the [calendar import](calendar.md), with the same OAuth client:

1. **APIs & Services → Library**: enable the **Google Calendar API**.
2. Add the redirect URIs `https://<your domain>/google-calendar` and `http://localhost:5173/google-calendar`.
3. On the OAuth consent screen, add the scope `https://www.googleapis.com/auth/calendar.events.owned.readonly`.

!!! warning "Testing status"
    While the consent screen is in "Testing", Google ends the calendar access after 7 days and the user has to give it again. Publishing the app removes this limit; Google may then ask to verify it.

### Withings

Needed only for the [Withings connector](trackers.md#withings-connector). In the [Withings dashboard](https://developer.withings.com/dashboard/), create an app for the Public API, with the callback URLs `https://<your domain>/withings` and `http://localhost:5173/withings`.

### Oura

Needed only for the [Oura connector](trackers.md#oura-connector). In [My Applications](https://cloud.ouraring.com/oauth/applications) at Oura, create an app with the redirect URIs `https://<your domain>/oura` and `http://localhost:5173/oura` (the whole address, path included: Oura answers `400 invalid_request` to any other), and the scopes `personal daily heartrate workout tag session spo2 stress heart_health`. Up to 10 users can connect before Oura has to approve the app.

## 3. Environment variables

In **Settings → Environment Variables**, with different values for Production and Preview. Mark every secret as **Sensitive**.

| Variable | Value |
| --- | --- |
| `APP_URL` | `https://<your domain>` |
| `DATABASE_URL` | From Neon (pooled) |
| `MASTER_KEYS` | `1:<base64 of 32 random bytes>` |
| `IDENTITY_INDEX_KEY` | Random, 48+ characters. Never change it |
| `SESSION_SECRET` | Random, 48+ characters |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | From step 2 |
| `WITHINGS_CLIENT_ID`, `WITHINGS_CLIENT_SECRET` | Optional. From the Withings app. Unset: Withings cannot be connected |
| `OURA_CLIENT_ID`, `OURA_CLIENT_SECRET` | Optional. From the Oura app. Unset: Oura cannot be connected |
| `AUTH_ALLOWED_EMAILS` | `you@example.com`. Empty: nobody can sign in |
| `AUTH_ADMIN_EMAILS` | Optional. Those of the addresses above that manage the site. Empty: nobody. Turn on 2-Step Verification on these Google accounts: see [Admins](#admins) |
| `BLOB_READ_WRITE_TOKEN` | Optional. From the private Blob store. Unset: no documents |
| `AI_MODEL` | Optional, `anthropic/claude-opus-5.6` by default. The health agent |
| `AI_DOCUMENT_MODEL` | Optional, `anthropic/claude-sonnet-5.6` by default. Reads the text of documents |
| `AI_CALENDAR_MODEL` | Optional, `anthropic/claude-haiku-5.5` by default. Sorts calendar events |
| `AI_SEARCH_MODEL` | Optional, `anthropic/claude-haiku-5.5` by default. Related words of a search |
| `AI_ANSWER_MODEL` | Optional, `anthropic/claude-haiku-5.5` by default. Answers a search of documents |
| `EMBEDDING_MODEL` | Optional, `mongodb/voyage-4-lite` by default. Search of documents |

The build of the frontend sees none of these variables (`env -i` in `vercel.json`), and npm runs no install script (`frontend/.npmrc`): a compromised package must not find the keys. A `VITE_*` variable would have to be added to that command.

There is no variable for the OpenRouter key: each user saves their own in the settings ([details](health-agent.md#the-key-of-each-user)).

`backend/.env.example` has the commands that generate the keys.

!!! danger "Keep an offline copy of `MASTER_KEYS` and `IDENTITY_INDEX_KEY`"
    Vercel does not show sensitive values again. Without `MASTER_KEYS`, every record is lost for good.

## 4. Migrations

In GitHub, **Settings → Environments → Production**, add the secret `DATABASE_URL` with the direct (unpooled value from `DATABASE_URL_UNPOOLED`) connection string of the owner role. Run **Actions → Migrate database** once. It then runs on every push to `main`.

## 5. Check

- `https://<your domain>/api/health` returns `{"status":"ok"}`.
- `https://<your domain>/api/docs` returns 404: the documentation is off in production.
- If documents are used: the function may run for 300 seconds (`maxDuration` in `vercel.json`), so that an export has time to include them.
- If the function does not start, its logs name the setting to fix.

## Rotating the master key

1. Add a version: `MASTER_KEYS=1:<old>;2:<new>`. Deploy. New data uses version 2.
2. Run `uv run python -m app.adapters.outbound.postgres.rewrap` from `backend/` with the production `DATABASE_URL` and `MASTER_KEYS`.
3. Remove version 1 and deploy. Keep the old key offline as long as backups need it.

To move the master key to a KMS, replace the `MasterKeys` class in `adapters/outbound/encryption.py`.

## Admins

The addresses of `AUTH_ADMIN_EMAILS`, separated by `;` or `,`, get an **Admin** page: every account with its storage, number of documents, creation date and last sign-in, and a button to delete it. A second tab, at `/admin?tab=security-events`, shows the security events of the accounts: what happened, when, from which IP address and device. They can be filtered by user, event and date, sorted by column, and exported as CSV. They must also be in `AUTH_ALLOWED_EMAILS`. The list is checked at every request, so a change applies as soon as it is deployed.

An admin sees totals, never the content of health data. Deleting an account needs a sign-in less than ten minutes old, and is in the security log (`account_deleted_by_admin`), as are the lists of the users (`admin_users_listed`) and of their events (`admin_events_opened`), and the exports of these (`admin_events_exported`, with a sign-in less than ten minutes old).

!!! warning "2-Step Verification is not checked by the app"
    MFA is mandatory for admins, but Google does not tell the app whether it was used. Turn it on in the Google account of each admin, or enforce it in Google Workspace.

## Removing access

Edit `AUTH_ALLOWED_EMAILS` and redeploy: the sessions of removed accounts stop working at their next request. Their data stays until it is erased, which an admin can do in the Admin page.
