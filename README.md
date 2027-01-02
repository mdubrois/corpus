# corpus

Corpus is an health assistant that helps you manage your health data:
symptoms on a body view, measurements, medications and notes in one encrypted place,
with an optional AI agent that helps prepare medical appointments.

Corpus is not a medical device and does not replace professional advice.

## Features

| Feature | What you get |
| --- | --- |
| Sign-in | Google sign-in with an allowlist of accounts |
| 3D body | Liquid glass body to turn around: pin a symptom on the exact spot (289 zones based on the TA98 surface anatomy, down to each finger phalanx, pain from 0 to 10) |
| Timeline | Symptoms, medications, notes and other events: add, correct, delete, filter |
| Metrics | Resting heart rate, sleep and steps entered by hand, and charts of all your measurements |
| Trackers | Garmin, Oura and Withings: activities, sleep, heart, body composition, blood pressure and more, with your choice of source for each metric |
| Calendar | Appointments, medical tests and timeline events by month, week or 3 days; health appointments and trips imported from Google Calendar, sorted by Claude Haiku |
| Documents | Images, image sequences, PDF and imaging CDs (MRI, CT scan, X-ray, ultrasound), anonymised in the browser, linked to appointments and conditions, searchable by content |
| Medications | From the French public database, or typed by hand |
| Food supplements | From the French public database, from a photo of the label, or typed by hand |
| Health agent | Investigate a symptom, condition or appointment in a branching discussion, images of documents included, to prepare questions for your doctor |
| AI settings | Your own OpenRouter API key, the price and tokens of the month in euros or US dollars, and a monthly limit; the AI is off until you agree and save a key |
| Account security | Activity of your account with CSV export, and sign-out of all devices |
| Administration | For admins only: accounts, their storage and security events, and account deletion |
| Your data | Encrypted at rest, with full export and account erasure, self-service |
| Interface | English and French; light, Lirk and dark themes |

## Getting started

You need Python 3.14 with [uv](https://docs.astral.sh/uv/), Node.js 20.19+ and, for a persistent database, Docker.

```bash
cd backend && uv sync && cp .env.example .env    # then fill the three required keys
cd ../frontend && npm install
```

`backend/.env.example` gives the command that generates each key. Then, in two terminals:

```bash
cd backend && uv run uvicorn app.main:app --reload    # API, docs at /api/docs
cd frontend && npm run dev                            # http://localhost:5173
```

By default data stays in memory and you sign in with just a name. Use synthetic data only.

To keep data between restarts:

```bash
docker compose up -d
# in backend/.env: DATABASE_URL=postgresql://corpus:corpus@localhost:5433/corpus
cd backend && uv run --env-file .env python -m app.adapters.outbound.postgres.migrate
```

## New version

1. Edit `__version__` in `backend/app/__init__.py`, the only place that declares it.
2. Add its entry to `CHANGELOG.md`.

## Documentation

- [Development](docs/development.md): architecture, security design, tests
- [Deployment](docs/deployment.md): Vercel, Neon, Google, keys, rotation
- [Investigations](docs/investigations.md): from a symptom to questions for the doctor
- [Documents](docs/documents.md): anonymising, storage, limits
- [Data inventory](docs/data-inventory.md): what is stored, why, for how long
- [AGENTS.md](AGENTS.md): product description and rules
