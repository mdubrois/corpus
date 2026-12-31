#!/bin/sh
# Run by the Vercel build (see vercel.json): migrates a preview deployment's own
# database. Production is migrated by .github/workflows/migrate.yml.
set -eu

if [ "${VERCEL_ENV:-}" != "preview" ]; then
    echo "Not a preview deployment: skipping database migrations."
    exit 0
fi

cd "$(dirname "$0")/.."
# Keep the virtualenv out of the directory Vercel bundles.
UV_PROJECT_ENVIRONMENT="${TMPDIR:-/tmp}/corpus-migrate-venv" \
    uv run --frozen --no-dev --python 3.14 python -m app.adapters.outbound.postgres.migrate
