"""Export the private API contract without connecting to an external service."""

import json
from pathlib import Path
from uuid import uuid4

from .config import Settings
from .main import create_app


def schema() -> dict:
    settings = Settings(
        _env_file=None,
        auth_mode="supabase",
        tenant_id=uuid4(),
        supabase_url="https://example.invalid",
        database_url="postgresql+psycopg://localhost/contract",
    )
    return create_app(settings).openapi()


if __name__ == "__main__":
    Path("docs/openapi.json").write_text(
        json.dumps(schema(), sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
