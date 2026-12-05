from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cyberbridge.core.access import AccessDenied, BusinessScope
from cyberbridge.core.models import ActionStatus, AssetKind, DigitalAsset, Finding, Provenance, Severity
from cyberbridge.platform.http import HTTPError, MAX_BODY, dispatch, parse_body
from cyberbridge.platform.service import BusinessConflict, Platform, present
from cyberbridge.platform.sqlite_store import SQLiteStore
from cyberbridge.platform.storage import Conflict
from cyberbridge.services.questionnaire import QUESTIONS


def business(name="Synthetic Alpha"):
    return {"name": name, "sector": "Retail", "size": "2–10 people", "platforms": ["Website"],
            "website": "https://alpha.example/", "email": "Google Workspace", "cloud": "None",
            "accounts": "Some shared accounts", "backups": "Unsure", "concerns": ["Phishing and scams"],
            "assets": [{"label": "Shop tablet", "kind": "device"}]}


def answers(**overrides):
    return {item.key: overrides.get(item.key, "yes") for item in QUESTIONS}


class PlatformTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.database = Path(scratch.name) / "platform.sqlite3"
        self.store = SQLiteStore(self.database)
        self.platform = Platform(self.store)
        self.alpha = "dev-meranti"
        self.beta = "dev-selat"

    def test_onboarding_registers_assets_and_survives_new_connection(self):
        first = self.platform.onboard(self.alpha, business())
        self.assertEqual({AssetKind.WEBSITE, AssetKind.EMAIL_SERVICE, AssetKind.DEVICE}, {asset.kind for asset in first.assets})
        self.assertEqual(first, self.platform.onboard(self.alpha, business()))
        self.assertEqual(first, Platform(SQLiteStore(self.database)).current(self.alpha))
        self.assertIsNone(self.platform.current(self.beta))

    def test_asset_edit_delete_and_idempotent_retry_after_deletion(self):
        self.platform.onboard(self.alpha, business())
        payload = {"request_id": "1" * 32, "label": "Test router", "kind": "device"}
        first = self.platform.create_asset(self.alpha, payload)
        asset_id = first.assets[-1].record_id
        self.assertEqual(first, self.platform.create_asset(self.alpha, payload))
        with self.assertRaises(BusinessConflict):
            self.platform.create_asset(self.alpha, payload | {"label": "Different label"})
        edited = self.platform.edit_asset(self.alpha, asset_id, {"label": "New router name", "kind": "device"})
        self.assertEqual("New router name", edited.assets[-1].label)
        removed = self.platform.remove_asset(self.alpha, asset_id)
        self.assertEqual(removed, self.platform.remove_asset(self.alpha, asset_id))
        self.assertEqual(removed, self.platform.create_asset(self.alpha, payload))

    def test_concurrent_duplicate_create_applies_once(self):
        self.platform.onboard(self.alpha, business())
        payload = {"request_id": "2" * 32, "label": "Test device", "kind": "device"}
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda _: self.platform.create_asset(self.alpha, payload), range(8)))
        current = self.platform.current(self.alpha)
        self.assertEqual(1, sum(asset.label == "Test device" for asset in current.assets))

    def test_two_businesses_cannot_read_or_modify_each_others_records(self):
        first = self.platform.onboard(self.alpha, business())
        second = self.platform.onboard(self.beta, business("Synthetic Beta"))
        created = self.platform.create_asset(self.alpha, {"request_id": "3" * 32, "label": "Alpha tablet", "kind": "device"})
        asset_id = created.assets[-1].record_id
        self.assertNotEqual(first.profile.business_id, second.profile.business_id)
        self.assertIsNone(self.platform.repository.get(self.platform.scope(self.beta), DigitalAsset, asset_id))
        with self.assertRaises(AccessDenied):
            self.platform.repository.get(BusinessScope(first.profile.business_id, self.beta), DigitalAsset, asset_id)
        response = dispatch(self.platform, self.beta, "PUT", f"/api/assets/{asset_id}", {"label": "Wrong tenant", "kind": "device"})
        self.assertEqual(404, response.status)
        dispatch(self.platform, self.beta, "DELETE", f"/api/assets/{asset_id}", {})
        self.assertEqual(created, self.platform.current(self.alpha))
        self.assertEqual(second, self.platform.current(self.beta))

    def test_cross_business_links_are_rejected_even_with_same_record_type(self):
        self.platform.onboard(self.alpha, business())
        self.platform.onboard(self.beta, business("Synthetic Beta"))
        scope = self.platform.scope(self.alpha)
        other = self.platform.create_asset(self.beta, {"request_id": "4" * 32, "label": "Beta router", "kind": "device"})
        finding = Finding(scope.business_id, "test-claim", "secure", "Synthetic claim", Severity.LOW,
                          Provenance.SELF_REPORTED, "test", asset_id=other.assets[-1].record_id)
        with self.assertRaisesRegex(ValueError, "references"):
            self.platform.repository.add(scope, finding)
        with self.assertRaises(ValueError):
            before = self.store.load(scope)
            self.store.save(scope, before, replace(before.workspace, assets=other.assets))

    def test_revocation_blocks_existing_scope_write_and_reonboarding(self):
        self.platform.onboard(self.alpha, business())
        scope = self.platform.scope(self.alpha)
        before = self.store.load(scope)
        self.store.revoke(self.alpha)
        self.assertEqual(403, dispatch(self.platform, self.alpha, "GET", "/api/workspace").status)
        self.assertEqual(403, dispatch(self.platform, self.alpha, "POST", "/api/onboarding", business()).status)
        with self.assertRaises(AccessDenied):
            self.store.save(scope, before, before.workspace)

    def test_revision_compare_and_swap_rejects_stale_save(self):
        self.platform.onboard(self.alpha, business())
        scope = self.platform.scope(self.alpha)
        stale = self.store.load(scope)
        self.platform.create_asset(self.alpha, {"request_id": "5" * 32, "label": "Office phone", "kind": "device"})
        with self.assertRaises(Conflict):
            self.store.save(scope, stale, stale.workspace)

    def test_assessment_provenance_actions_improvements_and_retry(self):
        self.platform.onboard(self.alpha, business())
        request = {"request_id": "6" * 32, "answers": answers(mfa="no", backups="unsure")}
        workspace = self.platform.assess(self.alpha, request)
        self.assertEqual(2, len(workspace.findings))
        self.assertEqual({Provenance.SELF_REPORTED}, {finding.provenance for finding in workspace.findings})
        self.assertEqual({Severity.HIGH, Severity.LOW}, {finding.severity for finding in workspace.findings})
        self.assertTrue(all(not finding.evidence_ids for finding in workspace.findings))
        self.assertEqual(workspace, self.platform.assess(self.alpha, request))
        with self.assertRaises(BusinessConflict):
            self.platform.assess(self.alpha, request | {"answers": answers()})
        action_id = workspace.actions[0].record_id
        updated = self.platform.update_action(self.alpha, action_id, {"status": "done"})
        self.assertEqual(ActionStatus.DONE, updated.actions[0].status)
        new = self.platform.assess(self.alpha, {"request_id": "7" * 32, "answers": answers()})
        dashboard = present(new)
        self.assertEqual({"answered": 5, "total": 5}, dashboard["coverage"])
        self.assertEqual(2, len(dashboard["improvements"]["self_reported"]))
        self.assertEqual([], dashboard["improvements"]["verified"])
        self.assertNotIn("asset_receipts", dashboard)

    def test_invalid_routes_and_inputs(self):
        self.assertEqual(401, dispatch(self.platform, None, "POST", "/api/onboarding", business()).status)
        invalid = [business() | {"password": "unused"}, business() | {"website": "https://example.my/?value=example"},
                   business() | {"size": "anything"}, business() | {"platforms": ["Website", "Website"]}]
        for payload in invalid:
            self.assertEqual(400, dispatch(self.platform, self.alpha, "POST", "/api/onboarding", payload).status)
        self.assertIsNone(self.platform.current(self.alpha))
        self.platform.onboard(self.alpha, business())
        self.assertEqual(400, dispatch(self.platform, self.alpha, "POST", "/api/assessments", {"request_id": "8" * 32,
                                                                                              "answers": {"mfa": "yes"}}).status)
        self.assertEqual(404, dispatch(self.platform, self.alpha, "POST", "/api/evidence", {}).status)
        self.assertEqual(404, dispatch(self.platform, self.alpha, "POST", "/api/ai", {}).status)

    def test_body_limits_and_invalid_json_are_enforced(self):
        for body, media, expected in (
            (b" " * (MAX_BODY + 1), "application/json", 413),
            (b"{}", "text/plain", 415), (b'{"x":1,"x":2}', "application/json", 400),
            (b'[]', "application/json", 400), (b'{"x":NaN}', "application/json", 400),
        ):
            with self.subTest(expected=expected), self.assertRaises(HTTPError) as error:
                parse_body(body, media)
            self.assertEqual(expected, error.exception.status)
