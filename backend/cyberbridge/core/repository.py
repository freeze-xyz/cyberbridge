"""Business-scoped persistence contract and an offline implementation."""

from collections.abc import Iterable
from threading import Lock
from typing import Protocol, TypeVar

from .access import BusinessScope
from .models import Action, BusinessProfile, DigitalAsset, Evidence, Finding, Incident, OwnedRecord, Provenance
from .validation import identifier

RecordT = TypeVar("RecordT", bound=OwnedRecord)
RECORD_TYPES = (DigitalAsset, Evidence, Finding, Incident, Action)


class BusinessRepository(Protocol):
    def profile(self, scope: BusinessScope) -> BusinessProfile | None: ...

    def add(self, scope: BusinessScope, record: OwnedRecord) -> None: ...

    def get(self, scope: BusinessScope, kind: type[RecordT], record_id: str) -> RecordT | None: ...

    def list(self, scope: BusinessScope, kind: type[RecordT]) -> tuple[RecordT, ...]: ...


class InMemoryBusinessRepository:
    """Keep local state per instance for the lifetime of the process."""

    def __init__(self, profiles: Iterable[BusinessProfile] = ()) -> None:
        self._profiles: dict[str, BusinessProfile] = {}
        for profile in profiles:
            if type(profile) is not BusinessProfile:
                raise ValueError("Invalid business profile")
            if profile.business_id in self._profiles:
                raise ValueError("Business profile already exists")
            self._profiles[profile.business_id] = profile
        self._records: dict[tuple[str, type[OwnedRecord], str], OwnedRecord] = {}
        self._write_lock = Lock()

    def profile(self, scope: BusinessScope) -> BusinessProfile | None:
        return self._profiles.get(scope.business_id)

    def add(self, scope: BusinessScope, record: OwnedRecord) -> None:
        if type(record) not in RECORD_TYPES or record.business_id != scope.business_id:
            raise ValueError("Record is outside the business scope or has an unsupported type")
        if self.profile(scope) is None:
            raise ValueError("Business profile is unavailable")
        if isinstance(record, Finding) and record.provenance is Provenance.INDEPENDENTLY_VERIFIED:
            raise ValueError("Independent verification has no configured workflow")
        with self._write_lock:
            if any(self.get(scope, kind, key) is None for kind, key in self._references(record)):
                raise ValueError("Record references must exist within the business scope")
            key = (scope.business_id, type(record), record.record_id)
            if key in self._records:
                raise ValueError("Record already exists")
            self._records[key] = record

    def get(self, scope: BusinessScope, kind: type[RecordT], record_id: str) -> RecordT | None:
        identifier(record_id, "record_id")
        if kind not in RECORD_TYPES:
            raise ValueError("Unsupported record type")
        record = self._records.get((scope.business_id, kind, record_id))
        return record if isinstance(record, kind) else None

    def list(self, scope: BusinessScope, kind: type[RecordT]) -> tuple[RecordT, ...]:
        if kind not in RECORD_TYPES:
            raise ValueError("Unsupported record type")
        with self._write_lock:
            return tuple(
                record
                for (business_id, stored_kind, _), record in self._records.items()
                if business_id == scope.business_id and stored_kind is kind and isinstance(record, kind)
            )

    @staticmethod
    def _references(record: OwnedRecord) -> Iterable[tuple[type[OwnedRecord], str]]:
        if isinstance(record, Finding):
            if record.asset_id is not None:
                yield DigitalAsset, record.asset_id
            for evidence_id in record.evidence_ids:
                yield Evidence, evidence_id
        elif isinstance(record, Incident):
            for finding_id in record.finding_ids:
                yield Finding, finding_id
        elif isinstance(record, Action):
            if record.incident_id is not None:
                yield Incident, record.incident_id
            if record.finding_id is not None:
                yield Finding, record.finding_id
