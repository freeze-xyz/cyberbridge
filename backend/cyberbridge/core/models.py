"""Business-owned records shared by the three service areas."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from .validation import enum_value, identifier, identifiers, text


class AssetKind(StrEnum):
    DOMAIN = "domain"
    WEBSITE = "website"
    CLOUD_ACCOUNT = "cloud_account"
    EMAIL_SERVICE = "email_service"
    DEVICE = "device"
    APPLICATION = "application"
    OTHER = "other"


class Provenance(StrEnum):
    OBSERVED = "observed"
    SELF_REPORTED = "self_reported"
    INFERRED = "inferred"
    INDEPENDENTLY_VERIFIED = "independently_verified"


class Severity(StrEnum):
    INFORMATIONAL = "informational"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class IncidentStatus(StrEnum):
    OPEN = "open"
    CONTAINED = "contained"
    CLOSED = "closed"


class ActionStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    DONE = "done"


@dataclass(frozen=True, slots=True)
class BusinessProfile:
    business_id: str
    display_name: str
    sector: str

    def __post_init__(self) -> None:
        identifier(self.business_id, "business_id")
        text(self.display_name, "display_name", 120)
        text(self.sector, "sector", 80)


@dataclass(frozen=True, slots=True)
class OwnedRecord:
    business_id: str
    record_id: str

    def __post_init__(self) -> None:
        identifier(self.business_id, "business_id")
        identifier(self.record_id, "record_id")


@dataclass(frozen=True, slots=True)
class DigitalAsset(OwnedRecord):
    label: str
    kind: AssetKind
    locator: str | None = None
    importance: str = "standard"

    def __post_init__(self) -> None:
        OwnedRecord.__post_init__(self)
        text(self.label, "label", 120)
        enum_value(self.kind, AssetKind, "kind")
        if self.locator is not None:
            text(self.locator, "locator", 253)
        if self.importance not in ("standard", "essential"):
            raise ValueError("Select standard or essential asset importance")


@dataclass(frozen=True, slots=True)
class Evidence(OwnedRecord):
    """Business-owned evidence metadata, with image bytes in a separate store."""

    label: str
    collected_by: str

    def __post_init__(self) -> None:
        OwnedRecord.__post_init__(self)
        text(self.label, "label", 120)
        identifier(self.collected_by, "collected_by")


@dataclass(frozen=True, slots=True)
class Finding(OwnedRecord):
    module_id: str
    summary: str
    severity: Severity
    provenance: Provenance
    source_ref: str
    asset_id: str | None = None
    evidence_ids: tuple[str, ...] = ()
    recorded_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        OwnedRecord.__post_init__(self)
        identifier(self.module_id, "module_id")
        text(self.summary, "summary", 1_000)
        enum_value(self.severity, Severity, "severity")
        enum_value(self.provenance, Provenance, "provenance")
        identifier(self.source_ref, "source_ref")
        if self.asset_id is not None:
            identifier(self.asset_id, "asset_id")
        identifiers(self.evidence_ids, "evidence_ids")
        if self.provenance in (Provenance.OBSERVED, Provenance.INDEPENDENTLY_VERIFIED):
            if not self.evidence_ids:
                raise ValueError("Observed or independently verified findings require evidence references")
        if not isinstance(self.recorded_at, datetime) or self.recorded_at.utcoffset() is None:
            raise ValueError("recorded_at must be a timezone-aware datetime")


@dataclass(frozen=True, slots=True)
class Incident(OwnedRecord):
    title: str
    status: IncidentStatus = IncidentStatus.OPEN
    finding_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        OwnedRecord.__post_init__(self)
        text(self.title, "title", 120)
        enum_value(self.status, IncidentStatus, "status")
        identifiers(self.finding_ids, "finding_ids")


@dataclass(frozen=True, slots=True)
class Action(OwnedRecord):
    title: str
    status: ActionStatus = ActionStatus.OPEN
    incident_id: str | None = None
    finding_id: str | None = None
    instructions: str | None = None

    def __post_init__(self) -> None:
        OwnedRecord.__post_init__(self)
        text(self.title, "title", 120)
        enum_value(self.status, ActionStatus, "status")
        if self.incident_id is not None:
            identifier(self.incident_id, "incident_id")
        if self.finding_id is not None:
            identifier(self.finding_id, "finding_id")
        if self.instructions is not None:
            text(self.instructions, "action instructions", 1_200)
