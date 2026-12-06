"""Production API Gateway v2 transport with no development identity path."""

import base64
from collections.abc import Mapping
from functools import lru_cache
import hashlib
import os
from urllib.parse import urlsplit

from ..config import PRIMARY_REGION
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


def identity(event: Mapping, issuer: str, audience: str, scope: str) -> str | None:
    if event.get("version") != "2.0" or event.get("routeKey") != "ANY /api/{proxy+}":
        return None
    context = _object(event.get("requestContext"))
    authorizer = _object(context.get("authorizer"))
    jwt = _object(authorizer.get("jwt"))
    claims = _object(jwt.get("claims"))
    subject = claims.get("sub")
    scopes = jwt.get("scopes")
    audience_claim = claims.get("aud", claims.get("client_id"))
    if (claims.get("iss") != issuer or not isinstance(subject, str) or not 1 <= len(subject) <= 255
            or not subject.isprintable() or not isinstance(scopes, list) or scope not in scopes
            or not (audience_claim == audience or isinstance(audience_claim, list) and audience in audience_claim)):
        return None
    return f"actor-{hashlib.sha256(f'{issuer}\0{subject}'.encode()).hexdigest()[:56]}"


@lru_cache(maxsize=1)
def _production_platform(table: str) -> Platform:
    import boto3
    return Platform(DynamoStore(boto3.client("dynamodb", region_name=PRIMARY_REGION), table))


def _handle(event: Mapping) -> Response:
    config = configuration()
    if config is None:
        return Response(503, {"error": "Business API is unavailable"})
    issuer, audience, scope, table = config
    actor = identity(event, issuer, audience, scope)
    if actor is None:
        return Response(401, {"error": "A valid workspace identity is required"})
    path = event.get("rawPath")
    http = _object(_object(event.get("requestContext")).get("http"))
    method = http.get("method")
    if not isinstance(path, str) or len(path) > 160 or path.startswith("/api/dev/"):
        return Response(404, {"error": "This feature is unavailable"})
    if (method, path) == ("GET", "/api/session"):
        return Response(200, {"authenticated": True, "development": False})
    data = None
    if method in ("POST", "PUT", "PATCH", "DELETE"):
        body = event.get("body", "")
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
        headers = _object(event.get("headers"))
        content_type = headers.get("content-type", "")
        data = parse_body(content, content_type if isinstance(content_type, str) else "")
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
