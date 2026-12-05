import unittest
from dataclasses import replace

from cyberbridge.application import build_registry
from cyberbridge.core.access import AccessDenied, BusinessAccess, InMemoryMemberships
from cyberbridge.core.context import BusinessSecurityContextEngine
from cyberbridge.core.models import AssetKind, BusinessProfile, DigitalAsset, Evidence, Finding, Provenance, Severity
from cyberbridge.core.modules import (
    ModuleDescriptor,
    ModuleRegistry,
    ModuleRequest,
    ModuleResult,
    ModuleRunner,
    ModuleStatus,
)
from cyberbridge.core.repository import InMemoryBusinessRepository
from cyberbridge.services.secure import SecureModule


class StubModule:
    descriptor = ModuleDescriptor("sample", "Sample")

    def __init__(self, result):
        self.result = result
        self.calls = []

    def run(self, context, parameters):
        self.calls.append((context, parameters))
        return self.result


class ModuleTests(unittest.TestCase):
    def setUp(self):
        profiles = (BusinessProfile("alpha", "Alpha Shop", "Retail"), BusinessProfile("beta", "Beta Shop", "Retail"))
        self.repository = InMemoryBusinessRepository(profiles)
        memberships = InMemoryMemberships(frozenset({("alice", "alpha"), ("bob", "beta")}))
        self.access = BusinessAccess(memberships)
        self.scope = self.access.require("alice", "alpha")
        self.context = BusinessSecurityContextEngine(self.access, self.repository)
        self.asset = DigitalAsset("alpha", "site", "Alpha site", AssetKind.WEBSITE)
        self.repository.add(self.scope, self.asset)
        self.finding = Finding(
            "alpha", "finding", "sample", "Example self-report", Severity.INFORMATIONAL,
            Provenance.SELF_REPORTED, "questionnaire", asset_id="site",
        )

    def runner_for(self, registry):
        return ModuleRunner(registry, self.context, self.repository)

    def test_built_in_modules_report_not_implemented_without_findings(self):
        registry = build_registry()
        self.assertEqual({"secure", "verify", "recover"}, {module.module_id for module in registry.catalog()})
        runner = self.runner_for(registry)
        for descriptor in registry.catalog():
            with self.subTest(module=descriptor.module_id):
                request = ModuleRequest(descriptor.module_id, asset_ids=("site",))
                self.assertEqual(ModuleResult(ModuleStatus.NOT_IMPLEMENTED), runner.run("alice", "alpha", request))

    def test_registry_rejects_duplicates_unknown_modules_and_versions(self):
        with self.assertRaises(ValueError):
            ModuleRegistry((SecureModule(), SecureModule()))
        with self.assertRaises(ValueError):
            ModuleRegistry((object(),))
        registry = build_registry()
        with self.assertRaises(LookupError):
            registry.resolve(ModuleRequest("unknown"))
        with self.assertRaisesRegex(ValueError, "version mismatch"):
            registry.resolve(ModuleRequest("secure", contract_version=2))

    def test_placeholders_reject_unrecognized_input(self):
        runner = self.runner_for(build_registry())
        with self.assertRaises(ValueError):
            runner.run("alice", "alpha", ModuleRequest("secure", parameters={"unknown": True}))

    def test_parameter_envelope_rejects_invalid_types_and_values(self):
        for parameters in ({"bad/key": "value"}, {"count": 2**31}, {"nested": {}}, {"query": "   "}):
            with self.subTest(parameters=parameters), self.assertRaises(ValueError):
                ModuleRequest("sample", parameters=parameters)
        with self.assertRaises(ValueError):
            ModuleRequest("sample", contract_version=True)
        with self.assertRaises(ValueError):
            ModuleRequest("sample", asset_ids=("site", "site"))

    def test_future_module_gets_scoped_context_and_immutable_parameters(self):
        module = StubModule(ModuleResult(ModuleStatus.COMPLETED, (self.finding,)))
        runner = self.runner_for(ModuleRegistry((module,)))
        parameters = {"reported": True}
        request = ModuleRequest("sample", asset_ids=("site",), parameters=parameters)
        parameters["reported"] = False
        self.assertEqual(module.result, runner.run("alice", "alpha", request))
        context, received_parameters = module.calls[0]
        self.assertEqual(self.scope, context.scope)
        self.assertEqual((self.asset,), context.assets)
        self.assertEqual({"reported": True}, received_parameters)
        with self.assertRaises(TypeError):
            received_parameters["reported"] = False
        self.assertIsNone(self.repository.get(self.scope, Finding, "finding"))

    def test_runner_denies_access_before_invoking_module(self):
        module = StubModule(ModuleResult(ModuleStatus.COMPLETED))
        with self.assertRaises(AccessDenied):
            self.runner_for(ModuleRegistry((module,))).run("bob", "alpha", ModuleRequest("sample"))
        self.assertEqual([], module.calls)

    def test_runner_rejects_out_of_scope_or_unverified_results(self):
        self.repository.add(self.scope, Evidence("alpha", "local", "Local evidence", "alice"))
        beta_scope = self.access.require("bob", "beta")
        self.repository.add(beta_scope, Evidence("beta", "private", "Private evidence", "bob"))
        invalid_findings = (
            replace(self.finding, business_id="beta"),
            replace(self.finding, module_id="verify"),
            replace(self.finding, asset_id="unselected"),
            replace(self.finding, evidence_ids=("private",)),
            replace(self.finding, provenance=Provenance.INDEPENDENTLY_VERIFIED, evidence_ids=("local",)),
        )
        for finding in invalid_findings:
            with self.subTest(finding=finding), self.assertRaises(ValueError):
                module = StubModule(ModuleResult(ModuleStatus.COMPLETED, (finding,)))
                runner = self.runner_for(ModuleRegistry((module,)))
                runner.run("alice", "alpha", ModuleRequest("sample", asset_ids=("site",)))

    def test_result_contract_rejects_wrong_envelope_duplicate_or_placeholder_findings(self):
        invalid_results = (
            (ModuleStatus.NOT_IMPLEMENTED, (self.finding,)),
            (ModuleStatus.COMPLETED, (self.finding, self.finding)),
            (ModuleStatus.COMPLETED, ({},)),
        )
        for status, findings in invalid_results:
            with self.subTest(status=status, findings=findings), self.assertRaises(ValueError):
                ModuleResult(status, findings)
        runner = self.runner_for(ModuleRegistry((StubModule({"status": "completed"}),)))
        with self.assertRaisesRegex(ValueError, "invalid result"):
            runner.run("alice", "alpha", ModuleRequest("sample"))
