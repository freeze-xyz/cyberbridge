"""Loopback-only development website with synthetic sign-in and SQLite."""

import argparse
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import secrets
from threading import Lock
from time import monotonic, time

from .platform.http import HTTPError, MAX_BODY, SECURITY_HEADERS, Response, dispatch, parse_body, respond_error
from .platform.inputs import fields
from .platform.service import Platform
from .platform.sqlite_store import SQLiteStore
from .platform.storage import StoreUnavailable
from .services.captures import MAX_CAPTURE_BODY
from .services.website_lab import WebsiteLab

ROOT = Path(__file__).resolve().parents[2]
DEMO_ACCOUNTS = {"meranti": "Meranti Studio", "selat": "Selat Trading"}
COOKIE = "cb_dev_session"
SESSION_TTL = 8 * 60 * 60
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/auth.js": ("auth.js", "text/javascript; charset=utf-8"),
    "/specialists.js": ("specialists.js", "text/javascript; charset=utf-8"),
    "/response.js": ("response.js", "text/javascript; charset=utf-8"),
    "/assistant.js": ("assistant.js", "text/javascript; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
}


class DevSessions:
    def __init__(self) -> None:
        self._sessions: dict[str, tuple[str, float]] = {}
        self._lock = Lock()

    def sign_in(self, previous: str, account: str) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            now = monotonic()
            self._sessions = {key: entry for key, entry in self._sessions.items() if entry[1] > now and key != previous}
            if len(self._sessions) >= 128:
                self._sessions.pop(next(iter(self._sessions)))
            self._sessions[token] = (f"dev-{account}", now + SESSION_TTL)
        return token

    def actor(self, token: str) -> str | None:
        with self._lock:
            entry = self._sessions.get(token)
            return entry[0] if entry and entry[1] > monotonic() else None

    def sign_out(self, token: str) -> None:
        with self._lock:
            self._sessions.pop(token, None)


def create_server(port: int, database: Path) -> ThreadingHTTPServer:
    if os.environ.get("AWS_LAMBDA_FUNCTION_NAME") or os.environ.get("AWS_EXECUTION_ENV", "").startswith("AWS_Lambda"):
        raise RuntimeError("The loopback development server cannot run in Lambda")
    store = SQLiteStore(database)
    store.purge_evidence(int(time()))
    lab = WebsiteLab()
    platform = Platform(store, image_store=store, website_lab=lab)
    sessions = DevSessions()

    class Handler(BaseHTTPRequestHandler):
        timeout = 10
        server_version = "CyberBridge"
        sys_version = ""

        def log_message(self, format, *args):
            return

        def _send(self, status: int, data: bytes, media_type: str, cookie: str | None = None,
                  attachment: str | None = None) -> None:
            self.send_response(status)
            for name, value in SECURITY_HEADERS.items():
                self.send_header(name, value)
            self.send_header("Content-Type", media_type)
            self.send_header("Content-Length", str(len(data)))
            if cookie:
                self.send_header("Set-Cookie", cookie)
            if attachment:
                self.send_header("Content-Disposition", f'attachment; filename="{attachment}"')
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def _json(self, response: Response, cookie: str | None = None) -> None:
            if isinstance(response.data, bytes):
                filename = "cyberbridge-evidence.png" if response.attachment else None
                self._send(response.status, response.body(), "image/png", attachment=filename)
            else:
                self._send(response.status, response.body(), "application/json; charset=utf-8", cookie)

        def _token(self) -> str:
            try:
                cookie = SimpleCookie(self.headers.get("Cookie", ""))
                return cookie[COOKIE].value if COOKIE in cookie else ""
            except CookieError:
                return ""

        def _body(self) -> dict:
            limit = MAX_CAPTURE_BODY if self.path == "/api/secure/evidence" and self.command == "POST" else MAX_BODY
            lengths = self.headers.get_all("Content-Length", [])
            if self.headers.get("Transfer-Encoding") or len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit():
                raise HTTPError(400, "A single valid request length is required")
            if len(lengths[0]) > len(str(limit)) or int(lengths[0]) > limit:
                raise HTTPError(413, "Request is too large")
            body = self.rfile.read(int(lengths[0]))
            return parse_body(body, self.headers.get("Content-Type", ""), limit)

        def handle_error_response(self, status: int, message: str, explain: str | None = None):
            self._json(Response(status, {"error": "Invalid HTTP request"}))

        send_error = handle_error_response

        def _handle(self) -> None:
            host = self.headers.get("Host")
            if host not in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"):
                self._json(Response(403, {"error": "Open the loopback development URL"}))
                return
            try:
                if self.command in ("GET", "HEAD") and self.path in STATIC:
                    name, media = STATIC[self.path]
                    self._send(200, (ROOT / "frontend" / name).read_bytes(), media)
                    return
                token = self._token()
                actor = sessions.actor(token)
                if (self.command, self.path) == ("GET", "/api/session"):
                    self._json(Response(200, {"authenticated": actor is not None, "development": True, "accounts": DEMO_ACCOUNTS}))
                    return
                if actor is None and self.path.startswith("/api/secure/"):
                    self._json(dispatch(platform, actor, self.command, self.path))
                    return
                data = None
                if self.command in ("POST", "PUT", "PATCH", "DELETE"):
                    if self.headers.get_all("Origin", []) != [f"http://{host}"]:
                        raise HTTPError(403, "Open this form from the development website")
                    data = self._body()
                if (self.command, self.path) == ("POST", "/api/dev/sign-in"):
                    account = fields(data, {"account"})["account"]
                    if type(account) is not str or account not in DEMO_ACCOUNTS:
                        raise HTTPError(401, "Choose a listed development account")
                    token = sessions.sign_in(token, account)
                    self._json(Response(200, {"authenticated": True}),
                               f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_TTL}")
                    return
                if (self.command, self.path) == ("POST", "/api/dev/sign-out"):
                    fields(data, set())
                    sessions.sign_out(token)
                    self._json(Response(200, {"authenticated": False}),
                               f"{COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0")
                    return
                self._json(dispatch(platform, actor, self.command, self.path, data))
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                self.close_connection = True
            except Exception as error:
                self._json(respond_error(error))

        do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = _handle

    class LocalServer(ThreadingHTTPServer):
        next_purge = monotonic() + 60

        def service_actions(self):
            if monotonic() >= self.next_purge:
                self.next_purge = monotonic() + 60
                try:
                    store.purge_evidence(int(time()))
                except StoreUnavailable:
                    pass

        def server_close(self):
            super().server_close()
            lab.__exit__(None, None, None)

        def handle_error(self, request, client_address):
            return

    return LocalServer(("127.0.0.1", port), Handler)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", type=Path, default=ROOT / ".local" / "cyberbridge.sqlite3")
    args = parser.parse_args()
    with create_server(args.port, args.db) as server:
        print(f"CyberBridge local development website: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
