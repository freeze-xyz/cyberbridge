"""Recover module validates a business-reported incident context."""

from ..core.modules import ModuleDescriptor, ModuleResult, ModuleStatus
from ..core.validation import identifier
from ._placeholder import PlaceholderModule
from .recover_playbooks import PLAYBOOKS


class RecoverModule(PlaceholderModule):
    descriptor = ModuleDescriptor("recover", "Recover")

    def run(self, context, parameters):
        if not parameters:
            return super().run(context, parameters)
        if (set(parameters) != {"incident_id", "category", "source"} or parameters["category"] not in PLAYBOOKS
                or parameters["source"] not in ("business_report", "investigation_escalation")):
            raise ValueError("Unsupported incident response context")
        identifier(parameters["incident_id"], "incident ID")
        return ModuleResult(ModuleStatus.COMPLETED)
