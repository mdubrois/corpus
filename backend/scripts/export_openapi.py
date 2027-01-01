"""Write the OpenAPI schema to a file, for generating frontend types.

uv run python scripts/export_openapi.py ../frontend/openapi.json
"""

# system imports
import base64
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Importing app.main builds an app from the environment, so these placeholders must
# be set first. They override backend/.env; no real secret or service is needed.
os.environ.update(
    {
        "MASTER_KEYS": "1:" + base64.b64encode(bytes(32)).decode(),
        "IDENTITY_INDEX_KEY": "x" * 32,
        "SESSION_SECRET": "x" * 32,
        "AUTH_DEV_LOGIN": "true",
        "DATABASE_URL": "",
        "VERCEL": "0",
    }
)

# local imports
from app.main import app


def main() -> None:
    """Write the schema to the path given as first argument."""
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("openapi.json")
    schema = app.openapi()
    # Only used to generate types: a release must not change it.
    schema["info"]["version"] = "0.0.0"
    target.write_text(json.dumps(schema, indent=2) + "\n")
    print(f"Wrote {target}")


if __name__ == "__main__":
    main()
