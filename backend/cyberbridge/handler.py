"""Health entry point for API Gateway REST API (payload 1.0) and HTTP API (payload 2.0) events."""

import json
from collections.abc import Mapping


def lambda_handler(event: object, context: object) -> dict[str, object]:
    code, status = 404, "not_found"
    if isinstance(event, Mapping):
        if event.get("version") == "2.0" and event.get("routeKey") == "GET /health":
            code, status = 200, "ok"
        elif event.get("httpMethod") == "GET" and event.get("resource") == "/health":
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
