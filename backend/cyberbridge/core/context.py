"""Build the minimum business context available to a service run."""

from dataclasses import dataclass
from typing import Protocol

from .access import BusinessAccess, BusinessScope
from .models import Action, BusinessProfile, DigitalAsset, Finding, Incident
from .repository import BusinessRepository
from .validation import identifiers


class ContextUnavailable(LookupError):
    pass


@dataclass(frozen=True, slots=True)
class BusinessActivity:
    business_id: str
    assessments: tuple[dict, ...] = ()
    findings: tuple[Finding, ...] = ()
    investigations: tuple[dict, ...] = ()
    incidents: tuple[Incident, ...] = ()
    outstanding_actions: tuple[Action, ...] = ()
    reassessments: tuple[dict, ...] = ()


class ActivitySource(Protocol):
    def activity(self, scope: BusinessScope, asset_ids: tuple[str, ...]) -> BusinessActivity: ...


@dataclass(frozen=True, slots=True)
class BusinessContext:
    scope: BusinessScope
    profile: BusinessProfile
    assets: tuple[DigitalAsset, ...]
    activity: BusinessActivity | None = None


class BusinessSecurityContextEngine:
    def __init__(self, access: BusinessAccess, repository: BusinessRepository, source: ActivitySource | None = None) -> None:
        self._access = access
        self._repository = repository
        self._source = source

    def load(self, actor_id: str, business_id: str, asset_ids: tuple[str, ...] = ()) -> BusinessContext:
        scope = self._access.require(actor_id, business_id)
        identifiers(asset_ids, "asset_ids")
        profile = self._repository.profile(scope)
        if profile is None or profile.business_id != scope.business_id:
            raise ContextUnavailable("Business profile is unavailable")

        assets = []
        for asset_id in asset_ids:
            asset = self._repository.get(scope, DigitalAsset, asset_id)
            if asset is None or asset.business_id != scope.business_id or asset.record_id != asset_id:
                raise ContextUnavailable("A requested asset is unavailable")
            assets.append(asset)
        activity = self._source.activity(scope, asset_ids) if self._source else None
        if activity and (activity.business_id != scope.business_id or any(
            record.business_id != scope.business_id
            for record in (*activity.findings, *activity.incidents, *activity.outstanding_actions)
        )):
            raise ContextUnavailable("A requested activity record is unavailable")
        return BusinessContext(scope, profile, tuple(assets), activity)
