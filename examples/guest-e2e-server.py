"""Local production-like harness for guest access: static frontend + real Lambda handler on an in-memory table.

Serves frontend/ with the production CSP, a production-mode config.json, routes /api/guest/* to the real
lambda_handler (REST event shape) and answers other /api/* with 401 like the Cognito authorizer. Live AI is off.
Usage: python -B examples/guest-e2e-server.py  (prints the loopback URL)
"""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "tests")]
from cyberbridge.platform.dynamo_store import DynamoStore  # noqa: E402
from cyberbridge.platform.lambda_api import lambda_handler  # noqa: E402
from cyberbridge.platform.service import Platform  # noqa: E402
from test_production import FakeDynamo  # noqa: E402

COGNITO = "cyberbridge-beta-123456789012.auth.ap-southeast-5.amazoncognito.com"
CONFIG = {"mode": "production", "cognitoDomain": COGNITO, "clientId": "syntheticclient1234567890", "scope": "cyberbridge/workspace"}
CSP = (f"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; connect-src 'self' https://{COGNITO}; "
       "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
ENV = {"AWS_REGION": "ap-southeast-5", "CB_JWT_ISSUER": "https://cognito-idp.ap-southeast-5.amazonaws.com/ap-southeast-5_Local",
       "CB_JWT_AUDIENCE": "syntheticclient1234567890", "CB_JWT_SCOPE": "cyberbridge/workspace", "CB_DYNAMO_TABLE": "local",
       "CB_GUEST_ACCESS": "true", "CB_GUEST_SESSIONS_PER_HOUR": "50", "CB_LIVE_AI": "false"}
PLATFORM = Platform(DynamoStore(FakeDynamo(), "local"))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        return

    def send(self, status, body: bytes, media, headers=()):
        self.send_response(status)
        self.send_header("Content-Type", media)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def api(self):
        path = self.path.split("?", 1)[0]
        if not path.startswith("/api/guest/"):
            return self.send(401, b'{"message":"Unauthorized"}', "application/json")
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode("utf-8") if length else None
        event = {"resource": "/api/guest/{proxy+}", "path": path, "httpMethod": self.command,
                 "headers": {key: value for key, value in self.headers.items()}, "body": body, "isBase64Encoded": False,
                 "requestContext": {"resourcePath": "/api/guest/{proxy+}", "stage": "prod"}}
        with patch.dict(os.environ, ENV, clear=False), patch("cyberbridge.platform.lambda_api._production_platform", return_value=PLATFORM):
            result = lambda_handler(event, None)
        self.send(result["statusCode"], result["body"].encode("utf-8"), result["headers"]["content-type"])

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path.startswith("/api/"):
            return self.api()
        if path == "/config.json":
            return self.send(200, json.dumps(CONFIG).encode(), "application/json")
        target = (ROOT / "frontend" / ("index.html" if path == "/" else path.lstrip("/"))).resolve()
        if not str(target).startswith(str((ROOT / "frontend").resolve())) or not target.is_file():
            return self.send(404, b"Not found", "text/plain")
        self.send(200, target.read_bytes(), TYPES.get(target.suffix, "application/octet-stream"))

    do_POST = do_PUT = do_PATCH = do_DELETE = api


if __name__ == "__main__":
    server = HTTPServer(("127.0.0.1", 0), Handler)
    print(f"http://127.0.0.1:{server.server_port}", flush=True)
    server.serve_forever()
