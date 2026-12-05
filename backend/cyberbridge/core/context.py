"""Build the minimum business context available to a service run."""

from dataclasses import dataclass

from .access import BusinessAccess, BusinessScope
from .models import BusinessProfile, DigitalAsset
from .repository import BusinessRepository
from .validation import identifiers


class ContextUnavailable(LookupError):
    pass


@dataclass(frozen=True, slots=True)
class BusinessContext:
    scope: BusinessScope
    profile: BusinessProfile
    assets: tuple[DigitalAsset, ...]


class BusinessSecurityContextEngine:
    def __init__(self, access: BusinessAccess, repository: BusinessRepository) -> None:
        self._access = access
        self._repository = repository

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
        return BusinessContext(scope, profile, tuple(assets))
