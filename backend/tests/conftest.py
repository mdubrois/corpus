"""Shared test setup. Environment is fixed here so tests never read backend/.env
values."""

# system imports
import base64
import os

os.environ.update(
    {
        "MASTER_KEYS": "1:" + base64.b64encode(b"k" * 32).decode(),
        "IDENTITY_INDEX_KEY": "test-index-key-" * 4,
        "SESSION_SECRET": "test-session-secret-" * 3,
        "APP_URL": "http://localhost:5173",
        "DATABASE_URL": "",
        "GOOGLE_CLIENT_ID": "",
        "GOOGLE_CLIENT_SECRET": "",
        "AUTH_ALLOWED_EMAILS": "",
        "AUTH_DEV_LOGIN": "true",
        "OPENROUTER_API_KEY": "",
        "VERCEL": "0",
        "VERCEL_URL": "",
        "VERCEL_BRANCH_URL": "",
    }
)
