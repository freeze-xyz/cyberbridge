import unittest
from dataclasses import replace

from cyberbridge.core.access import AccessDenied, BusinessAccess, InMemoryMemberships
from cyberbridge.core.context import BusinessSecurityContextEngine, ContextUnavailable
from cyberbridge.core.models import (
    Action,
    AssetKind,
    BusinessProfile,
    DigitalAsset,
    Evidence,
    Finding,
    Incident,
    Provenance,
    Severity,
)
from cyberbridge.core.repository import InMemoryBusinessRepository


class ContextAndRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.alpha = BusinessProfile("alpha", "Alpha Shop", "Retail")
        self.beta = BusinessProfile("beta", "Beta Shop", "Retail")
        self.repository = InMemoryBusinessRepository((self.alpha, self.beta))
        self.access = BusinessAccess(InMemoryMemberships(frozenset({("alice", "alpha"), ("bob", "beta")})))
        self.alpha_scope = self.access.require("alice", "alpha")
        self.beta_scope = self.access.require("bob", "beta")
        self.context = BusinessSecurityContextEngine(self.access, self.repository)
        self.alpha_asset = DigitalAsset("alpha", "site", "Alpha site", AssetKind.WEBSITE)
        self.beta_asset = DigitalAsset("beta", "site", "Beta site", AssetKind.WEBSITE)
        for scope, asset in ((self.alpha_scope, self.alpha_asset), (self.beta_scope, self.beta_asset)):
            self.repository.add(scope, asset)

    def test_context_loads_only_selected_business_assets(self):
        self.repository.add(self.alpha_scope, DigitalAsset("alpha", "mail", "Alpha email", AssetKind.EMAIL_SERVICE))
        context = self.context.load("alice", "alpha", ("site",))
        self.assertEqual(self.alpha, context.profile)
        self.assertEqual((self.alpha_asset,), context.assets)
        self.assertEqual((), self.context.load("alice", "alpha").assets)

    def test_context_denies_non_members_before_repository_lookup(self):
        class UnreadableRepository:
            def profile(self, scope):
                raise AssertionError("Unauthorized request accessed persistence")

        engine = BusinessSecurityContextEngine(self.access, UnreadableRepository())
        for business_id in ("beta", "missing"):
            with self.subTest(business_id=business_id), self.assertRaises(AccessDenied):
                engine.load("alice", business_id)

    def test_context_cannot_load_asset_in_another_business(self):
        self.repository.add(self.beta_scope, DigitalAsset("beta", "device", "Device", AssetKind.DEVICE))
        with self.assertRaises(ContextUnavailable):
            self.context.load("alice", "alpha", ("device",))

    def test_missing_profile_fails_closed_even_for_member(self):
        context = BusinessSecurityContextEngine(self.access, InMemoryBusinessRepository())
        with self.assertRaises(ContextUnavailable):
            context.load("alice", "alpha")

    def test_same_id_is_isolated_by_business(self):
        self.assertEqual(self.alpha_asset, self.repository.get(self.alpha_scope, DigitalAsset, "site"))
        self.assertEqual(self.beta_asset, self.repository.get(self.beta_scope, DigitalAsset, "site"))
        self.assertEqual((self.alpha_asset,), self.repository.list(self.alpha_scope, DigitalAsset))

    def test_repository_rejects_cross_business_writes_and_duplicates(self):
        with self.assertRaisesRegex(ValueError, "outside the business scope"):
            self.repository.add(self.alpha_scope, self.beta_asset)
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.repository.add(self.alpha_scope, self.alpha_asset)
        self.assertEqual((self.alpha_asset,), self.repository.list(self.alpha_scope, DigitalAsset))

    def test_associated_records_require_scoped_references(self):
        evidence = Evidence("beta", "attachment", "Customer attachment", "bob")
        self.repository.add(self.beta_scope, evidence)
        finding = Finding(
            "alpha", "finding", "secure", "Example observation", Severity.LOW, Provenance.OBSERVED,
            "observation-1", asset_id="site", evidence_ids=("attachment",),
        )
        with self.assertRaisesRegex(ValueError, "exist within the business scope"):
            self.repository.add(self.alpha_scope, finding)
        self.assertIsNone(self.repository.get(self.alpha_scope, Finding, "finding"))
        self.repository.add(self.alpha_scope, replace(evidence, business_id="alpha", collected_by="alice"))
        self.repository.add(self.alpha_scope, finding)
        incident = Incident("alpha", "incident", "Example incident", finding_ids=("finding",))
        self.repository.add(self.alpha_scope, incident)
        action = Action("alpha", "action", "Review with an administrator", incident_id="incident", finding_id="finding")
        self.repository.add(self.alpha_scope, action)
        self.assertEqual((finding,), self.repository.list(self.alpha_scope, Finding))
        self.assertEqual((incident,), self.repository.list(self.alpha_scope, Incident))
        self.assertEqual((action,), self.repository.list(self.alpha_scope, Action))
        self.assertEqual((), self.repository.list(self.beta_scope, Action))

    def test_repository_rejects_unavailable_action_and_incident_references(self):
        records = (
            Incident("alpha", "incident", "Incident", finding_ids=("missing",)),
            Action("alpha", "action", "Action", incident_id="missing"),
            Action("alpha", "action", "Action", finding_id="missing"),
        )
        for record in records:
            with self.subTest(kind=type(record).__name__), self.assertRaisesRegex(ValueError, "references"):
                self.repository.add(self.alpha_scope, record)

    def test_independent_verification_label_is_reserved(self):
        self.repository.add(self.alpha_scope, Evidence("alpha", "attachment", "Attachment", "alice"))
        finding = Finding(
            "alpha", "finding", "verify", "Example claim", Severity.LOW, Provenance.INDEPENDENTLY_VERIFIED,
            "example-source", evidence_ids=("attachment",),
        )
        with self.assertRaisesRegex(ValueError, "Independent verification"):
            self.repository.add(self.alpha_scope, finding)


class ModelValidationTests(unittest.TestCase):
    def test_rejects_malformed_ids_text_and_enum_values(self):
        with self.assertRaises(ValueError):
            BusinessProfile("alpha/beta", "Shop", "Retail")
        with self.assertRaises(ValueError):
            BusinessProfile("alpha", "Shop\x00", "Retail")
        with self.assertRaises(ValueError):
            DigitalAsset("alpha", "site", "Website", "website")
        with self.assertRaises(ValueError):
            Evidence("alpha", "file", "x" * 121, "alice")
        with self.assertRaises(ValueError):
            Incident("alpha", "incident", "Incident", finding_ids=("duplicate", "duplicate"))

    def test_provenance_is_explicit_and_observation_requires_evidence(self):
        arguments = ("alpha", "finding", "secure", "Example claim", Severity.LOW)
        for provenance in (Provenance.SELF_REPORTED, Provenance.INFERRED):
            finding = Finding(*arguments, provenance, "source-1")
            self.assertIs(provenance, finding.provenance)
            self.assertIsNotNone(finding.recorded_at.utcoffset())
        for provenance in (Provenance.OBSERVED, Provenance.INDEPENDENTLY_VERIFIED, "observed"):
            with self.subTest(provenance=provenance), self.assertRaises(ValueError):
                Finding(*arguments, provenance, "source-1")
