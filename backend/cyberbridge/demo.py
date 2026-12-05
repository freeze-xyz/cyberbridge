"""Exercise the application locally with one synthetic business."""

import json

from .ai.providers import AdviceRequest, select_provider
from .application import build_registry
from .config import ConfigurationError, Settings
from .core.access import BusinessAccess, InMemoryMemberships
from .core.context import BusinessSecurityContextEngine
from .core.models import AssetKind, BusinessProfile, DigitalAsset
from .core.modules import ModuleRequest, ModuleRunner
from .core.repository import InMemoryBusinessRepository


def main() -> None:
    try:
        provider = select_provider(Settings.from_environment())
    except ConfigurationError as error:
        raise SystemExit(str(error)) from None

    profile = BusinessProfile("sample-shop", "Sample Shop", "Retail")
    repository = InMemoryBusinessRepository((profile,))
    access = BusinessAccess(InMemoryMemberships(frozenset({("demo-user", profile.business_id)})))
    scope = access.require("demo-user", profile.business_id)
    repository.add(scope, DigitalAsset(profile.business_id, "shop-site", "Shop website", AssetKind.WEBSITE))
    registry = build_registry()
    runner = ModuleRunner(registry, BusinessSecurityContextEngine(access, repository), repository)
    modules = {}
    for descriptor in registry.catalog():
        request = ModuleRequest(descriptor.module_id, asset_ids=("shop-site",))
        result = runner.run(scope.actor_id, scope.business_id, request)
        modules[descriptor.module_id] = {"status": result.status, "findings": len(result.findings)}
    advice = provider.advise(AdviceRequest("Give development-only sample advice."))
    print(json.dumps({"modules": modules, "ai": {"model": advice.model_id, "simulated": advice.simulated}}, indent=2))


if __name__ == "__main__":
    main()
