"""Versioned tenant snapshots and the existing business repository contract."""

from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
import json
from typing import Protocol, TypeVar

from ..core.access import AccessDenied, BusinessScope
from ..core.models import (
    Action, ActionStatus, AssetKind, BusinessProfile, DigitalAsset, Evidence, Finding, Incident,
    IncidentStatus, OwnedRecord, Provenance, Severity,
)
from ..core.repository import InMemoryBusinessRepository

MAX_WORKSPACE_BYTES = 280_000
RECORD_FIELDS = {DigitalAsset: "assets", Evidence: "evidence", Finding: "findings", Incident: "incidents", Action: "actions"}
RecordT = TypeVar("RecordT", bound=OwnedRecord)


class Conflict(RuntimeError):
    """A conditional write did not apply."""


class StoreUnavailable(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Membership:
    business_id: str
    active: bool


@dataclass(frozen=True, slots=True)
class Assessment:
    assessment_id: str
    recorded_at: str
    questionnaire_version: int
    answers: dict[str, str]
    incident_id: str | None = None


@dataclass(frozen=True, slots=True)
class Workspace:
    profile: BusinessProfile
    onboarding: dict = field(default_factory=dict)
    assets: tuple[DigitalAsset, ...] = ()
    evidence: tuple[Evidence, ...] = ()
    findings: tuple[Finding, ...] = ()
    incidents: tuple[Incident, ...] = ()
    actions: tuple[Action, ...] = ()
    assessments: tuple[Assessment, ...] = ()
    asset_receipts: dict[str, str] = field(default_factory=dict, repr=False)
    secure: dict = field(default_factory=dict)
    investigations: dict = field(default_factory=dict)
    recoveries: dict = field(default_factory=dict)

    def business_repository(self, scope: BusinessScope) -> InMemoryBusinessRepository:
        repository = InMemoryBusinessRepository((self.profile,))
        for name in RECORD_FIELDS.values():
            for record in getattr(self, name):
                repository.add(scope, record)
        return repository


@dataclass(frozen=True, slots=True)
class Snapshot:
    workspace: Workspace
    revision: int


def workspace_json(workspace: Workspace) -> str:
    def encode_datetime(value: object) -> str:
        if isinstance(value, datetime):
            return value.isoformat()
        raise TypeError("Unsupported workspace value")

    records = asdict(workspace)
    for action in records["actions"]:
        if action["instructions"] is None:
            del action["instructions"]
    payload = json.dumps({"schema": 1, **records}, ensure_ascii=False, separators=(",", ":"), default=encode_datetime)
    if len(payload.encode("utf-8")) > MAX_WORKSPACE_BYTES:
        raise ValueError("This workspace has reached its storage limit")
    return payload


def encode_for_scope(scope: BusinessScope, workspace: Workspace) -> str:
    if workspace.profile.business_id != scope.business_id:
        raise AccessDenied("Business access denied")
    workspace.business_repository(scope)
    return workspace_json(workspace)


def read_workspace(payload: str, business_id: str) -> Workspace:
    try:
        data = json.loads(payload)
        profile = BusinessProfile(**data["profile"])
        if data["schema"] != 1 or profile.business_id != business_id:
            raise ValueError("Invalid workspace identity or schema")
        workspace = Workspace(
            profile=profile, onboarding=data.get("onboarding", {}),
            assets=tuple(DigitalAsset(**(value | {"kind": AssetKind(value["kind"])}))
                         for value in data.get("assets", [])),
            evidence=tuple(Evidence(**value) for value in data.get("evidence", [])),
            findings=tuple(Finding(**(value | {
                "severity": Severity(value["severity"]), "provenance": Provenance(value["provenance"]),
                "evidence_ids": tuple(value.get("evidence_ids", [])),
                "recorded_at": datetime.fromisoformat(value["recorded_at"]),
            })) for value in data.get("findings", [])),
            incidents=tuple(Incident(**(value | {"finding_ids": tuple(value.get("finding_ids", [])),
                                                "status": IncidentStatus(value["status"])}))
                            for value in data.get("incidents", [])),
            actions=tuple(Action(**(value | {"status": ActionStatus(value["status"])}))
                          for value in data.get("actions", [])),
            assessments=tuple(Assessment(**value) for value in data.get("assessments", [])),
            asset_receipts=data.get("asset_receipts", {}),
            secure=data.get("secure", {}),
            investigations=data.get("investigations", {}),
            recoveries=data.get("recoveries", {}),
        )
        if any(record.business_id != business_id for name in RECORD_FIELDS.values()
               for record in getattr(workspace, name)):
            raise ValueError("Cross-business stored record")
        return workspace
    except (ValueError, TypeError, KeyError, AttributeError):
        raise StoreUnavailable("Stored workspace is unavailable") from None


class WorkspaceStore(Protocol):
    def membership(self, actor_id: str) -> Membership | None: ...
    def load(self, scope: BusinessScope) -> Snapshot: ...
    def create(self, scope: BusinessScope, workspace: Workspace) -> None: ...
    def save(self, scope: BusinessScope, before: Snapshot, workspace: Workspace) -> None: ...


class PersistentBusinessRepository:
    """Both storage adapters satisfy the existing BusinessRepository contract."""

    def __init__(self, store: WorkspaceStore) -> None:
        self.store = store

    def is_member(self, actor_id: str, business_id: str) -> bool:
        member = self.store.membership(actor_id)
        return member is not None and member.active and member.business_id == business_id

    def profile(self, scope: BusinessScope) -> BusinessProfile:
        return self.store.load(scope).workspace.profile

    def get(self, scope: BusinessScope, kind: type[RecordT], record_id: str) -> RecordT | None:
        workspace = self.store.load(scope).workspace
        return workspace.business_repository(scope).get(scope, kind, record_id)

    def list(self, scope: BusinessScope, kind: type[RecordT]) -> tuple[RecordT, ...]:
        workspace = self.store.load(scope).workspace
        return workspace.business_repository(scope).list(scope, kind)

    def add(self, scope: BusinessScope, record: OwnedRecord) -> None:
        before = self.store.load(scope)
        workspace = before.workspace
        repository = workspace.business_repository(scope)
        repository.add(scope, record)
        name = RECORD_FIELDS[type(record)]
        self.store.save(scope, before, replace(workspace, **{name: (*getattr(workspace, name), record)}))
