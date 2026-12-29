# corpus

A private digital twin for health data: symptoms on a body view, measurements, medications and notes in one encrypted place, with an optional AI agent that helps prepare medical appointments. The interface is in French; more languages can be added.

Corpus is not a medical device and does not replace professional advice.

## Features

| Available | Planned |
| --- | --- |
| Google sign-in with an allowlist of accounts | Documents read by the health agent, DICOM |
| 3D body in liquid glass: turn around it, pin a symptom on the exact spot (289 zones based on the TA98 surface anatomy, down to each finger phalanx, pain from 0 to 10) | Trackers other than Garmin and Withings |
| Metrics entered by hand: resting heart rate, sleep, steps | Sharing with a professional |
| Timeline: add, correct, delete, filter | Organs and finer anatomy on the 3D body |
| Appointments and medical tests: month calendar of past and upcoming ones | |
| Documents (images, image sequences, PDF), anonymised in the browser, linked to appointments and conditions, searchable by content | |
| Medications from the French public database, or typed by hand | Other countries and languages |
| Health agent (Claude), off until a key is set and the user agrees | |
| Health appointments and trips imported from Google Calendar, sorted by Claude Haiku | |
| Full export and account erasure, self-service | |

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

## Documentation

- [Development](docs/development.md): architecture, security design, tests
- [Deployment](docs/deployment.md): Vercel, Neon, Google, keys, rotation
- [Investigations](docs/investigations.md): from a symptom to questions for the doctor
- [Documents](docs/documents.md): anonymising, storage, limits
- [Data inventory](docs/data-inventory.md): what is stored, why, for how long
- [AGENTS.md](AGENTS.md): product description and rules
