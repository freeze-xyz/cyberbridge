"""Bounded, route-specific validation for data sent to the platform."""

import re
from urllib.parse import urlsplit

from ..core.models import AssetKind, BusinessProfile, DigitalAsset
from ..core.validation import identifier, text
from ..services.questionnaire import ANSWERS, QUESTIONS

SECTORS = ("Retail", "Food and beverage", "Professional services", "Manufacturing", "Healthcare and wellness",
           "Education", "Technology", "Other")
SIZES = ("Just me", "2–10 people", "11–50 people", "51–200 people", "More than 200 people")
PLATFORMS = ("Website", "Online marketplace", "Social media", "Point of sale", "Business email", "Cloud storage",
             "Accounting software")
EMAIL = ("None", "Google Workspace", "Microsoft 365", "Hosted email", "Other", "Unsure")
CLOUD = ("None", "Google Drive", "OneDrive / SharePoint", "Dropbox", "Other", "Unsure")
ACCOUNTS = ("Individual accounts", "Some shared accounts", "Mostly shared accounts", "Unsure")
BACKUPS = ("Regular and tested", "Regular, restore untested", "Occasional", "None", "Unsure")
CONCERNS = ("Account takeover", "Phishing and scams", "Data loss", "Customer data", "Website security")
ONBOARDING_OPTIONS = {
    "sector": SECTORS, "size": SIZES, "platforms": PLATFORMS, "email": EMAIL, "cloud": CLOUD,
    "accounts": ACCOUNTS, "backups": BACKUPS, "concerns": CONCERNS,
}
TOKEN = re.compile(r"[0-9a-f]{32}", re.ASCII)
HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?", re.ASCII)


def fields(data: object, required: set[str], optional: set[str] | None = None) -> dict:
    if type(data) is not dict or not required <= data.keys() or data.keys() - required - (optional or set()):
        raise ValueError("Check the required fields and remove unsupported fields")
    return data


def choice(value: object, options: tuple[str, ...], label: str) -> str:
    if type(value) is not str or value not in options:
        raise ValueError(f"Choose a supported {label}")
    return value


def choices(value: object, options: tuple[str, ...], label: str) -> list[str]:
    if type(value) is not list or len(value) > len(options):
        raise ValueError(f"Choose supported {label}")
    selected = [choice(item, options, label) for item in value]
    if len(set(selected)) != len(selected):
        raise ValueError(f"Use each {label} once")
    return [option for option in options if option in selected]


def operation_id(value: object) -> str:
    if type(value) is not str or not TOKEN.fullmatch(value):
        raise ValueError("A valid request ID is required")
    return value


def website(value: object) -> str | None:
    if value in (None, ""):
        return None
    text(value, "website hostname", 261)
    assert isinstance(value, str)
    try:
        target = urlsplit(value if "://" in value else f"https://{value}")
        host = target.hostname
        if (target.scheme not in ("https", "http") or host is None or target.netloc.lower() != host
                or not HOST.fullmatch(host) or len(host) > 253 or target.path not in ("", "/")
                or target.query or target.fragment or "?" in value or "#" in value):
            raise ValueError
    except ValueError:
        raise ValueError("Enter a website hostname without a port, credentials, path or query") from None
    return host


def onboarding(data: object, business_id: str) -> tuple[BusinessProfile, dict, tuple[DigitalAsset, ...]]:
    data = fields(data, {"name", *ONBOARDING_OPTIONS}, {"website", "assets"})
    profile = BusinessProfile(business_id, data["name"], choice(data["sector"], SECTORS, "business type"))
    details = {
        name: choices(data[name], options, name) if name in ("platforms", "concerns") else choice(data[name], options, name)
        for name, options in ONBOARDING_OPTIONS.items() if name != "sector"
    }
    host = website(data.get("website"))
    details["website"] = host
    if host and "Website" not in details["platforms"]:
        raise ValueError("Select Website to register a hostname")
    supplied_assets = data.get("assets", [])
    if type(supplied_assets) is not list or len(supplied_assets) > 10:
        raise ValueError("Add up to 10 extra assets during onboarding")
    extra_assets = tuple(asset(item, business_id, f"onboard-asset-{index + 1}")
                         for index, item in enumerate(item for item in map(_optional_asset, supplied_assets) if item is not None))
    details["added_assets"] = [{"label": item.label, "kind": item.kind.value, "locator": item.locator} for item in extra_assets]
    assets = []
    if host:
        assets.append(DigitalAsset(business_id, "onboard-website", "Business website", AssetKind.WEBSITE, host))
    for field, kind in (("email", AssetKind.EMAIL_SERVICE), ("cloud", AssetKind.CLOUD_ACCOUNT)):
        if details[field] not in ("None", "Unsure"):
            assets.append(DigitalAsset(business_id, f"onboard-{field}", details[field], kind))
    return profile, details, (*assets, *extra_assets)


class FieldError(ValueError):
    """A validation error tied to one form field. The HTTP layer adds `field` to the error body."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


def _blank(value: object) -> bool:
    return value is None or isinstance(value, str) and not value.strip()


def _optional_asset(item: object) -> dict | None:
    """Onboarding extra asset: both fields empty means no asset. Exactly one filled is a field error."""
    if not isinstance(item, dict):
        raise FieldError("extra_asset", "Each extra asset needs a name and a type")
    label, kind = item.get("label"), item.get("kind")
    if _blank(label) and _blank(kind) and _blank(item.get("locator")):
        return None
    if _blank(label):
        raise FieldError("extra_label", "Add a name for the extra asset, or clear its type to skip it")
    if _blank(kind):
        raise FieldError("extra_kind", "Choose a type for the extra asset, or clear its name to skip it")
    if not isinstance(label, str) or len(label.strip()) > 120 or not label.strip().isprintable():
        raise FieldError("extra_label", "Use an extra asset name of up to 120 characters")
    return {key: value for key, value in item.items() if not _blank(value)} | {"label": label.strip()}


def asset(data: object, business_id: str, record_id: str) -> DigitalAsset:
    data = fields(data, {"label", "kind"}, {"locator", "importance"})
    identifier(record_id, "asset ID")
    kind = AssetKind(choice(data["kind"], tuple(item.value for item in AssetKind), "asset type"))
    locator = website(data.get("locator"))
    if locator and kind not in (AssetKind.DOMAIN, AssetKind.WEBSITE):
        raise ValueError("A hostname applies only to domains and websites")
    importance = choice(data.get("importance", "standard"), ("standard", "essential"), "asset importance")
    return DigitalAsset(business_id, record_id, data["label"], kind, locator, importance)


def assessment(data: object) -> tuple[str, dict[str, str]]:
    keys = {question.key for question in QUESTIONS}
    data = fields(data, {"request_id", "answers"})
    supplied = fields(data["answers"], keys)
    answers = {question.key: choice(supplied[question.key], ANSWERS, "assessment answer") for question in QUESTIONS}
    return f"check-{operation_id(data['request_id'])}", answers
