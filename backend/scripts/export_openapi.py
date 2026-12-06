"""Export the live FastAPI OpenAPI 3.1 specification to JSON."""

import json
from pathlib import Path

from app.main import app


def main() -> None:
    spec = app.openapi()
    spec["info"]["version"] = "1.0.0"
    spec["info"]["x-tracepilot-api-policy"] = {
        "versioning": "URL path versioning (/api/v1, /v1 for OTLP)",
        "deprecation_notice_days": 90,
        "auth_schemes": ["BearerJWT (dashboard/API)", "Bearer tp_ing_... (OTLP ingestion)"],
    }

    root = Path(__file__).resolve().parents[2]
    targets = [
        root / "docs" / "openapi" / "tracepilot.openapi.json",
        root / "frontend" / "content" / "openapi" / "tracepilot.openapi.json",
    ]
    payload = json.dumps(spec, indent=2)
    for target in targets:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(payload, encoding="utf-8")
        print(f"Wrote OpenAPI spec ({len(spec.get('paths', {}))} paths) -> {target}")


if __name__ == "__main__":
    main()
