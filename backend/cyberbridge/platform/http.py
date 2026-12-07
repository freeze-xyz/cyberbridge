"""Shared HTTP request limits, routing and sanitized error responses."""

from dataclasses import dataclass
import json
import re

from ..ai import image_fixture
from ..ai.pilot import PilotLimit, PilotReceipt
from ..ai.providers import AIProviderError
from ..core.access import AccessDenied
from ..core.context import ContextUnavailable
from ..core.models import AssetKind
from ..services.questionnaire import ANSWERS, QUESTIONNAIRE_VERSION, QUESTIONS
from ..services.captures import ImageBusy, ImageUnavailable
from ..services.website_lab import LabBusy, LabUnavailable
from ..services import knowledge, receptionist
from .guest import GuestLimit
from .inputs import ONBOARDING_OPTIONS, FieldError, choice, fields
from .service import MissingRecord, Platform, present
from .storage import Conflict, StoreUnavailable

MAX_BODY = 32_768
ASSET_PATH = re.compile(r"/api/assets/([a-z0-9][a-z0-9_-]{0,63})", re.ASCII)
ACTION_PATH = re.compile(r"/api/actions/([a-z0-9][a-z0-9_-]{0,63})", re.ASCII)
FINDING_PATH = re.compile(r"/api/secure/findings/([a-z0-9][a-z0-9_-]{0,63})", re.ASCII)
CAPTURE_PATH = re.compile(r"/api/secure/evidence/(image-[0-9a-f]{32})", re.ASCII)
INVESTIGATION_PATH = re.compile(r"/api/verify/investigations/(verify-[0-9a-f]{32})", re.ASCII)
ESCALATE_PATH = re.compile(r"/api/verify/investigations/(verify-[0-9a-f]{32})/escalate", re.ASCII)
ARTICLE_PATH = re.compile(r"/api/knowledge/([a-z0-9][a-z0-9-]{0,63})", re.ASCII)
INCIDENT_PATH = re.compile(r"/api/recover/incidents/(incident-[0-9a-f]{32})", re.ASCII)
CHAT_PATH = re.compile(r"/api/chat/conversations/(chat-[0-9a-f]{32})", re.ASCII)
CHAT_TURN_PATH = re.compile(r"/api/chat/conversations/(chat-[0-9a-f]{32})/turns", re.ASCII)
CHAT_CARD_PATH = re.compile(r"/api/chat/conversations/(chat-[0-9a-f]{32})/cards/(card-[0-9]{1,3})/confirm", re.ASCII)
SECURITY_HEADERS = {
    "cache-control": "no-store", "x-content-type-options": "nosniff", "referrer-policy": "no-referrer",
    "x-frame-options": "DENY", "permissions-policy": "camera=(), microphone=(), geolocation=()",
    "content-security-policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
                               "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
}


@dataclass(frozen=True, slots=True)
class Response:
    status: int
    data: dict | bytes
    attachment: bool = True

    def body(self) -> bytes:
        if isinstance(self.data, bytes):
            return self.data
        return json.dumps(self.data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


class HTTPError(ValueError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def _unique_pairs(pairs: list) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return result


def _reject_constant(value: str):
    raise ValueError("Unsupported JSON number")


def parse_body(body: bytes, content_type: str, limit: int = MAX_BODY) -> dict:
    if len(body) > limit:
        raise HTTPError(413, "Request is too large")
    if content_type.split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPError(415, "Send a JSON request")
    try:
        data = json.loads(body.decode("utf-8"), object_pairs_hook=_unique_pairs, parse_constant=_reject_constant)
        if type(data) is not dict:
            raise ValueError("Expected a JSON object")
        return data
    except (UnicodeError, ValueError, RecursionError):
        raise HTTPError(400, "Send a valid JSON object with unique field names") from None


def respond_error(error: Exception) -> Response:
    if isinstance(error, HTTPError):
        return Response(error.status, {"error": str(error)})
    if isinstance(error, AccessDenied):
        return Response(403, {"error": "Business access denied"})
    if isinstance(error, MissingRecord):
        return Response(404, {"error": str(error)})
    if isinstance(error, ContextUnavailable):
        return Response(404, {"error": "The selected business context is unavailable"})
    if isinstance(error, Conflict):
        return Response(409, {"error": str(error)})
    if isinstance(error, PilotReceipt):
        return Response(409, {"error": str(error), "code": "duplicate_attempt"})
    if isinstance(error, PilotLimit):
        return Response(429, {"error": str(error), "code": "pilot_limit"})
    if isinstance(error, AIProviderError):
        return Response(429 if error.code == "throttled" else 503, {"error": str(error), "code": error.code})
    if isinstance(error, StoreUnavailable):
        return Response(503, {"error": "Business storage is temporarily unavailable"})
    if isinstance(error, (LabBusy, ImageBusy, GuestLimit)):
        return Response(429, {"error": str(error)})
    if isinstance(error, (LabUnavailable, ImageUnavailable)):
        return Response(503, {"error": str(error)})
    if isinstance(error, FieldError):
        return Response(400, {"error": str(error), "field": error.field})
    if isinstance(error, ValueError):
        return Response(400, {"error": str(error)})
    return Response(500, {"error": "The request could not be completed"})


def _receptionist(platform: Platform, actor: str, data: dict | None) -> dict:
    data = fields(data, {"message"}, {"locale"})
    locale = choice(data.get("locale", "en"), ("en", "ms"), "language")
    scope = platform.scope(actor)
    workspace = platform.store.load(scope).workspace if scope else None
    return receptionist.triage(data["message"], locale, workspace)


def _knowledge_search(data: dict | None) -> dict:
    data = fields(data, {"query"}, {"locale", "module"})
    locale = choice(data.get("locale", "en"), ("en", "ms"), "language")
    module = choice(data["module"], knowledge.MODULES, "module") if "module" in data else None
    query = data["query"]
    if type(query) is not str or not 1 <= len(query.strip()) <= 200 or not query.isprintable():
        raise ValueError("Enter a search of up to 200 characters")
    return {"articles": [knowledge.present(item, locale) for item in knowledge.search(query, locale, module)]}


def dispatch(platform: Platform, actor: str | None, method: str, path: str, data: dict | None = None) -> Response:
    if actor is None:
        return Response(401, {"error": "Sign in to open a business workspace"})
    try:
        if (method, path) == ("GET", "/api/ai"):
            return Response(200, platform.specialists.status(actor))
        if (method, path) == ("POST", "/api/ai/explain"):
            return Response(200, platform.specialists.explain(actor, data))
        if (method, path) == ("POST", "/api/ai/scenario"):
            return Response(200, platform.specialists.scenario(actor, data))
        if (method, path) == ("POST", "/api/receptionist"):
            return Response(200, _receptionist(platform, actor, data))
        if path.startswith("/api/chat/"):
            return _chat(platform, actor, method, path, data)
        if (method, path) == ("GET", "/api/knowledge"):
            return Response(200, {"articles": [knowledge.present(item) for item in knowledge.ARTICLES]})
        if (method, path) == ("POST", "/api/knowledge/search"):
            return Response(200, _knowledge_search(data))
        if method == "GET" and (found := ARTICLE_PATH.fullmatch(path)):
            article = knowledge.BY_ID.get(found[1])
            if article is None:
                return Response(404, {"error": "This article is unavailable"})
            return Response(200, {"article": knowledge.present(article, full=True)})
        if (method, path) == ("GET", "/api/reports/summary"):
            return Response(200, platform.reports.summary(actor))
        if (method, path) == ("POST", "/api/reports/summary"):
            return Response(200, platform.reports.summary(actor, data))
        if (method, path) == ("GET", "/api/assistant"):
            return Response(200, platform.assistant.status())
        if (method, path) == ("POST", "/api/assistant"):
            return Response(200, platform.assistant.ask(actor, data))
        if (method, path) == ("POST", "/api/assistant/screenshot"):
            return Response(200, platform.assistant.screenshot(actor, data))
        if method == "GET" and path.startswith("/api/assistant/fixture/"):
            category = path.removeprefix("/api/assistant/fixture/")
            if category in image_fixture.FIXTURES:
                return Response(200, image_fixture.synthetic_png(category), attachment=False)
        if path == "/api/secure" or path.startswith("/api/secure/"):
            return _secure(platform, actor, method, path, data)
        if path in ("/api/verify", "/api/recover") or path.startswith(("/api/verify/", "/api/recover/")):
            return _response_workspace(platform, actor, method, path, data)
        if (method, path) == ("GET", "/api/setup"):
            return Response(200, {
                "onboarding": ONBOARDING_OPTIONS, "asset_kinds": [kind.value for kind in AssetKind],
                "questionnaire": {"version": QUESTIONNAIRE_VERSION, "answers": ANSWERS, "questions": [
                    {"key": question.key, "title": question.title, "prompt": question.prompt} for question in QUESTIONS
                ]},
            })
        if (method, path) == ("GET", "/api/workspace"):
            workspace = platform.current(actor)
        elif (method, path) == ("POST", "/api/onboarding"):
            workspace = platform.onboard(actor, data)
        elif (method, path) == ("POST", "/api/assets"):
            workspace = platform.create_asset(actor, data)
        elif (method, path) == ("POST", "/api/assessments"):
            workspace = platform.assess(actor, data)
        elif path_match := ASSET_PATH.fullmatch(path):
            if method == "PUT":
                workspace = platform.edit_asset(actor, path_match[1], data)
            elif method == "DELETE":
                workspace = platform.remove_asset(actor, path_match[1])
            else:
                return Response(405, {"error": "Method is unavailable"})
        elif method == "PATCH" and (path_match := ACTION_PATH.fullmatch(path)):
            workspace = platform.update_action(actor, path_match[1], data)
        else:
            return Response(404, {"error": "This feature is unavailable"})
        return Response(200, {"workspace": present(workspace)})
    except (HTTPError, ValueError, AccessDenied, MissingRecord, ContextUnavailable, Conflict, StoreUnavailable,
            LabBusy, LabUnavailable, ImageBusy, ImageUnavailable, PilotLimit, PilotReceipt, AIProviderError) as error:
        return respond_error(error)


def _chat(platform: Platform, actor: str, method: str, path: str, data: dict | None) -> Response:
    chat = platform.chat
    if (method, path) == ("GET", "/api/chat/status"):
        return Response(200, chat.status(actor))
    if (method, path) == ("GET", "/api/chat/conversations"):
        return Response(200, chat.current(actor))
    if (method, path) == ("POST", "/api/chat/conversations"):
        return Response(200, chat.create(actor, data))
    if found := CHAT_CARD_PATH.fullmatch(path):
        return Response(200, chat.confirm(actor, found[1], found[2], data)) if method == "POST" else Response(405, {"error": "Method is unavailable"})
    if found := CHAT_TURN_PATH.fullmatch(path):
        return Response(200, chat.turn(actor, found[1], data)) if method == "POST" else Response(405, {"error": "Method is unavailable"})
    if found := CHAT_PATH.fullmatch(path):
        if method == "GET":
            return Response(200, chat.get(actor, found[1]))
        if method == "DELETE":
            return Response(200, chat.delete(actor, found[1]))
        return Response(405, {"error": "Method is unavailable"})
    return Response(404, {"error": "This feature is unavailable"})


def _secure(platform: Platform, actor: str, method: str, path: str, data: dict | None) -> Response:
    secure = platform.secure
    match method, path:
        case "GET", "/api/secure":
            workspace = platform.current(actor)
            if workspace is None:
                raise MissingRecord("Finish business onboarding first")
        case "POST", "/api/secure/assessments":
            workspace = secure.assess(actor, data)
        case "POST", "/api/secure/website":
            workspace = secure.check_website(actor, data)
        case "POST", "/api/secure/evidence":
            workspace = secure.add_capture(actor, data)
        case "PATCH", _ if found := FINDING_PATH.fullmatch(path):
            workspace = secure.change_state(actor, found[1], data)
        case "GET", _ if found := CAPTURE_PATH.fullmatch(path):
            return Response(200, secure.download_capture(actor, found[1]))
        case "DELETE", _ if found := CAPTURE_PATH.fullmatch(path):
            workspace = secure.delete_capture(actor, found[1])
        case _:
            return Response(404, {"error": "This feature is unavailable"})
    return Response(200, {"workspace": present(workspace), "secure": secure.view(workspace)})


def _response_workspace(platform: Platform, actor: str, method: str, path: str, data: dict | None) -> Response:
    workspace_service = platform.response
    match method, path:
        case "GET", ("/api/verify" | "/api/recover"):
            workspace = workspace_service.current(actor)
        case "POST", "/api/verify/investigations":
            workspace = workspace_service.investigate(actor, data)
        case "DELETE", _ if found := INVESTIGATION_PATH.fullmatch(path):
            workspace = workspace_service.remove_investigation(actor, found[1])
        case "POST", _ if found := ESCALATE_PATH.fullmatch(path):
            workspace = workspace_service.report_incident(actor, data, investigation_id=found[1])
        case "POST", "/api/recover/incidents":
            workspace = workspace_service.report_incident(actor, data)
        case "PATCH", _ if found := INCIDENT_PATH.fullmatch(path):
            workspace = workspace_service.update_incident(actor, found[1], data)
        case _:
            return Response(404, {"error": "This feature is unavailable"})
    return Response(200, {"workspace": present(workspace), "response": workspace_service.view(workspace)})
