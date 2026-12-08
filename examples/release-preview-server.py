"""Local release preview: the combined frontend and backend, production code paths, offline.

Serves frontend/ with the production CSP and a production-mode config.json, routes /api/guest/* to the real
lambda_handler on an in-memory DynamoDB fake and answers other /api/* with 401 like the Cognito authorizer.

  --mock-bedrock   Inject a generic mock Converse provider (test-only, defined here, never in backend/). It reads
                   only what a real model would receive (redacted text, coded notes, tool results), chooses tools by
                   rule and writes a reply from the results, so it works for any fictional scenario.
  --no-chat        Answer /api/guest/chat/* with 404 to exercise the frontend's fallback for older backends.
  --port N         Listen on 127.0.0.1:N (default: a free port).

Test control (loopback, this harness only): POST /__test/bedrock {"mode": "normal"|"fail"|"unsafe", "per_workspace": n}.
No network access, no AWS, no Bedrock.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import sys
from threading import Lock
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "tests")]
from cyberbridge.ai.converse import ConverseReply, ToolUse  # noqa: E402
from cyberbridge.ai.pilot import MODEL, Pilot, PilotSettings  # noqa: E402
from cyberbridge.ai.providers import AIProviderError, Usage  # noqa: E402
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
       "CB_GUEST_ACCESS": "true", "CB_GUEST_SESSIONS_PER_HOUR": "200", "CB_LIVE_AI": "false"}
MOCK = "--mock-bedrock" in sys.argv
NO_CHAT = "--no-chat" in sys.argv
LOCK = Lock()
SIGNAL_EXPOSURE = {"credentials": "credentials", "account": "account", "money": "money", "data": "data", "files": "files"}


class MockConverse:
    """Generic stand-in for the model. Test harness only."""
    mode = "normal"
    calls = 0

    def converse(self, request):
        MockConverse.calls += 1
        if self.mode == "fail":
            raise AIProviderError("Bedrock throttled this request. It was not retried.", "throttled")
        if self.mode == "busy":
            from cyberbridge.platform.storage import Conflict
            raise Conflict("The AI pilot ledger changed. No automatic model retry was performed.")
        size = request.size()
        last = request.messages[-1]["content"]
        if "[CyberBridge tool results]" in last[0].get("text", ""):
            return ConverseReply(self.answer(request, last), (), "end_turn", Usage(size // 4, 220))
        return ConverseReply("", tuple(ToolUse(f"tu{i}", name, args) for i, (name, args) in enumerate(self.plan(last[0]["text"]))),
                             "tool_use", Usage(size // 4, 160))

    @staticmethod
    def plan(text: str):
        lowered = text.casefold()
        notes = lowered.split("[cyberbridge notes]", 1)[-1]
        uses = [("get_business_context", {})]
        for handle, kind in re.findall(r"\b(a\d+) \((message|url|invoice)\)", notes):
            uses.append(({"message": "check_message", "url": "check_url", "invoice": "compare_invoice"}[kind], {"artifact": handle}))
        raised = re.search(r"emergency screen raised: ([a-z_, ]+)\.", notes)
        signals = [item.strip() for item in raised.group(1).split(",")] if raised else []
        exposures = [SIGNAL_EXPOSURE[item] for item in signals if item in SIGNAL_EXPOSURE]
        symptoms = (["encryption"] if "encryption" in signals else []) + (["login"] if "account" in signals else [])
        if exposures and re.search(r"bank details|bank account|invoice|payment|butiran bank|invois|bayaran", lowered):
            symptoms.append("payment")
        if "files" in signals:
            symptoms.append("files_missing")
        if MockConverse.mode == "assume_money" and exposures and "money" not in exposures:
            exposures.append("money")  # A model assumption the user never stated; the backend must drop it.
        if exposures or symptoms:
            uses += [("triage_incident", {"exposures": exposures, "symptoms": symptoms}),
                     ("propose_incident", {"exposures": exposures, "symptoms": symptoms})]
        step = re.search(r"open checklist steps: (t\d+)", notes)
        if step and re.search(r"\b(?:done|finished|completed|selesai)\b", lowered):
            uses.append(("propose_action_update", {"action": step.group(1), "status": "done"}))
        incident = re.search(r"open incidents: (i\d+)", notes)
        if re.search(r"2-step|two.step|2fa|mfa|second sign.in|pengesahan dua", lowered) and re.search(r"turned on|enabled|switched on|aktifkan|dihidupkan", lowered):
            uses.append(("propose_reassessment", {"answers": {"mfa": "yes"}, **({"incident": incident.group(1)} if incident else {})}))
        if not exposures and not symptoms and len(uses) == 1:
            codes = [code for code, words in (("mfa", "2fa|mfa|two.factor"), ("backups", "backup|sandaran"), ("phishing", "phishing|scam"))
                     if re.search(words, lowered)]
            if codes:
                uses.append(("search_guides", {"codes": codes[:1] if codes[0] != "phishing" else ["sender_mismatch"]}))
        return uses[:5]

    def answer(self, request, results) -> str:
        if self.mode == "unsafe":
            return "Your account is verified safe now."
        if self.mode == "fabricate":
            return "NEXT: Relax.\nI scanned your website and it is secure."
        malay = "Bahasa Malaysia" in request.system
        prompt = results[0]["text"]
        payload = prompt.split("[CyberBridge tool results] ", 1)[1].split("\nAnswer now in text", 1)[0]
        data = [item["result"] for item in json.loads(payload)]
        asked = prompt.split("[CyberBridge notes]", 1)[0].casefold()
        lines = []
        triage = next((item for item in data if "category" in item and "steps" in item), None)
        if triage:
            lines.append(f"NEXT: {triage['steps'][0]['title']}: {triage['steps'][0]['text']}")
        elif re.search(r"website|laman web", asked):
            lines += ["NEXT: Answer the Secure website questions, starting with who can sign in to manage the site.",
                      "Direct website scanning is not available in this prototype, so nothing was inspected."]
        elif any("latest_secure_answers" in item and not item["latest_secure_answers"] for item in data):
            lines.append("NEXT: Answer the short Secure check in Secure. It takes a few minutes and ranks what to fix first.")
        for item in data:
            if "indicators" in item and item["indicators"]:
                titles = ", ".join(row["title"].lower() for row in item["indicators"][:3])
                lines.append(("Semakan luar talian memerhatikan: " if malay else "The offline review observed: ") + titles + ".")
            if "category" in item and "steps" in item:
                lines.append((f"Berdasarkan laporan anda, ini kelihatan seperti {item['title']}. Langkah pertama: "
                              if malay else f"From what you reported, this looks like {item['title']}. First: ") + item["steps"][0]["title"] + ".")
            if item.get("gaps"):
                lines.append(("Rekod anda menunjukkan jurang dalam " if malay else "Your records show a gap in ")
                             + ", ".join(gap["topic"].replace("_", " ") for gap in item["gaps"][:2]) + ".")
            if item.get("status") == "awaiting_user_confirmation":
                lines.append("Saya telah menyediakan tindakan untuk anda sahkan." if malay else "I have prepared an action for you to confirm.")
            if item.get("guides"):
                lines.append(("Panduan berguna: " if malay else "A useful guide: ") + item["guides"][0]["title"] + ".")
        lines.append("Ini tafsiran saya, bukan bukti." if malay else "This is my interpretation of the results, not proof.")
        if not triage and re.search(r"website|laman web", asked):
            lines += ["QUESTION: Which platform runs your website?", "OPTIONS: WordPress | Wix or Shopify | Not sure"]
        return "\n".join(lines)


PROVIDER = MockConverse()
STORE = DynamoStore(FakeDynamo(), "local")


def pilot(per_workspace: int = 8) -> Pilot:
    settings = PilotSettings(model=MODEL, max_output=512, requests=100, budget=1_000_000, per_workspace=per_workspace)
    return Pilot(settings, STORE, lambda: None, lambda: PROVIDER)


PLATFORM = Platform(STORE, pilot=pilot() if MOCK else None, chat_ai=MOCK)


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

    def control(self):
        length = int(self.headers.get("Content-Length") or 0)
        data = json.loads(self.rfile.read(length) or b"{}")
        if data.get("mode") in ("normal", "fail", "unsafe", "busy", "fabricate", "assume_money"):
            MockConverse.mode = data["mode"]
        if isinstance(data.get("per_workspace"), int):
            PLATFORM.assistant.pilot = pilot(data["per_workspace"])
        return self.send(200, json.dumps({"mode": MockConverse.mode, "calls": MockConverse.calls}).encode(), "application/json")

    def api(self):
        path = self.path.split("?", 1)[0]
        if path == "/__test/bedrock" and self.command == "POST" and MOCK:
            return self.control()
        if not path.startswith("/api/guest/"):
            return self.send(401, b'{"message":"Unauthorized"}', "application/json")
        if NO_CHAT and path.startswith("/api/guest/chat/"):
            return self.send(404, b'{"error":"This feature is unavailable"}', "application/json")
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode("utf-8") if length else None
        event = {"resource": "/api/guest/{proxy+}", "path": path, "httpMethod": self.command,
                 "headers": {key: value for key, value in self.headers.items()}, "body": body, "isBase64Encoded": False,
                 "requestContext": {"resourcePath": "/api/guest/{proxy+}", "stage": "prod"}}
        with LOCK, patch.dict(os.environ, ENV, clear=False), \
                patch("cyberbridge.platform.lambda_api._production_platform", return_value=PLATFORM):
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
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 0
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"http://127.0.0.1:{server.server_port}", flush=True)
    server.serve_forever()
