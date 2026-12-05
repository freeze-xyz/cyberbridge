"""Versioned contracts, registration and dispatch for service modules."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Protocol

from .context import BusinessContext, BusinessSecurityContextEngine
from .models import Evidence, Finding, Provenance
from .repository import BusinessRepository
from .validation import enum_value, identifier, identifiers, text

CONTRACT_VERSION = 1
Parameter = str | int | bool | None


@dataclass(frozen=True, slots=True)
class ModuleDescriptor:
    module_id: str
    label: str
    contract_version: int = CONTRACT_VERSION

    def __post_init__(self) -> None:
        identifier(self.module_id, "module_id")
        text(self.label, "label", 80)
        if type(self.contract_version) is not int or self.contract_version != CONTRACT_VERSION:
            raise ValueError("Unsupported module contract version")


@dataclass(frozen=True, slots=True)
class ModuleRequest:
    module_id: str
    contract_version: int = CONTRACT_VERSION
    asset_ids: tuple[str, ...] = ()
    parameters: Mapping[str, Parameter] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        identifier(self.module_id, "module_id")
        if type(self.contract_version) is not int or self.contract_version < 1:
            raise ValueError("contract_version must be a positive integer")
        identifiers(self.asset_ids, "asset_ids")
        if not isinstance(self.parameters, Mapping) or len(self.parameters) > 20:
            raise ValueError("parameters must be a mapping of up to 20 entries")
        parameters = dict(self.parameters)
        for name, value in parameters.items():
            identifier(name, "parameter name")
            if isinstance(value, str):
                text(value, "parameter value", 1_000)
            elif type(value) is int:
                if not -(2**31) <= value < 2**31:
                    raise ValueError("Integer parameters must fit in a signed 32-bit integer")
            elif type(value) is not bool and value is not None:
                raise ValueError("Module parameters must be JSON scalars")
        object.__setattr__(self, "parameters", MappingProxyType(parameters))


class ModuleStatus(StrEnum):
    NOT_IMPLEMENTED = "not_implemented"
    COMPLETED = "completed"


@dataclass(frozen=True, slots=True)
class ModuleResult:
    status: ModuleStatus
    findings: tuple[Finding, ...] = ()

    def __post_init__(self) -> None:
        enum_value(self.status, ModuleStatus, "status")
        if not isinstance(self.findings, tuple) or len(self.findings) > 50:
            raise ValueError("findings must be a tuple of up to 50 findings")
        if any(type(finding) is not Finding for finding in self.findings):
            raise ValueError("Invalid finding in module result")
        identifiers(tuple(finding.record_id for finding in self.findings), "finding IDs")
        if self.status is ModuleStatus.NOT_IMPLEMENTED and self.findings:
            raise ValueError("Unimplemented modules cannot return findings")


class ServiceModule(Protocol):
    @property
    def descriptor(self) -> ModuleDescriptor: ...

    def run(self, context: BusinessContext, parameters: Mapping[str, Parameter]) -> ModuleResult:
        """Validate service-specific parameters, then return proposals using scoped context."""
        ...


class ModuleRegistry:
    def __init__(self, modules: Iterable[ServiceModule]) -> None:
        self._entries: dict[str, tuple[ModuleDescriptor, ServiceModule]] = {}
        for module in modules:
            descriptor = getattr(module, "descriptor", None)
            if not isinstance(descriptor, ModuleDescriptor) or not callable(getattr(module, "run", None)):
                raise ValueError("Module does not implement the service contract")
            if descriptor.module_id in self._entries:
                raise ValueError("Module ID is already registered")
            self._entries[descriptor.module_id] = (descriptor, module)

    def catalog(self) -> tuple[ModuleDescriptor, ...]:
        return tuple(descriptor for descriptor, _ in self._entries.values())

    def resolve(self, request: ModuleRequest) -> ServiceModule:
        entry = self._entries.get(request.module_id)
        if entry is None:
            raise LookupError("Module is unavailable")
        descriptor, module = entry
        if descriptor.contract_version != request.contract_version:
            raise ValueError("Module contract version mismatch")
        return module


class ModuleRunner:
    def __init__(
        self,
        registry: ModuleRegistry,
        context_engine: BusinessSecurityContextEngine,
        repository: BusinessRepository,
    ) -> None:
        self._registry = registry
        self._context_engine = context_engine
        self._repository = repository

    def run(self, actor_id: str, business_id: str, request: ModuleRequest) -> ModuleResult:
        context = self._context_engine.load(actor_id, business_id, request.asset_ids)
        result = self._registry.resolve(request).run(context, request.parameters)
        if type(result) is not ModuleResult:
            raise ValueError("Module returned an invalid result")
        for finding in result.findings:
            self._validate_finding(context, request.module_id, finding)
        return result

    def _validate_finding(self, context: BusinessContext, module_id: str, finding: Finding) -> None:
        if finding.business_id != context.scope.business_id or finding.module_id != module_id:
            raise ValueError("Finding is outside the module or business scope")
        if finding.provenance is Provenance.INDEPENDENTLY_VERIFIED:
            raise ValueError("Independent verification has no configured workflow")
        if finding.asset_id is not None and not any(
            asset.record_id == finding.asset_id for asset in context.assets
        ):
            raise ValueError("Finding must reference an asset selected for this run")
        for evidence_id in finding.evidence_ids:
            evidence = self._repository.get(context.scope, Evidence, evidence_id)
            if (
                evidence is None
                or evidence.business_id != context.scope.business_id
                or evidence.record_id != evidence_id
            ):
                raise ValueError("Finding evidence is unavailable in this business")
