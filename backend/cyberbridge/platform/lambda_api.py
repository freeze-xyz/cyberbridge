"""Production API Gateway transport: Cognito-authorized routes plus the optional guest route. No development identity path."""

import base64
from collections.abc import Mapping
from datetime import UTC, datetime
from functools import lru_cache
import hashlib
import os
import time
from urllib.parse import urlsplit

from ..config import PRIMARY_REGION
from . import guest
from .dynamo_store import DynamoStore
from .http import HTTPError, MAX_BODY, SECURITY_HEADERS, Response, dispatch, parse_body, respond_error
from .service import Platform


def _object(value: object) -> Mapping:
    return value if isinstance(value, Mapping) else {}


def configuration() -> tuple[str, str, str, str] | None:
    issuer = os.environ.get("CB_JWT_ISSUER", "")
    audience = os.environ.get("CB_JWT_AUDIENCE", "")
    scope = os.environ.get("CB_JWT_SCOPE", "")
    table = os.environ.get("CB_DYNAMO_TABLE", "")
    parsed = urlsplit(issuer)
    if (os.environ.get("AWS_REGION") != PRIMARY_REGION or parsed.scheme != "https" or not parsed.hostname
            or parsed.username is not None or parsed.query or parsed.fragment or not audience or not scope or not table):
        return None
    return issuer, audience, scope, table


def _claims_v2(event: Mapping) -> tuple[Mapping, object] | None:
    if event.get("version") != "2.0" or event.get("routeKey") != "ANY /api/{proxy+}":
        return None
    jwt = _object(_object(_object(event.get("requestContext")).get("authorizer")).get("jwt"))
    return _object(jwt.get("claims")), jwt.get("scopes")
def _claims_rest(event: Mapping) -> tuple[Mapping, object] | None:
    """Read the claims API Gateway placed after its Cognito user pool authorizer accepted an access token."""
    if event.get("resource") != "/api/{proxy+}" or not isinstance(event.get("httpMethod"), str):
        return None
    claims = _object(_object(_object(event.get("requestContext")).get("authorizer")).get("claims"))
    scope = claims.get("scope")
    if claims.get("token_use") != "access" or not isinstance(scope, str):
        return None
    return claims, scope.split()
def _expired(claims: Mapping) -> bool:
    """Defense in depth. API Gateway already rejects expired tokens; skip claim formats we cannot read."""
    value = claims.get("exp")
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return False
    try:
        seconds = float(value)
    except ValueError:
        try:
            seconds = datetime.strptime(value, "%a %b %d %H:%M:%S UTC %Y").replace(tzinfo=UTC).timestamp()
        except ValueError:
            return False
    return seconds <= time.time()
def identity(event: Mapping, issuer: str, audience: str, scope: str) -> str | None:
    found = _claims_v2(event) or _claims_rest(event)
    if found is None:
        return None
    claims, scopes = found
    subject = claims.get("sub")
    audience_claim = claims.get("aud", claims.get("client_id"))
    if (claims.get("iss") != issuer or not isinstance(subject, str) or not 1 <= len(subject) <= 255
            or not subject.isprintable() or _expired(claims) or not isinstance(scopes, list) or scope not in scopes
            or not (audience_claim == audience or isinstance(audience_claim, list) and audience in audience_claim)):
        return None
    return f"actor-{hashlib.sha256(f'{issuer}\0{subject}'.encode()).hexdigest()[:56]}"
def _request_line(event: Mapping) -> tuple[object, object]:
    if event.get("version") == "2.0":
        return event.get("rawPath"), _object(_object(event.get("requestContext")).get("http")).get("method")
    return event.get("path"), event.get("httpMethod")
def _content_type(event: Mapping) -> str:
    for name, value in _object(event.get("headers")).items():
        if isinstance(name, str) and name.lower() == "content-type" and isinstance(value, str):
            return value
    return ""


def _header(event: Mapping, wanted: str) -> object:
    for name, value in _object(event.get("headers")).items():
        if isinstance(name, str) and name.lower() == wanted:
            return value
    return None


@lru_cache(maxsize=1)
def _production_platform(table: str) -> Platform:
    import boto3
    return Platform(DynamoStore(boto3.client("dynamodb", region_name=PRIMARY_REGION), table))


GUEST_RESOURCE = "/api/guest/{proxy+}"


def _guest_settings() -> tuple[bool, int]:
    enabled = os.environ.get("CB_GUEST_ACCESS") == "true"
    try:
        per_hour = int(os.environ.get("CB_GUEST_SESSIONS_PER_HOUR", "60"))
    except ValueError:
        per_hour = 0
    return enabled and 1 <= per_hour <= 1000, per_hour


def _guest(event: Mapping, table: str) -> Response:
    """Public guest route. API Gateway applies no authorizer here, so this function authenticates the guest token."""
    enabled, per_hour = _guest_settings()
    path, method = _request_line(event)
    if not enabled or not isinstance(path, str) or not path.startswith("/api/guest/") or len(path) > 170:
        return Response(404, {"error": "This feature is unavailable"})
    inner = "/api/" + path.removeprefix("/api/guest/")
    if inner.startswith(("/api/dev/", "/api/guest/")):
        return Response(404, {"error": "This feature is unavailable"})
    data = _body(event, method)  # Size and JSON checks run before any storage access.
    platform = _production_platform(table)
    if (method, inner) == ("POST", "/api/session"):
        return Response(200, guest.start(platform, per_hour))
    actor = guest.actor_for(platform, _header(event, guest.HEADER))
    if actor is None:
        return Response(401, {"error": "The guest session has ended. Reload to start a new one."})
    if (method, inner) == ("GET", "/api/session"):
        return Response(200, {"authenticated": True, "development": False, "guest": True})
    return dispatch(platform, actor, method, inner, data)


def _body(event: Mapping, method: object) -> dict | None:
    if method not in ("POST", "PUT", "PATCH", "DELETE"):
        return None
    body = event.get("body") or ""
    if not isinstance(body, str):
        raise HTTPError(400, "Invalid request body")
    if event.get("isBase64Encoded") is True:
        if len(body) > 4 * ((MAX_BODY + 2) // 3):
            raise HTTPError(413, "Request is too large")
        try:
            content = base64.b64decode(body, validate=True)
        except ValueError:
            raise HTTPError(400, "Invalid request body") from None
    else:
        if len(body) > MAX_BODY:
            raise HTTPError(413, "Request is too large")
        content = body.encode("utf-8")
    return parse_body(content, _content_type(event))


def _handle(event: Mapping) -> Response:
    config = configuration()
    if config is None:
        return Response(503, {"error": "Business API is unavailable"})
    issuer, audience, scope, table = config
    if event.get("resource") == GUEST_RESOURCE:
        return _guest(event, table)
    actor = identity(event, issuer, audience, scope)
    if actor is None:
        return Response(401, {"error": "A valid workspace identity is required"})
    path, method = _request_line(event)
    if not isinstance(path, str) or len(path) > 160 or path.startswith(("/api/dev/", "/api/guest/")):
        return Response(404, {"error": "This feature is unavailable"})
    if (method, path) == ("GET", "/api/session"):
        return Response(200, {"authenticated": True, "development": False})
    data = _body(event, method)  # Size and JSON checks run before any storage access.
    return dispatch(_production_platform(table), actor, method, path, data)


def lambda_handler(event: object, context: object) -> dict:
    try:
        response = _handle(_object(event))
    except Exception as error:
        response = respond_error(error)
    binary = isinstance(response.data, bytes)
    headers = {**SECURITY_HEADERS, "content-type": "image/png" if binary else "application/json; charset=utf-8",
               "strict-transport-security": "max-age=31536000"}
    if binary:
        if response.attachment:
            headers["content-disposition"] = 'attachment; filename="cyberbridge-evidence.png"'
        return {"statusCode": response.status, "headers": headers, "isBase64Encoded": True,
                "body": base64.b64encode(response.data).decode("ascii")}
    return {"statusCode": response.status, "headers": headers, "body": response.body().decode("utf-8")}
