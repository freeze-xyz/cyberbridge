"""Guest access for the competition: an isolated fictional workspace per browser tab, without sign-in.

A guest token is 256 random bits, returned once. Only its SHA-256 hash is stored, with an 8-hour expiry and a
`guest-…` actor that can never equal a Cognito `actor-…` identity, so guests cannot reach member records.
New guest sessions are rate-limited per hour across the deployment. Every other control (bounded JSON, scoped
storage, the Bedrock ledger and consent) applies exactly as for signed-in users.
"""
from hashlib import sha256
import re
import secrets
import time

SESSION_TTL = 8 * 3600
HEADER = "x-cyberbridge-guest"
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}", re.ASCII)
WORKSPACE = {"name": "Guest demo business", "sector": "Retail", "size": "2–10 people",
             "platforms": ["Business email", "Cloud storage"], "website": "", "email": "Google Workspace",
             "cloud": "Google Drive", "accounts": "Some shared accounts", "backups": "Unsure",
             "concerns": ["Phishing and scams", "Account takeover"], "assets": []}


class GuestLimit(RuntimeError):
    """Too many guest sessions were started in the current hour."""


def token_hash(token: str) -> str:
    return sha256(token.encode("ascii")).hexdigest()


def start(platform, per_hour: int, now: float | None = None) -> dict:
    """Create a guest session and its workspace. Returns the token once."""
    now = time.time() if now is None else now
    token = secrets.token_urlsafe(32)
    actor = f"guest-{secrets.token_hex(16)}"
    expires = int(now) + SESSION_TTL
    platform.store.create_guest_session(token_hash(token), actor, expires, f"{int(now) // 3600}", per_hour)
    platform.onboard(actor, WORKSPACE)
    return {"token": token, "expires_at": expires, "guest": True}


def actor_for(platform, token: object, now: float | None = None) -> str | None:
    if not isinstance(token, str) or not TOKEN.fullmatch(token):
        return None
    now = time.time() if now is None else now
    return platform.store.guest_actor(token_hash(token), int(now))
