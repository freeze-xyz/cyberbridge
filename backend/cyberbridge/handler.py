"""API Gateway HTTP API payload v2 entry point for Phase 1."""

import json
from collections.abc import Mapping


def lambda_handler(event: object, context: object) -> dict[str, object]:
    code, status = 404, "not_found"
    if isinstance(event, Mapping) and event.get("version") == "2.0":
        if event.get("routeKey") == "GET /health":
            code, status = 200, "ok"
    return {
        "statusCode": code,
        "headers": {
            "content-type": "application/json; charset=utf-8",
            "cache-control": "no-store",
            "x-content-type-options": "nosniff",
        },
        "body": json.dumps({"status": status}),
    }
