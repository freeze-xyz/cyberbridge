"""Passive website observations for two built-in loopback fixtures only."""

from collections import defaultdict, deque
from contextlib import ExitStack
from datetime import UTC, datetime
from http.client import HTTPConnection, HTTPSConnection, HTTPException
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import shutil
import ssl
import subprocess
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore, Lock, Thread
from time import monotonic, time

MODES = ("before", "after")
LOOPBACK = "127.0.0.1"
MAX_HEADERS = 16_384


class LabUnavailable(RuntimeError):
    pass


class LabBusy(RuntimeError):
    pass


def fixture_path(mode: str) -> str:
    if mode not in MODES:
        raise ValueError("Choose one of the built-in demonstration profiles")
    return f"/{mode}"


def expected_redirect(location: str | None, port: int, mode: str) -> bool:
    """Compare to the registered internal fixture. Redirects are never followed."""
    return location == f"https://{LOOPBACK}:{port}{fixture_path(mode)}"


def _openssl() -> str:
    executable = shutil.which("openssl")
    if executable:
        return executable
    git = shutil.which("git")
    if git:
        bundled = Path(git).resolve().parent.parent / "usr" / "bin" / "openssl.exe"
        if bundled.is_file():
            return str(bundled)
    windows = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git/usr/bin/openssl.exe"
    if windows.is_file():
        return str(windows)
    raise LabUnavailable("OpenSSL is required to start the local website demonstration")


def _cert(directory: Path) -> tuple[Path, Path]:
    certificate, key = directory / "fixture.crt", directory / "fixture.key"
    try:
        subprocess.run([_openssl(), "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256", "-days", "30",
                        "-subj", "/CN=CyberBridge local demonstration", "-addext", f"subjectAltName=IP:{LOOPBACK}",
                        "-keyout", str(key), "-out", str(certificate)],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=10, check=True)
    except (OSError, subprocess.SubprocessError):
        raise LabUnavailable("A temporary certificate could not be created for the demonstration") from None
    return certificate, key


class FixtureServer(ThreadingHTTPServer):
    def __init__(self, handler, context: ssl.SSLContext | None = None) -> None:
        self.tls_context = context
        super().__init__((LOOPBACK, 0), handler)

    def process_request_thread(self, request, client_address) -> None:
        request.settimeout(2)
        if self.tls_context:
            try:
                request = self.tls_context.wrap_socket(request, server_side=True)
            except OSError:
                self.shutdown_request(request)
                return
        super().process_request_thread(request, client_address)

    def handle_error(self, request, client_address):
        return


def _handler(https: bool, redirect_port: int = 0):
    class Fixture(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_HEAD(self):
            if self.path not in ("/before", "/after"):
                self.send_response_only(404)
            elif self.path == "/after" and not https:
                self.send_response_only(308)
                self.send_header("Location", f"https://{LOOPBACK}:{redirect_port}/after")
            else:
                self.send_response_only(200)
                if https and self.path == "/after":
                    self.send_header("Strict-Transport-Security", "max-age=31536000")
                    self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
                    self.send_header("Set-Cookie", "fixture=example; Secure; HttpOnly; SameSite=Lax")
                if https and self.path == "/before":
                    self.send_header("Set-Cookie", "fixture=example")
                    self.send_header("Server", "CyberBridge-Demonstration/1.0")
                    # Synthetic disclosure indicators for the controlled demonstration only.
                    self.send_header("X-Powered-By", "FixtureFramework/2.4")
                    self.send_header("X-Debug-Token", "fixture-debug")
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Access-Control-Allow-Credentials", "true")
            self.send_header("Content-Length", "0")
            self.end_headers()

    return Fixture


def _launch(stack: ExitStack, server: FixtureServer) -> int:
    stack.callback(server.server_close)
    worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    worker.start()
    stack.callback(worker.join)
    stack.callback(server.shutdown)
    return server.server_port


def _probe(port: int, mode: str, context: ssl.SSLContext | None = None) -> tuple[int, dict[str, list[str]], dict]:
    """Perform one HEAD request to a code-owned fixture port and discard response content."""
    path = fixture_path(mode)
    connection = (HTTPSConnection(LOOPBACK, port, timeout=2, context=context) if context
                  else HTTPConnection(LOOPBACK, port, timeout=2))
    try:
        connection.connect()
        certificate = dict(connection.sock.getpeercert()) if context else {}
        if context:
            cipher = connection.sock.cipher() or ("", "", 0)
            certificate |= {"tls_version": connection.sock.version() or "", "cipher_name": cipher[0], "cipher_bits": cipher[2]}
        connection.request("HEAD", path, headers={"Connection": "close", "User-Agent": "CyberBridge-Local-Fixture"})
        with connection.getresponse() as response:
            headers = response.getheaders()
            if sum(len(key) + len(value) for key, value in headers) > MAX_HEADERS:
                raise LabUnavailable("The fixture response exceeded the header limit")
            values = defaultdict(list)
            for key, value in headers:
                values[key.lower()].append(value)
            return response.status, dict(values), certificate
    finally:
        connection.close()


def _result(check: str, state: str, observation: str, limitation: str) -> dict:
    return {"check": check, "state": state, "observation": observation, "limitation": limitation}


def summarize(mode: str, port: int, http: tuple | None, https: tuple | None, tls_error: bool = False) -> list[dict]:
    coverage = [_result("HTTPS response", "observed" if https else "unknown",
                        "The fixture answered over HTTPS." if https else "No validated HTTPS response was available.",
                        "One HEAD response covers only this fixture route."),
                _result("TLS certificate validation", "observed" if https else "attention" if tls_error else "unknown",
                        "The fixture certificate and address matched the local trust anchor." if https else
                        "Certificate validation failed." if tls_error else "Certificate status is unavailable.",
                        "The local demonstration trust anchor does not establish public trust.")]
    expiry = https[2].get("notAfter") if https else None
    if expiry:
        seconds = ssl.cert_time_to_seconds(expiry) - time()
        left = int(seconds // 86400)
        expiry_date = datetime.fromtimestamp(ssl.cert_time_to_seconds(expiry), UTC).date().isoformat()
        coverage.append(_result("TLS certificate expiry", "attention" if left < 14 else "observed",
                                f"Expired {expiry_date} UTC." if seconds <= 0 else
                                f"Expires {expiry_date} UTC ({left} full days remaining).",
                                "Expiry is for the certificate served in this connection."))
    else:
        coverage.append(_result("TLS certificate expiry", "unknown", "Expiry could not be read.",
                                "A validated TLS connection is needed to read expiry."))

    location = http[1].get("location", []) if http else []
    redirect_ok = bool(http and http[0] in (301, 302, 303, 307, 308) and len(location) == 1
                       and expected_redirect(location[0], port, mode))
    coverage.append(_result("HTTP to HTTPS", "observed" if redirect_ok else "attention" if http else "unknown",
                            "The response points to the registered HTTPS fixture." if redirect_ok else
                            "The expected HTTPS redirect was not observed." if http else "The HTTP response was unavailable.",
                            "Only the first response is inspected. The Location header is never followed."))

    headers = https[1] if https else {}
    csp = headers.get("content-security-policy", [])
    frame = any(directive.strip().lower().startswith("frame-ancestors ") for value in csp for directive in value.split(";"))
    hsts = any(re.search(r"(?:^|;)\s*max-age\s*=\s*[1-9][0-9]*\b", value, re.IGNORECASE)
               for value in headers.get("strict-transport-security", []))
    rules = (
        ("HSTS", hsts, "A positive max-age was seen.", "A positive HSTS max-age was not seen.",
         "Browser coverage and policy duration require configuration review."),
        ("Content Security Policy", any(value.strip() for value in csp), "An enforcing CSP header was seen.",
         "An enforcing CSP header was not seen.", "Presence alone does not establish that the policy is effective."),
        ("Frame protection", frame or any(value.upper() in ("DENY", "SAMEORIGIN") for value in headers.get("x-frame-options", [])),
         "A framing directive was seen.", "A framing directive was not seen.", "Check whether the policy allows intended integrations."),
        ("MIME type protection", any(value.lower() == "nosniff" for value in headers.get("x-content-type-options", [])),
         "The nosniff directive was seen.", "The nosniff directive was not seen.", "Only response headers are inspected."),
        ("Referrer policy", any(value.strip() for value in headers.get("referrer-policy", [])),
         "A referrer policy header was seen.", "A referrer policy header was not seen.",
         "Presence alone does not establish how much information a policy discloses."),
    )
    for title, seen, positive, missing, limitation in rules:
        coverage.append(_result(title, "observed" if seen else "attention" if https else "unknown",
                                positive if seen else missing if https else "No validated response was available.", limitation))

    raw_cookies = headers.get("set-cookie", [])
    total, incomplete = 0, 0
    try:
        for raw in raw_cookies:
            parsed = SimpleCookie(raw)
            if not parsed:
                raise CookieError
            for cookie in parsed.values():
                total += 1
                if not cookie["secure"] or not cookie["httponly"] or cookie["samesite"].lower() not in ("lax", "strict", "none"):
                    incomplete += 1
        state = "unknown" if not https else "not_applicable" if not total else "attention" if incomplete else "observed"
        observation = (f"{incomplete} of {total} visible cookies lacked one or more reviewed attributes." if total else
                       "No Set-Cookie header was seen." if https else "No validated response was available.")
    except CookieError:
        state, observation = "unknown", "An observable cookie could not be parsed."
    coverage.append(_result("Cookie attributes", state, observation,
                            "Cookie names and values are discarded. HttpOnly may be unsuitable for cookies needed by scripts."))
    banner = any(re.search(r"\d+\.\d+", value) for name in BANNERS for value in headers.get(name, []))
    coverage.append(_result("Visible version information", "unknown" if not https else "attention" if banner else "observed",
                            "A version-like banner was visible." if banner else "No version-like banner was seen." if https else
                            "No validated response was available.", "A banner is informational. It does not establish a vulnerable version."))
    coverage.extend(_tls_and_disclosure(https))
    return coverage


BANNERS = ("server", "x-powered-by", "x-aspnet-version", "x-aspnetmvc-version", "x-generator")
DEBUG_HEADERS = ("x-debug-token", "x-debug-token-link", "x-sourcemap", "sourcemap", "x-runtime")
INTERNAL_HEADERS = ("x-backend-server", "x-upstream", "x-served-by", "via", "x-host")
PRIVATE_ADDRESS = re.compile(r"\b(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2})\b|\.(?:internal|local|lan)\b",
                             re.IGNORECASE)
MODERN_TLS = ("TLSv1.2", "TLSv1.3")


def _tls_and_disclosure(https: tuple | None) -> list[dict]:
    """Header-only indicators from the already validated response. Names are kept, values are discarded."""
    if not https:
        return [_result(name, "unknown", "No validated response was available.", limitation) for name, limitation in (
            ("TLS protocol", "Protocol details require a validated TLS connection."),
            ("Debug or diagnostic headers", "Only response headers are inspected."),
            ("Internal address disclosure", "Only response headers are inspected."),
            ("Cross-origin credential policy", "Only response headers are inspected."))]
    details, headers = https[2], https[1]
    version, cipher = details.get("tls_version", ""), details.get("cipher_name", "")
    aead = version == "TLSv1.3" or any(marker in cipher for marker in ("GCM", "CHACHA20", "CCM"))
    if not version:
        tls = _result("TLS protocol", "unknown", "The negotiated protocol was not recorded.",
                      "Protocol details require a validated TLS connection.")
    else:
        modern = version in MODERN_TLS and aead
        tls = _result("TLS protocol", "observed" if modern else "attention",
                      f"Negotiated {version} with an authenticated-encryption cipher." if modern else
                      f"Negotiated {version} without a recognized modern configuration.",
                      "One client negotiation does not list every protocol or cipher the server accepts.")
    debug = sorted(name for name in DEBUG_HEADERS if name in headers)
    internal = sorted(name for name in INTERNAL_HEADERS if any(PRIVATE_ADDRESS.search(value) for value in headers.get(name, [])))
    origins = [value.strip() for value in headers.get("access-control-allow-origin", [])]
    credentials = any(value.strip().lower() == "true" for value in headers.get("access-control-allow-credentials", []))
    wildcard = "*" in origins
    return [
        tls,
        _result("Debug or diagnostic headers", "attention" if debug else "observed",
                f"Diagnostic header names were visible: {', '.join(debug)}." if debug else "No diagnostic headers were seen.",
                "Header values are discarded. Absence on one route does not cover error pages."),
        _result("Internal address disclosure", "attention" if internal else "observed",
                f"Headers referenced an internal address or host: {', '.join(internal)}." if internal else
                "No internal address was seen in reviewed headers.", "Only reviewed header names are inspected."),
        _result("Cross-origin credential policy", "attention" if wildcard and credentials else "observed",
                "A wildcard origin was combined with credentials." if wildcard and credentials else
                "A wildcard origin was allowed without credentials." if wildcard else "No permissive credentialed origin policy was seen.",
                "The response to one request without an Origin header is inspected."),
    ]


class WebsiteLab:
    """One bounded, lazily started fixture pair per loopback development process."""

    def __init__(self) -> None:
        self.stack = ExitStack()
        self.lock = Lock()
        self.slots = BoundedSemaphore(2)
        self.starts: deque[float] = deque()
        self.endpoints: tuple[int, int, ssl.SSLContext] | None = None

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.stack.close()

    def _local_endpoints(self) -> tuple[int, int, ssl.SSLContext]:
        if self.endpoints is None:
            with ExitStack() as staged:
                with TemporaryDirectory(prefix="cyberbridge-fixture-") as directory:
                    certificate, key = _cert(Path(directory))
                    server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                    server_tls.load_cert_chain(certificate, key)
                    client_tls = ssl.create_default_context(cafile=str(certificate))
                https = _launch(staged, FixtureServer(_handler(True), server_tls))
                http = _launch(staged, FixtureServer(_handler(False, https)))
                self.stack.enter_context(staged.pop_all())
                self.endpoints = (http, https, client_tls)
        return self.endpoints

    def check(self, mode: str) -> list[dict]:
        fixture_path(mode)
        if not self.slots.acquire(blocking=False):
            raise LabBusy("The website demonstration is busy. Try again shortly.")
        try:
            with self.lock:
                now = monotonic()
                while self.starts and now - self.starts[0] >= 60:
                    self.starts.popleft()
                if len(self.starts) >= 12:
                    raise LabBusy("The demonstration allows 12 checks per minute. Try again shortly.")
                http_port, https_port, context = self._local_endpoints()
                self.starts.append(now)
            try:
                http = _probe(http_port, mode)
            except (OSError, HTTPException, LabUnavailable):
                http = None
            tls_error = False
            try:
                https = _probe(https_port, mode, context)
            except ssl.SSLCertVerificationError:
                https, tls_error = None, True
            except (OSError, HTTPException, LabUnavailable):
                https = None
            return summarize(mode, https_port, http, https, tls_error)
        finally:
            self.slots.release()
