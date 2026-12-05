"""Verify module findings from a bounded investigation report."""

from ..core.models import Finding, Provenance, Severity
from ..core.modules import ModuleDescriptor, ModuleResult, ModuleStatus
from ..core.validation import identifier
from ._placeholder import PlaceholderModule
from .verify_analysis import KINDS


class VerifyModule(PlaceholderModule):
    descriptor = ModuleDescriptor("verify", "Verify")

    def run(self, context, parameters):
        if not parameters:
            return super().run(context, parameters)
        if set(parameters) != {"investigation_id", "evidence_id", "kind", "review"}:
            raise ValueError("Unsupported investigation context")
        if parameters["kind"] not in KINDS or type(parameters["review"]) is not bool:
            raise ValueError("Unsupported investigation type")
        investigation = parameters["investigation_id"]
        evidence = parameters["evidence_id"]
        identifier(investigation, "investigation ID")
        identifier(evidence, "evidence ID")
        if not parameters["review"]:
            return ModuleResult(ModuleStatus.COMPLETED)
        titles = {"message": "A submitted message contains indicators that need independent review.",
                  "invoice": "A submitted invoice comparison contains fields that need independent review.",
                  "url": "The submitted address has structural indicators that need independent review."}
        finding = Finding(context.scope.business_id, f"finding-{investigation}", "verify", titles[parameters["kind"]],
                          Severity.MEDIUM, Provenance.OBSERVED, investigation,
                          context.assets[0].record_id if context.assets else None, (evidence,))
        return ModuleResult(ModuleStatus.COMPLETED, (finding,))
