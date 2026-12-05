"""Rule-based, self-reported business security assessment."""

from collections.abc import Mapping

from ..core.context import BusinessContext
from ..core.models import Finding, Provenance, Severity
from ..core.modules import ModuleDescriptor, ModuleResult, ModuleStatus, Parameter
from ..core.validation import identifier
from . import adaptive
from .questionnaire import ANSWERS, QUESTIONS


class SecureModule:
    descriptor = ModuleDescriptor("secure", "Secure")

    def run(self, context: BusinessContext, parameters: Mapping[str, Parameter]) -> ModuleResult:
        if not parameters:
            return ModuleResult(ModuleStatus.NOT_IMPLEMENTED)
        if parameters.get("assessment_mode") == "adaptive":
            return adaptive.run(context, parameters)
        expected = {"assessment_id", *(question.key for question in QUESTIONS)}
        if set(parameters) != expected or any(parameters[question.key] not in ANSWERS for question in QUESTIONS):
            raise ValueError("Answer all five assessment topics")
        assessment_id = parameters["assessment_id"]
        identifier(assessment_id, "assessment_id")
        if not isinstance(assessment_id, str) or len(assessment_id) > 45:
            raise ValueError("Invalid assessment identifier")

        findings = []
        for question in QUESTIONS:
            answer = parameters[question.key]
            if answer == "yes":
                continue
            if answer == "unsure":
                summary = f"The business is unsure about its practices for {question.title.lower()}."
                priority = Severity.LOW
            else:
                summary = f"The business reported a gap in {question.title.lower()}."
                priority = question.priority
            findings.append(Finding(
                context.profile.business_id, f"{assessment_id}-{question.key}", self.descriptor.module_id,
                summary, priority, Provenance.SELF_REPORTED, assessment_id,
            ))
        return ModuleResult(ModuleStatus.COMPLETED, tuple(findings))
