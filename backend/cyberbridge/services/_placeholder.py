from collections.abc import Mapping

from ..core.context import BusinessContext
from ..core.modules import ModuleResult, ModuleStatus, Parameter


class PlaceholderModule:
    def run(self, context: BusinessContext, parameters: Mapping[str, Parameter]) -> ModuleResult:
        if parameters:
            raise ValueError("This module does not accept parameters yet")
        return ModuleResult(ModuleStatus.NOT_IMPLEMENTED)
